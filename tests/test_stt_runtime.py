# tests/test_stt_runtime.py
"""Fake Provider のテストが通らない経路：デバイスの選定、faster-whisper・Silero・Ollama の呼び出し、プールの作り直し、モデルの選び直し、取得。"""
from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import types
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.hw import tiers
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.retry import ModelMissingError, OOMError, ProviderUnreachableError, is_oom_message
from minutes_local.jobs.runner import LEASE_MS, JobRunner
from minutes_local.jobs.selection import refresh_llm, refresh_stt, select_models
from minutes_local.llm.caveats import caveats_for
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.ollama_provider import OllamaProvider
from minutes_local.llm.provider import LLMRequest
from minutes_local.storage import models_dir
from minutes_local.stt.executor import PoolExecutor
from minutes_local.stt.fake_provider import probe_in_worker
from minutes_local.stt.faster_whisper_provider import FasterWhisperProvider
from minutes_local.stt.provider import STTRequest, STTResult
from minutes_local.vad import silero_provider
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, sine_pcm

GIB = 1024 ** 3


# ---- デバイスの選定（基本設計 §7.2） ----

def test_apple_silicon_runs_whisper_on_cpu_int8() -> None:
    # Apple Silicon は区分こそ gpu_large だが、faster-whisper は Metal を使わない。float16 / cuda を渡すとロードで失敗する
    c = tiers.select_stt("gpu_large", {"large-v3"}, 16 * GIB, None, "apple")
    assert c is not None and (c.name, c.device, c.compute_type) == ("large-v3", "cpu", "int8")


def test_cuda_keeps_tier_compute_type_and_small_gpu_uses_the_gpu() -> None:
    large = tiers.select_stt("gpu_large", {"large-v3"}, 16 * GIB, None, "cuda")
    small = tiers.select_stt("gpu_small", {"small"}, 4 * GIB, None, "cuda")
    assert large is not None and (large.device, large.compute_type) == ("cuda", "float16")
    assert small is not None and (small.device, small.compute_type) == ("cuda", "int8")   # int8 でも GPU で動かす


def test_cpu_only_and_forced_model_follow_the_backend() -> None:
    cpu = tiers.select_stt("cpu_only", {"base"}, 8 * GIB, None, None)
    forced = tiers.select_stt("gpu_medium", {"large-v3"}, 8 * GIB, "large-v3", "apple")   # 区分外の強制指定
    assert cpu is not None and (cpu.device, cpu.compute_type) == ("cpu", "int8")
    assert forced is not None and (forced.name, forced.device, forced.compute_type) == ("large-v3", "cpu", "int8")


# ---- LLM の選定と VRAM の予算（基本設計 §5.2・§7.2） ----

@pytest.mark.parametrize(("tier", "available", "expected"), [
    ("cpu_only", ["llama2:13b", "qwen2.5:3b"], "qwen2.5:3b"),                 # 「13b」の中の「3b」に当てない
    ("cpu_only", ["model:11.5b", "qwen2.5:1.5b"], "qwen2.5:1.5b"),
    ("gpu_medium", ["phi3:3.8b", "llama3.1:8b"], "llama3.1:8b"),               # 「3.8b」の中の「8b」
    ("gpu_small", ["gemma2:27b", "mixtral:8x7b", "hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M"], "hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M"),
    ("gpu_small", ["qwen3:30b-a3b", "llama3.2:3b-instruct-q4_K_M"], "llama3.2:3b-instruct-q4_K_M"),
])
def test_llm_size_is_matched_as_a_whole_token(tier: tiers.Tier, available: list[str], expected: str) -> None:
    """区分の候補は、モデル名の大きさの表記の全体で比べる。部分文字列で比べると、大きいモデルを小さい区分に選ぶ。"""
    assert tiers.select_llm(tier, available, None) == expected
    assert tiers.select_llm(tier, available, available[0]) == available[0]     # 利用者の指定は大きさを問わない


def _cuda(vram_gib: int) -> Hardware:
    return Hardware(gpu=GpuInfo(True, "test-gpu", vram_gib * GIB, "cuda"), cpu_cores=8, total_memory_bytes=32 * GIB, free_disk_bytes=GIB)


