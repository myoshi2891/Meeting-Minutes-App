# tests/test_stt_runtime.py
"""Fake Provider のテストが通らない経路：デバイスの選定、faster-whisper の呼び出し、プールの作り直し、モデルの選び直し、取得。"""
from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.hw import tiers
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.retry import ModelMissingError, OOMError, is_oom_message
from minutes_local.jobs.runner import LEASE_MS, JobRunner
from minutes_local.jobs.selection import refresh_llm
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.storage import models_dir
from minutes_local.stt.executor import PoolExecutor
from minutes_local.stt.fake_provider import probe_in_worker
from minutes_local.stt.faster_whisper_provider import FasterWhisperProvider
from minutes_local.stt.provider import STTRequest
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


async def test_downgrade_skips_models_that_are_not_installed(client: httpx.AsyncClient, ctx: AppContext) -> None:
    ctx.models.installed_stt = {"small", "tiny"}                     # base は未配置
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "tiny"  # 未配置の base を選ぶと MODEL_MISSING で止まる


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