@pytest.mark.parametrize(("vram_gib", "llm", "allowed"), [
    (8, "llama3.1:8b", True),              # 8 - 1（medium）= 7 GiB に 5 GiB
    (8, "llama2:13b", False),              # 8 GiB は載らない
    (8, "gemma2:9b", False),               # 表に無い大きさは、それ以上で最小の表の値（13b の 8 GiB）で見積もる
    (24, "gemma2:27b", False),             # 表の最大を超える・大きさを読めないものは見積もれないので重ねない
    (24, "mistral:latest", False),
])
async def test_concurrency_follows_the_selected_llm(ctx: AppContext, llm_provider: FakeSummaryProvider,
                                                    vram_gib: int, llm: str, allowed: bool) -> None:
    """STT と LLM を重ねてよいかは、選んだ LLM の目安で決める。起動時・STT の選び直し・LLM の選び直しのどれでも同じ。"""
    # Arrange: medium（目安 1 GiB）だけを配置した GPU
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "medium")
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    ctx.settings = ctx.settings.with_overrides({"stt_model": "medium"})
    ctx.hardware = _cuda(vram_gib)
    # Act
    ctx.models = select_models(ctx.settings, ctx.hardware, [llm], True)
    at_startup = ctx.models.allow_concurrent_stt_and_llm
    ctx.models.allow_concurrent_stt_and_llm = not allowed
    refresh_stt(ctx)
    after_stt = ctx.models.allow_concurrent_stt_and_llm
    ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = None, not allowed
    llm_provider.models = [llm]
    await refresh_llm(ctx)
    # Assert
    assert ctx.models.stt is not None and ctx.models.stt.name == "medium" and ctx.models.llm == llm
    assert (at_startup, after_stt, ctx.models.allow_concurrent_stt_and_llm) == (allowed, allowed, allowed)


@pytest.mark.parametrize("forced", models_dir.WHISPER_MODELS)
def test_forced_stt_outside_the_tier_keeps_a_memory_estimate(forced: str) -> None:
    """区分の候補に無いモデルを指定しても、目安を 0 にしない。0 だと、大きい STT を「場所を取らない」とみなして LLM と重ねる。"""
    for tier in ("gpu_large", "gpu_medium", "gpu_small", "cpu_only"):
        chosen = tiers.select_stt(tier, {forced}, 0, forced, "cuda")
        assert chosen is not None and chosen.name == forced and chosen.estimated_memory_bytes > 0


def test_forced_large_stt_is_not_overlapped_beyond_the_vram_budget() -> None:
    # Arrange: 7 GiB（gpu_medium）に large-v3（3 GiB）を指定すると、8B 級（5 GiB）は載らない
    hw = _cuda(7)
    stt = tiers.select_stt("gpu_medium", {"large-v3"}, None, "large-v3", "cuda")
    # Act / Assert: 8 GiB なら載る
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", hw, stt, 5 * GIB) is False
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", _cuda(8), stt, 5 * GIB) is True


@pytest.mark.parametrize(("llm", "small", "medium"), [
    ("qwen2.5:3b", True, False), ("qwen2.5:1.5b-instruct-q4_K_M", True, False),
    ("llama3.1:8b-instruct-q4_0", False, True), ("hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M", False, True),
    ("llama2:13b", False, False), ("gemma2:27b", False, False), ("model:11.5b", False, False),   # 「13b」の中の「3b」、「27b」の中の「7b」
    ("phi3:3.8b", False, False), ("mixtral:8x7b", False, False), ("qwen3:30b-a3b", False, False),
])
def test_llm_caveats_match_the_size_as_a_whole_token(llm: str, small: bool, medium: bool) -> None:
    """注意書きも、モデル名の大きさの表記の全体で選ぶ（選定の llm_size_b と同じ）。"""
    text = "\n".join(caveats_for(None, llm))
    assert ("除外率が高く" in text, "区間をまたぐ" in text) == (small, medium)


# ---- Silero VAD の集計（基本設計 §13.1） ----

@pytest.mark.parametrize(("runs", "voiced"), [
    ([7], 0),             # 224ms。min_speech_ms（250ms）に届かない
    ([8], 8),             # 256ms。届いた区間は、届くまでの窓も数える
    ([16], 16),           # 512ms。min_voiced_ms（500ms）以上の発話を無音にしない
    ([7, 9, 3], 9),       # 区間ごとに判定する
])
def test_voiced_windows_count_whole_runs(runs: list[int], voiced: int) -> None:
    # Arrange: しきい値以上の窓の並び（runs の長さ）を、しきい値未満の窓で区切る
    probs = [0.1]
    for n in runs:
        probs += [0.9] * n + [0.1]
    # Act / Assert: 512 サンプル = 32ms の窓
    assert silero_provider.voiced_windows(probs, 0.5, 250) == voiced


# ---- Ollama の呼び出し（127.0.0.1 の実サーバー） ----

@asynccontextmanager
async def _http_server(status: str, body: bytes) -> AsyncIterator[tuple[str, list[bytes]]]:
    """決まった応答を返す HTTP サーバー。(URL, 受けた要求の一覧) を渡す。"""
    received: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        length = next((int(line.split(b":")[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length:")), 0)
        received.append(head + await reader.readexactly(length))
        writer.write(f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with server:
        yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}", received


_LLM_REQUEST = LLMRequest(model="m", system="s", user="[00:00] [mic] [seg:aaaaaaaa] 会議の発言", json_schema={}, temperature=0.2, num_ctx=1024)


async def test_ollama_requests_do_not_go_through_a_configured_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """プロキシの環境変数があっても、Ollama へは直接つなぐ。httpx の既定（trust_env）では、transcript を載せた要求がプロキシへ届く。"""
    # Arrange: プロキシの除外（NO_PROXY）は設定していない
    chat = json.dumps({"message": {"content": "{}"}, "models": [{"name": "llama3.1:8b"}]}).encode()
    async with _http_server("200 OK", chat) as (ollama, to_ollama), _http_server("502 Bad Gateway", b"") as (proxy, to_proxy):
        for name in ("http_proxy", "https_proxy", "all_proxy"):
            monkeypatch.setenv(name, proxy)
            monkeypatch.setenv(name.upper(), proxy)
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        provider = OllamaProvider(ollama, 2.0, 2.0)
        # Act
        models = await provider.list_models()
        response = await provider.generate(_LLM_REQUEST)
    # Assert
    assert to_proxy == []
    assert models == ["llama3.1:8b"] and response.content == "{}" and len(to_ollama) == 2


@pytest.mark.parametrize("body", [b'{"message": null}', b'{"message": "text"}', b"null", b"[]", b"{}", b"not json"])
async def test_ollama_malformed_response_is_unreachable(body: bytes) -> None:
    """形の違う応答は、欠けた項目と同じく「届かない」として待つ（回数を使わない）。TypeError のまま上げると INTERNAL として回数切れになる。"""
    async with _http_server("200 OK", body) as (url, _received):
        with pytest.raises(ProviderUnreachableError, match="malformed response"):
            await OllamaProvider(url, 2.0, 2.0).generate(_LLM_REQUEST)


# ---- faster-whisper の呼び出し（スタブ） ----

class _StubWhisperModel:
    created: list[tuple[str, str, str]] = []
    fail: Exception | None = None

    def __init__(self, path: str, device: str, compute_type: str) -> None:
        if _StubWhisperModel.fail is not None:
            raise _StubWhisperModel.fail
        _StubWhisperModel.created.append((Path(path).name, device, compute_type))


@pytest.fixture
def whisper_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _StubWhisperModel.created, _StubWhisperModel.fail = [], None
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=_StubWhisperModel))
    for name in ("large-v3", "medium"):
        (tmp_path / "whisper" / name).mkdir(parents=True)
        (tmp_path / "whisper" / name / "model.bin").write_bytes(b"x")
    return tmp_path


def _req(models: Path, name: str, device: str = "cuda", compute_type: str = "float16") -> STTRequest:
    return STTRequest(pcm=b"", model_name=name, compute_type=compute_type, models_dir=str(models), language="ja", device=device)


def test_provider_loads_on_the_requested_device_and_keeps_one_model(whisper_dir: Path) -> None:
    p = FasterWhisperProvider()
    p._load(_req(whisper_dir, "large-v3", "cpu", "int8"))
    p._load(_req(whisper_dir, "large-v3", "cpu", "int8"))             # 2 回目はキャッシュ
    assert _StubWhisperModel.created == [("large-v3", "cpu", "int8")]  # compute_type から cuda を推測しない
    p._load(_req(whisper_dir, "medium", "cpu", "int8"))               # OOM で 1 段落とした後
    assert list(p._models) == [("medium", "int8", "cpu")]             # 大きい方を手放す（握ったままだと落としても空かない）


def test_provider_classifies_load_errors(whisper_dir: Path) -> None:
    p = FasterWhisperProvider()
    _StubWhisperModel.fail = RuntimeError("CUDA failed with error out of memory")
    with pytest.raises(OOMError):
        p._load(_req(whisper_dir, "large-v3"))
    # CUDA という語だけでは OOM にしない。非対応ビルド・ドライバ未導入はモデルを落としても直らない
    _StubWhisperModel.fail = RuntimeError("This CTranslate2 package was not compiled with CUDA support")
    with pytest.raises(RuntimeError) as e:
        p._load(_req(whisper_dir, "large-v3"))
    assert not isinstance(e.value, OOMError) and not is_oom_message(str(e.value))
    _StubWhisperModel.fail = None
    with pytest.raises(ModelMissingError):
        p._load(_req(whisper_dir, "small"))                           # model.bin がない


# ---- プロセスプール（実プロセス。基本設計 §5.1「プールの再生成が必要」） ----

def _probe(mode: str) -> STTRequest:
    return STTRequest(pcm=b"", model_name=mode, compute_type="int8", models_dir="", language=None)


async def test_pool_is_rebuilt_after_a_timeout() -> None:
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        with pytest.raises(asyncio.TimeoutError):
            await ex.transcribe(_probe("hang"), 1.0)                  # ワーカーは 60 秒眠る
        # 固まったワーカーを止めて作り直す。直さないと 1 本しかないワーカーが塞がり、次のジョブも待ち時間で落ちる
        result = await ex.transcribe(_probe("ok"), 30.0)
        assert result.model_name == "ok" and ex.recycle_count == 1
    finally:
        ex.shutdown()


async def test_pool_is_rebuilt_after_a_worker_crash() -> None:
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        with pytest.raises(OOMError):                                 # OS に殺された・ネイティブ層で落ちた
            await ex.transcribe(_probe("die"), 30.0)
        # 作り直さないと BrokenProcessPool のまま、以後の STT が再起動まで全部失敗する
        result = await ex.transcribe(_probe("ok"), 30.0)
        assert result.model_name == "ok" and ex.recycle_count == 1
    finally:
        ex.shutdown()


@pytest.mark.parametrize("pinned_by", ["job", "meeting"])
@pytest.mark.parametrize("stt_status", ["pending", "processing"])
async def test_overlap_follows_the_model_the_job_will_load(ctx: AppContext, pinned_by: str, stt_status: str) -> None:
    """STT と要約を重ねてよいかは、選定中のモデルではなく、ジョブが実際に読むモデルの目安で決める。再実行の sttModel と、前のモデルのままの会議は
    選定と違うモデルで走る。large-v3（3 GiB）と 8B 級（5 GiB）は 6 GiB に載らない。"""
    # Arrange: 選定は small（0.5 GiB）なので、選定だけを見れば重ねられる
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm = tiers.classify(ctx.hardware), "llama3.1:8b"
    ctx.models.stt = tiers.select_stt(ctx.models.tier, {"small"}, None, "small", "cuda")
    ctx.models.allow_concurrent_stt_and_llm = tiers.allow_concurrent_stt_and_llm(ctx.models.tier, ctx.hardware, ctx.models.stt, 5 * GIB)
    assert ctx.models.allow_concurrent_stt_and_llm
    runner = JobRunner(ctx, {})

    async def seed(model: str) -> None:
        by_job, by_meeting = (model, None) if pinned_by == "job" else (None, model)
        async with ctx.db.write() as conn:
            conn.execute("DELETE FROM meetings")
            for mid, used in (("m-stt", by_meeting), ("m-llm", None)):
                conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                             "VALUES (?,'t','transcribing',0,16000,1,?,1,1)", (mid, used))
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,model_name,created_at,updated_at) VALUES ('stt','m-stt','transcribe_chunk',?,?,1,1)",
                         (stt_status, by_job))
            if stt_status == "pending":       # 要約の途中で STT を始めてよいか。processing は、STT の途中で要約を始めてよいか
                conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m-llm','synthesize_minutes','processing',1,1)")
    blocked = "transcribe_chunk" if stt_status == "pending" else "synthesize_minutes"
    # Act / Assert: 選定と同じ small なら従来どおり重ねる
    await seed("small")
    assert blocked in runner.allowed_types()
    await seed("large-v3")
    assert blocked not in runner.allowed_types()


async def test_waiting_job_does_not_block_overlap_before_it_can_run(ctx: AppContext) -> None:
    """まだ実行時刻の来ていない再試行待ち（モデル未配置の待機など）は、いま重ねてよいかに関わらない。"""
    # Arrange
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = tiers.classify(ctx.hardware), "llama3.1:8b", True
    async with ctx.db.write() as conn:
        for mid in ("m-wait", "m-llm"):
            conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                         "VALUES (?,'t','transcribing',0,16000,1,1,1)", (mid,))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,model_name,next_run_at,created_at,updated_at) "
                     "VALUES ('stt','m-wait','transcribe_chunk','retrying','large-v3',?,1,1)", (now_ms() + 300_000,))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m-llm','synthesize_minutes','processing',1,1)")
    # Act / Assert
    assert "transcribe_chunk" in JobRunner(ctx, {}).allowed_types()


# ---- ダウングレード（基本設計 §7.3） ----

async def _two_leased_transcribe_jobs(client: httpx.AsyncClient, ctx: AppContext) -> tuple[JobRunner, JobRunner, list]:  # type: ignore[type-arg]
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    r1, r2 = JobRunner(ctx, HANDLERS, 0), JobRunner(ctx, HANDLERS, 1)
    assert await r1.run_once() and await r1.run_once()                # vad 2 件 → transcribe 2 件（model_name は small）
    jobs = []
    async with ctx.db.write() as conn:
        for r in (r1, r2):
            jobs.append(repo.lease_job(conn, r.owner, ["transcribe_chunk"], now_ms(), LEASE_MS))
    assert all(j is not None and j.model_name == "small" for j in jobs)
    return r1, r2, jobs


async def test_two_jobs_failing_with_oom_on_the_same_model_downgrade_once(client: httpx.AsyncClient, ctx: AppContext) -> None:
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    await r2._on_failure(j2, OOMError("out of memory"), 0)            # small で走っていた。base の失敗ではない
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"  # tiny まで 2 段落とさない
        # 2 件目の再試行も落とした後のモデルで走る。small のままだと OOM を繰り返し、回数切れで merge を止める
        assert [(j.status, j.model_name) for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"] == [("retrying", "base")] * 2


async def test_oom_on_a_smaller_model_does_not_move_the_retry_to_a_larger_one(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """会議のモデルがジョブのモデルより大きい（落とした後ではない）なら、OOM したジョブを大きいモデルに替えない。"""
    # Arrange: ジョブは small で作られ、会議のモデルは medium
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="medium")
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j1.id).model_name == "small" and repo.get_meeting(conn, "m-1").stt_model_used == "medium"


async def test_two_manual_jobs_failing_with_oom_on_the_same_model_downgrade_once(client: httpx.AsyncClient, ctx: AppContext,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """手動 STT のジョブは作った時点でモデルが決まっていない（model_name が NULL）。それでも、落とすのはモデル 1 つにつき 1 段。"""
    # Arrange: 無音とみなされた 2 つの Chunk の手動 STT を、同じモデルで並行して走らせる
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await JobRunner(ctx, HANDLERS).run_until_idle()
    for seq in range(2):
        assert (await client.post(f"/v1/meetings/m-1/chunks/mic/{seq}/transcribe")).status_code == 202
    used: list[str] = []
    both = asyncio.Event()

    async def out_of_memory(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        if len(used) == 2:
            both.set()
        await asyncio.wait_for(both.wait(), timeout=5)
        raise OOMError("out of memory")
    monkeypatch.setattr(ctx.stt, "transcribe", out_of_memory)
    # Act
    await asyncio.gather(*(JobRunner(ctx, HANDLERS, i).run_once() for i in range(2)))
    # Assert: small → base（tiny まで落とさない）
    assert used == ["small", "small"]
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"


async def test_downgrade_skips_models_that_are_not_installed(client: httpx.AsyncClient, ctx: AppContext) -> None:
    ctx.models.installed_stt = {"small", "tiny"}                     # base は未配置
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "tiny"  # 未配置の base を選ぶと MODEL_MISSING で止まる


async def test_finished_job_does_not_undo_a_downgrade_made_while_it_ran(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の実行中に、同じ会議の別のジョブの OOM でモデルが落とされても、先に始めたジョブの完了が元のモデルに戻さない（§7.3）。"""
    # Arrange: 会議のモデルが未記録のまま small で走り始め、その間に base へ落とされる
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once()                                    # vad
    real_transcribe = ctx.stt.transcribe

    async def downgraded_meanwhile(req: STTRequest, timeout_s: float) -> STTResult:
        async with ctx.db.write() as conn:
            repo.update_meeting(conn, "m-1", stt_model_used="base")
        return await real_transcribe(req, timeout_s)
    monkeypatch.setattr(ctx.stt, "transcribe", downgraded_meanwhile)
    # Act
    assert await runner.run_once()                                    # transcribe
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "completed"


# ---- モデルの選び直し（起動後に状況が変わる） ----

async def _summary_job(ctx: AppContext):  # type: ignore[no-untyped-def]
    with ctx.db.read() as conn:
        return [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]


async def test_summary_runs_once_ollama_is_started_after_the_server(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  llm_provider: FakeSummaryProvider) -> None:
    llm_provider.models = None                                       # 起動時は Ollama が動いていない
    await refresh_llm(ctx)
    assert ctx.models.llm is None and ctx.models.ollama_reachable is False
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    job = await _summary_job(ctx)
    assert job.status == "retrying" and job.error_class == "PROVIDER_UNREACHABLE"
    llm_provider.models = ["fake-llm"]                               # 利用者が後から Ollama を起動した
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()                                    # サーバーを再起動しなくても拾う
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    assert ctx.models.llm == "fake-llm" and ctx.models.ollama_reachable is True


async def test_ollama_without_models_is_model_missing(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                     llm_provider: FakeSummaryProvider) -> None:
    llm_provider.models = []                                         # 届くがモデルが 1 つもない（ollama pull 前）
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    job = await _summary_job(ctx)
    assert job.error_class == "MODEL_MISSING" and ctx.models.ollama_reachable is True   # 「未起動」と表示しない


async def test_transcribe_runs_once_a_model_is_placed_after_the_server(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    ctx.models.stt, ctx.models.installed_stt = None, set()           # 起動時はモデル未配置
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"][0]
    assert job.status == "retrying" and job.error_class == "MODEL_MISSING"
    d = models_dir.whisper_model_dir(ctx.settings.models_dir, "base")
    d.mkdir(parents=True)
    (d / "model.bin").write_bytes(b"x")                              # 利用者が後から配置した
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert repo.get_meeting(conn, "m-1").status == "completed"


# ---- モデルの取得（基本設計 §7.4：外向き通信の唯一の例外） ----

def test_whisper_files_per_model() -> None:
    small, large = models_dir.whisper_files("small"), models_dir.whisper_files("large-v3")
    assert small == ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")
    # large-v3 は語彙が JSON で、メル 128 本の設定（preprocessor_config.json）がないと特徴量が合わない
    assert large == ("config.json", "tokenizer.json", "vocabulary.json", "preprocessor_config.json", "model.bin")
    assert small[-1] == large[-1] == "model.bin"                      # 配置済みの目印は最後に置く（途中で止まっても配置済みに見えない）


def _mock_client(routes: dict[str, httpx.Response], seen: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        return routes[str(request.url)]
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_checks_the_redirect_target_before_requesting_it(tmp_path: Path) -> None:
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    seen: list[str] = []
    evil = _mock_client({src: httpx.Response(302, headers={"Location": "https://evil.example/model.bin"})}, seen)
    with pytest.raises(models_dir.DisallowedHostError):
        models_dir.download_file(src, tmp_path / "model.bin", client=evil)
    assert seen == ["huggingface.co"] and not (tmp_path / "model.bin").exists()   # 許可外のホストへは要求自体を出さない
    with pytest.raises(models_dir.DisallowedHostError):
        models_dir.download_file("http://huggingface.co/x", tmp_path / "x", client=evil)   # https 以外も拒否


def test_download_follows_the_hf_cdn_redirect(tmp_path: Path) -> None:
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    cdn = "https://us.aws.cdn.hf.co/xet-bridge-us/abc"
    seen: list[str] = []
    client = _mock_client({src: httpx.Response(302, headers={"Location": cdn}), cdn: httpx.Response(200, content=b"weights")}, seen)
    dest = models_dir.download_file(src, tmp_path / "model.bin", client=client)
    assert dest.read_bytes() == b"weights" and seen == ["huggingface.co", "us.aws.cdn.hf.co"]
    assert not (tmp_path / "model.bin.part").exists()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_download_is_synced_before_and_after_it_is_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """取得したファイルは、内容を同期してから置き換え、置き換えの後にディレクトリを root まで同期する。配置済みの判定は model.bin の有無だけなので、
    先に取ったファイルが電源断で欠けたまま model.bin だけが残ると、壊れたモデルを配置済みとみなす。"""
    # Arrange: 内容の同期・置き換え・ディレクトリの同期の順序を記録する
    root = tmp_path / "data"
    root.mkdir()
    dest = root / "models/whisper/tiny/config.json"
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/config.json"
    client = _mock_client({src: httpx.Response(200, content=b"weights")}, [])
    events: list[str] = []
    real_fsync, real_replace = os.fsync, Path.replace

    def recording_fsync(fd: int) -> None:
        st = os.fstat(fd)
        events.append(f"file:{st.st_size}" if stat.S_ISREG(st.st_mode) else "dir")
        real_fsync(fd)

    def recording_replace(self: Path, target: Path) -> Path:
        events.append("replace")
        return real_replace(self, target)
    monkeypatch.setattr(os, "fsync", recording_fsync)
    monkeypatch.setattr(Path, "replace", recording_replace)
    # Act
    models_dir.download_file(src, dest, client=client, root=root)
    # Assert: tiny・whisper・models・data の 4 段
    assert events == ["file:7", "replace", "dir", "dir", "dir", "dir"]


def test_failed_download_sync_leaves_nothing_published_and_can_be_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """内容を同期できなければ置き換えず、.part も残さない。もう一度取得すれば配置できる。"""
    # Arrange
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    dest = tmp_path / "model.bin"

    def failing(_fd: int) -> None:
        raise OSError(5, "Input/output error")
    # Act
    with monkeypatch.context() as m:
        m.setattr(os, "fsync", failing)
        with pytest.raises(OSError):
            models_dir.download_file(src, dest, client=_mock_client({src: httpx.Response(200, content=b"weights")}, []))
    # Assert
    assert list(tmp_path.iterdir()) == []
    models_dir.download_file(src, dest, client=_mock_client({src: httpx.Response(200, content=b"weights")}, []))
    assert dest.read_bytes() == b"weights"


async def test_download_result_is_visible_and_reselects_the_model(client: httpx.AsyncClient, ctx: AppContext,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    ctx.models.stt, ctx.models.installed_stt = None, set()
    fetched: list[str] = []

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        fetched.append(url.rsplit("/", 1)[-1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x")
        return dest

    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "base"})).status_code == 202
    await ctx.downloads.wait()
    assert fetched == list(models_dir.whisper_files("base"))
    body = (await client.get("/v1/models")).json()
    assert body["downloads"] == [{"name": "base", "status": "completed", "error": None}]
    assert [m["name"] for m in body["stt"] if m["installed"] and m["selected"]] == ["base"]   # 再起動なしで使える
    assert ctx.models.stt is not None and ctx.models.stt.name == "base"


async def test_download_failure_is_reported_not_lost(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(url: str, dest: Path, **_: object) -> Path:
        raise models_dir.DisallowedHostError("download host not allowed: evil.example")

    monkeypatch.setattr("minutes_local.api.routes_models.download_file", refused)
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "tiny"})).status_code == 202
    await ctx.downloads.wait()                                       # バックグラウンドのタスクの例外として消えない
    downloads = (await client.get("/v1/models")).json()["downloads"]
    assert downloads == [{"name": "tiny", "status": "failed", "error": "download host not allowed: evil.example"}]
