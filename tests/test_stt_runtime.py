# tests/test_stt_runtime.py
"""Fake Provider のテストが通らない経路：デバイスの選定、faster-whisper・Silero・Ollama の呼び出し、プールの作り直し、モデルの選び直し、取得。"""
from __future__ import annotations

import asyncio
import errno
import json
import os
import stat
import sys
import threading
import time
import types
from collections.abc import AsyncIterator
from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool, _ExecutorManagerThread
from contextlib import AbstractContextManager, asynccontextmanager
from multiprocessing.process import BaseProcess
from pathlib import Path

import httpx
import pytest

from minutes_local.bootstrap import build_context
from minutes_local.config import Settings
from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.hw import detect, tiers
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.retry import (InvalidAudioError, JobError, JobTimeoutError, ModelMissingError, OOMError, ProviderUnreachableError,
                                      is_oom_message, normalize_exception)
from minutes_local.jobs.runner import LEASE_MS, JobRunner
from minutes_local.jobs.selection import may_overlap, refresh_llm, refresh_stt, select_models
from minutes_local.jobs.sweeper import sweep_once
from minutes_local.llm import ollama_provider
from minutes_local.llm.caveats import caveats_for
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.ollama_provider import OllamaProvider
from minutes_local.llm.provider import LLMRequest, LLMResponse
from minutes_local.storage import models_dir
from minutes_local.storage.model_lock import model_files_lock
from minutes_local.stt import executor
from minutes_local.stt.executor import PoolExecutor
from minutes_local.stt.fake_provider import FakeSTTProvider, probe_in_worker
from minutes_local.stt.faster_whisper_provider import FasterWhisperProvider
from minutes_local.stt.provider import STTRequest, STTResult
from minutes_local.vad import silero_provider
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import CPU_HW, create_meeting, delete_meeting, finalize, put_chunk, sine_pcm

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
    assert tiers.select_llm(tier, available, None, None) == expected
    assert tiers.select_llm(tier, available, 0, available[0]) == available[0]     # 利用者の指定は大きさ・予算を問わない


@pytest.mark.parametrize(("tier", "available", "budget_gib", "expected"), [
    ("gpu_small", ["qwen2.5:7b", "llama3.2:3b"], 4, "llama3.2:3b"),            # 7B 級の目安は 4.5 GiB。4 GiB の GPU に載らない
    ("gpu_small", ["qwen2.5:7b", "llama3.2:3b"], 5, "qwen2.5:7b"),
    ("gpu_small", ["qwen2.5:7b"], 4, None),                                    # 載らないものしか無ければ選ばない（select_stt と同じ）
    ("cpu_only", ["llama2:13b", "gemma2:2b"], 4, "gemma2:2b"),                 # 区分の候補に無い大きさでも、載らないものを先頭だからと選ばない
    ("cpu_only", ["llama3.1:70b", "gemma2:2b"], 8, "gemma2:2b"),               # 表の最大（13B 級の 8 GiB）を超える大きさ
    ("cpu_only", ["mistral:latest"], 1, "mistral:latest"),                     # 大きさを読めなければ除かない（載らないとは言えない）
    ("gpu_medium", ["llama3.1:8b-instruct-fp16"], 6, None),                    # 目安の表は q4 の値。fp16 は 4 倍で、6 GiB には載らない
    ("gpu_medium", ["llama3.1:8b-instruct-fp16", "llama3.1:8b-instruct-q4_K_M"], 6, "llama3.1:8b-instruct-q4_K_M"),
    ("gpu_medium", ["llama3.1:8b-instruct-q8_0", "llama3.2:3b"], 8, "llama3.2:3b"),   # q8 は 2 倍（10 GiB）
    ("gpu_large", ["llama3.1:8b-instruct-q8_0"], 12, "llama3.1:8b-instruct-q8_0"),
    ("gpu_large", ["llama3.1:70b-instruct-q2_K"], 24, "llama3.1:70b-instruct-q2_K"),  # 表の最大を超える大きさは、従来どおり表の最大とだけ比べる
    ("gpu_large", ["llama3.1:70b-instruct-fp16"], 24, None),
])
def test_automatic_llm_selection_stays_within_the_memory_budget(tier: tiers.Tier, available: list[str], budget_gib: int,
                                                                expected: str | None) -> None:
    """自動選定は、目安が予算（VRAM か、GPU が無ければ物理メモリの半分）を超える LLM を選ばない。"""
    assert tiers.select_llm(tier, available, budget_gib * GIB, None) == expected


@pytest.mark.parametrize(("name", "gib"), [
    ("llama3.1:8b", 5), ("llama3.1:8b-instruct-q4_K_M", 5), ("hf.co/x/Llama-3.1-8B-GGUF:IQ4_XS", 5), ("gemma3:8b-it-qat", 5),
    ("llama3.1:8b-instruct-q2_K", 5),              # q4 より小さくても減らさない（少なく見積もらない）
    ("llama3.1:8b-instruct-q5_K_M", 6.25), ("llama3.1:8b-instruct-q6_K", 7.5), ("hf.co/x/Llama-3.1-8B-GGUF:Q8_0", 10), ("qwen3:8b-int8", 10),
    ("llama3.1:8b-instruct-fp16", 20), ("hf.co/x/Llama-3.1-8B-GGUF:BF16", 20), ("hf.co/x/Llama-3.1-8B-GGUF:F32", 40),
    ("mistral:fp16", None), (None, None),
])
def test_llm_estimate_follows_the_quantization(name: str | None, gib: float | None) -> None:
    """目安メモリの表は q4 の値。名前に量子化の表記があれば、ビット数に合わせて増やす。"""
    assert tiers.estimate_llm_bytes(name) == (None if gib is None else gib * GIB)


_GPUS = ("0, GPU-aaaa1111-0000, NVIDIA GeForce GTX 1050, 2048\n"
         "1, GPU-bbbb2222-0000, NVIDIA GeForce RTX 4090, 24564\n")


@pytest.mark.parametrize(("env", "listed", "expected"), [
    ({"CUDA_VISIBLE_DEVICES": "GPU-bbbb2222-0000"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),
    ({"CUDA_VISIBLE_DEVICES": "GPU-bbbb,GPU-aaaa"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),            # 先頭が論理デバイス 0。前方一致でよい
    ({"CUDA_VISIBLE_DEVICES": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),
    ({"CUDA_DEVICE_ORDER": "PCI_BUS_ID"}, _GPUS, ("NVIDIA GeForce GTX 1050", 2048)),
    ({"CUDA_VISIBLE_DEVICES": "1"}, _GPUS, (None, None)),            # 既定の番号は速い順で、nvidia-smi の並び（PCI の順）と対応しない
    ({}, _GPUS, (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "GPU-cccc"}, _GPUS, (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "MIG-aaaa1111-0000"}, _GPUS, (None, None)),          # 分割した一部。1 枚の容量ではない
    ({"CUDA_VISIBLE_DEVICES": "MIG-aaaa1111-0000"}, "0, GPU-aaaa1111-0000, NVIDIA A100, 40960\n", (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "0"}, "0, GPU-aaaa1111-0000, NVIDIA GeForce RTX 3060, 12288\n", ("NVIDIA GeForce RTX 3060", 12288)),   # 1 枚なら迷わない
    ({"CUDA_VISIBLE_DEVICES": "1"}, "0, GPU-a, NVIDIA L4, 23034\n1, GPU-b, NVIDIA L4, 23034\n", ("NVIDIA L4", 23034)),    # どれでも同じ
    ({}, "0, GPU-a, NVIDIA GeForce RTX 3090, 24576\n1, GPU-b, NVIDIA TITAN RTX, 24576\n", (None, 24576)),    # 名前は決まらなくても、容量は決まる
    ({}, "0, GPU-a, NVIDIA GH200, [N/A]\n", (None, None)),
    ({}, "", (None, None)),
], ids=["uuid", "uuid-prefix", "pci-index", "pci-first", "fastest-first-index", "fastest-first", "unknown-uuid", "mig", "mig-single", "single", "identical", "same-memory",
        "no-memory", "no-rows"])
def test_detected_gpu_is_the_one_cuda_runs_on(monkeypatch: pytest.MonkeyPatch, env: dict[str, str], listed: str, expected: tuple[str | None, int | None]) -> None:
    """VRAM は、推論に使う GPU（CUDA の論理デバイス 0）のもの。nvidia-smi は CUDA_VISIBLE_DEVICES を見ずに全部の GPU を並べるので、先頭の行とは限らない。
    どれか分からなければ、別の GPU の容量を使わずに不明にする。容量がどれも同じなら、名前が違っても容量は使う（不明にすると、選定の予算が上限なしになる）。"""
    # Arrange
    for name in ("CUDA_VISIBLE_DEVICES", "CUDA_DEVICE_ORDER"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setattr(detect.shutil, "which", lambda _name: "/usr/bin/nvidia-smi")

    def smi(args: list[str], **_kwargs: object) -> types.SimpleNamespace:
        fields = args[1].removeprefix("--query-gpu=").split(",")
        all_fields = ["index", "uuid", "name", "memory.total"]
        rows = [dict(zip(all_fields, line.split(", "), strict=True)) for line in listed.splitlines()]
        return types.SimpleNamespace(stdout="".join(", ".join(row[f] for f in fields) + "\n" for row in rows))
    monkeypatch.setattr(detect.subprocess, "run", smi)
    # Act
    gpu = detect._detect_cuda()
    # Assert
    name, mib = expected
    assert gpu is not None
    assert (gpu.name, gpu.vram_bytes) == (name, None if mib is None else mib * 1024 * 1024)


def _cuda(vram_gib: int) -> Hardware:
    return Hardware(gpu=GpuInfo(True, "test-gpu", vram_gib * GIB, "cuda"), cpu_cores=8, total_memory_bytes=32 * GIB, free_disk_bytes=GIB)


async def test_startup_and_refresh_select_the_llm_with_the_same_budget(ctx: AppContext, llm_provider: FakeSummaryProvider) -> None:
    """起動時も起動後の選び直しも、同じ予算で LLM を選ぶ。利用者の指定は予算を問わない。"""
    # Arrange: 4 GiB の GPU（gpu_small の候補は 7B 級・3B 級の順）
    ctx.hardware = _cuda(4)
    available = ["qwen2.5:7b", "llama3.2:3b"]
    llm_provider.models = available
    # Act / Assert
    ctx.models = select_models(ctx.settings, ctx.hardware, available, True)
    assert ctx.models.llm == "llama3.2:3b"
    ctx.models.llm = None
    await refresh_llm(ctx)
    assert ctx.models.llm == "llama3.2:3b"
    ctx.settings = ctx.settings.with_overrides({"llm_model": "qwen2.5:7b"})
    await refresh_llm(ctx)
    assert ctx.models.llm == "qwen2.5:7b"
    assert select_models(ctx.settings, ctx.hardware, available, True).llm == "qwen2.5:7b"


@pytest.mark.parametrize(("vram_gib", "llm", "allowed"), [
    (8, "llama3.1:8b", True),              # 8 - 1（medium）= 7 GiB に 5 GiB
    (8, "llama2:13b", False),              # 8 GiB は載らない
    (8, "gemma2:9b", False),               # 表に無い大きさは、それ以上で最小の表の値（13b の 8 GiB）で見積もる
    (20, "llama3.1:8b-instruct-fp16", False),    # 目安は 20 GiB。q4 の値（5 GiB）で決めると重ねてしまう
    (12, "llama3.1:8b-instruct-q8_0", False),    # 10 GiB。12 - 1.5 × 2 本 = 9 GiB
    (24, "llama3.1:8b-instruct-q8_0", True),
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


@pytest.mark.parametrize(("vram_gib", "workers", "llm", "allowed"), [
    (12, None, "llama2:13b", False),       # 12 - 3 × 2 本 = 6 GiB に 8 GiB は載らない（1 本分だけ引くと 9 GiB で載ってしまう）
    (12, None, "llama3.1:8b", True),       # 6 GiB に 5 GiB
    (16, None, "llama2:13b", True),
    (12, 1, "llama2:13b", True),           # 1 本なら 9 GiB 残る
    (16, 4, "llama3.1:8b", False),         # 設定で 4 本にした
])
async def test_overlap_counts_every_resident_stt_worker(ctx: AppContext, vram_gib: int, workers: int | None, llm: str, allowed: bool) -> None:
    """ワーカーは 1 本ずつモデルを抱え、ジョブが終わっても手放さない。重ねてよいかは、全部の本数分を引いた残りで決める。"""
    # Arrange: large-v3（目安 3 GiB）を配置した GPU（gpu_large。既定の本数は 2）
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "large-v3")
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    if workers is not None:
        ctx.settings = ctx.settings.with_overrides({"max_concurrent_stt": workers})
    # Act
    selected = select_models(ctx.settings, _cuda(vram_gib), [llm], True)
    # Assert
    assert selected.stt is not None and (selected.stt.name, selected.max_concurrent_stt) == ("large-v3", workers or 2)
    assert selected.allow_concurrent_stt_and_llm is allowed


@pytest.mark.parametrize(("hardware", "expected_s"), [
    (CPU_HW, 1800.0),
    (_cuda(4), 600.0),
    (Hardware(gpu=GpuInfo(True, "apple-silicon", 8 * GIB, "apple"), cpu_cores=8, total_memory_bytes=16 * GIB, free_disk_bytes=GIB), 600.0),
], ids=["cpu_only", "gpu_small", "apple"])
async def test_llm_read_timeout_follows_the_tier(settings: Settings, monkeypatch: pytest.MonkeyPatch, hardware: Hardware, expected_s: float) -> None:
    """LLM の応答の上限は、GPU の無い区分だけ 1,800 秒（基本設計 §12.2）。600 秒で切ると、CPU で正常に進んでいる要約が時間切れを繰り返す。"""
    # Arrange: 実際の Ollama には問い合わせない
    async def no_models(_self: OllamaProvider) -> list[str]:
        return []
    monkeypatch.setattr(OllamaProvider, "list_models", no_models)
    # Act
    ctx = await build_context(settings, stt_provider=FakeSTTProvider(), vad_provider=FakeVADProvider(), hardware=hardware)
    # Assert: 接続の上限は区分で変えない
    try:
        assert isinstance(ctx.llm, OllamaProvider)
        assert (ctx.llm._timeout.read, ctx.llm._timeout.connect) == (expected_s, 10.0)
    finally:
        ctx.stt.shutdown()
        ctx.db.close()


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
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", hw, stt, 5 * GIB, 1) is False
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", _cuda(8), stt, 5 * GIB, 1) is True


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


@pytest.mark.parametrize(("full", "last_samples", "voiced_ms"), [
    (15, 320, 500.0),     # ちょうど 500ms の発話。最後の 20ms を捨てると 480ms になり、min_voiced_ms（500ms）に届かない
    (7, 416, 250.0),      # 224 + 26ms = 250ms。min_speech_ms に届く
    (7, 256, 0.0),        # 224 + 16ms = 240ms。窓の数（8）では 256ms とみなしてしまう
    (0, 100, 0.0),
])
def test_last_partial_window_counts_only_its_audio(full: int, last_samples: int, voiced_ms: float) -> None:
    """最後の短い窓は、0 で埋めた分を除いた音声の長さだけ数える（基本設計 §13.1）。"""
    # Arrange
    probs = [0.9] * (full + 1)
    # Act
    voiced = silero_provider.voiced_windows(probs, 0.5, 250, last=last_samples / silero_provider.WINDOW)
    # Assert
    assert voiced * silero_provider.WINDOW_MS == voiced_ms


@pytest.mark.parametrize(("samples", "frames", "has_voice", "ratio"), [
    (8000, 16, True, 1.0),                  # 500ms の発話。15.625 窓
    (7999, 16, False, 1.0),                 # 500ms に 1 サンプル足りない。埋めた分を数えると 512ms になる
    (8192, 16, True, 1.0),                  # 割り切れる長さでは、空の窓を足さない
    (100, 1, False, 0.0),
    (0, 0, False, 0.0),
])
def test_silero_reads_the_last_partial_window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, samples: int, frames: int,
                                              has_voice: bool, ratio: float) -> None:
    """窓に満たない最後の音声も、0 で埋めてモデルに渡す（捨てない）。長さの判定には埋めた分を含めない。"""
    np = pytest.importorskip("numpy")   # numpy は extras（stt / cuda）。無い環境では上の集計のテストだけを走らせる
    # Arrange: どの窓も音声と答えるモデル
    seen: list[object] = []

    class Session:
        def __init__(self, *_args: object, **_kwargs: object) -> None: ...

        def run(self, _outputs: object, inputs: dict[str, object]) -> tuple[object, object]:
            seen.append(inputs["input"])
            return np.array([[0.9]], dtype=np.float32), inputs["state"]
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(SessionOptions=types.SimpleNamespace, InferenceSession=Session))
    provider = silero_provider.SileroVADProvider(tmp_path / "silero_vad.onnx")
    # Act
    result = provider.detect(b"\x00\x40" * samples)
    # Assert: モデルが受け取る形は、どの窓でも（文脈 + 窓）の固定長
    assert (len(seen), result.has_voice, result.voiced_ratio) == (frames, has_voice, ratio)
    assert all(x.shape == (1, silero_provider.CONTEXT + silero_provider.WINDOW) for x in seen)  # type: ignore[attr-defined]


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


@pytest.mark.parametrize(("body", "expected"), [
    (b'{"models": []}', []),                                                # 届くがモデルが無い
    (b'{"models": [{"name": "llama3.1:8b"}, {"size": 1}]}', ["llama3.1:8b"]),
    (b'{"models": {"name": "llama3.1:8b"}}', None),                         # 一覧の形でない。[] にすると「モデルが無い」になる
    (b'{"models": "llama3.1:8b"}', None), (b'{"models": null}', None), (b"{}", None), (b"[]", None), (b"not json", None),
])
async def test_ollama_malformed_inventory_is_not_an_empty_one(body: bytes, expected: list[str] | None) -> None:
    """一覧の形が違う応答は「届かない」（None）にする。空の一覧として扱うと、モデルが無い（MODEL_MISSING）と案内し、利用者は入れ直しても直らない。"""
    async with _http_server("200 OK", body) as (url, _received):
        assert await OllamaProvider(url, 2.0, 2.0).list_models() == expected


@pytest.mark.parametrize("body", [b'{"message": null}', b'{"message": "text"}', b"null", b"[]", b"{}", b"not json"])
async def test_ollama_malformed_response_is_unreachable(body: bytes) -> None:
    """形の違う応答は、欠けた項目と同じく「届かない」として待つ（回数を使わない）。TypeError のまま上げると INTERNAL として回数切れになる。"""
    async with _http_server("200 OK", body) as (url, _received):
        with pytest.raises(ProviderUnreachableError, match="malformed response"):
            await OllamaProvider(url, 2.0, 2.0).generate(_LLM_REQUEST)


@pytest.mark.parametrize("body", [b"[" * 200_000 + b"]" * 200_000, b'{"models": ' + b"[" * 200_000 + b"]" * 200_000 + b"}"], ids=["array", "models"])
async def test_ollama_response_nested_beyond_the_decoder_limit_is_a_failed_response(body: bytes) -> None:
    """入れ子が JSON の読み取りの上限を超えた応答（RecursionError）も、壊れた応答と同じに扱う。ValueError ではないので、捕まえないと要約が INTERNAL になる。"""
    async with _http_server("200 OK", body) as (url, _):
        provider = OllamaProvider(url, 2.0, 5.0)
        assert await provider.list_models() is None
        with pytest.raises(ProviderUnreachableError):
            await provider.generate(_LLM_REQUEST)


async def test_ollama_inventory_has_a_total_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """モデルの一覧の期限は、応答の全体に掛ける。httpx の期限は 1 回の読み取りごとなので、少しずつ届く応答では、要約の開始と設定画面がいつまでも待つ。"""
    # Arrange: 期限より短い間隔で 1 バイトずつ、期限を過ぎても送り続ける
    monkeypatch.setattr(ollama_provider, "INVENTORY_TIMEOUT_S", 0.3)
    sent = 0

    async def trickle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal sent
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
        try:
            while not writer.is_closing() and sent < 100:
                writer.write(b" ")
                await writer.drain()
                sent += 1
                await asyncio.sleep(0.05)
        except ConnectionError:
            pass            # 期限で切られた
        finally:
            writer.close()
    server = await asyncio.start_server(trickle, "127.0.0.1", 0)
    async with server:
        provider = OllamaProvider(f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}", 2.0, 2.0)
        # Act
        models = await asyncio.wait_for(provider.list_models(), 3)
    # Assert: 送り終わり（5 秒）を待っていない
    assert models is None
    assert 0 < sent < 50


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


@pytest.mark.parametrize(("message", "oom"), [
    ("CUDA failed with error out of memory", True),
    ("cuBLAS failed with status CUBLAS_STATUS_ALLOC_FAILED", True),
    ("CUDA_ERROR_OUT_OF_MEMORY", True),
    ("std::bad_alloc", True),                                                       # CPU の確保の失敗（CTranslate2 の CPU の allocator）
    # ライブラリが無い・GPU の異常などは、モデルを小さくしても直らない
    ("Library libcublas.so.12 is not found or cannot be loaded", False),
    ("cuBLAS failed with status CUBLAS_STATUS_NOT_INITIALIZED", False),
    ("cuBLAS failed with status CUBLAS_STATUS_EXECUTION_FAILED", False),
    ("CUDA error: device-side assert triggered", False),
])
async def test_only_memory_errors_lower_the_model(whisper_dir: Path, message: str, oom: bool) -> None:
    """メモリ不足とみなすのは、メモリ不足・確保の失敗を名指しする文言だけ。cuBLAS のほかの失敗まで含めると、会議のモデルを tiny まで落として失敗する。"""
    # Arrange
    _StubWhisperModel.fail = RuntimeError(message)
    # Act
    with pytest.raises(Exception) as raised:
        FasterWhisperProvider()._load(_req(whisper_dir, "large-v3"))
    # Assert: Provider と Runner（normalize_exception）が同じ規則で判定する
    assert isinstance(raised.value, OOMError) is oom
    assert (normalize_exception(RuntimeError(message)).error_class == "OOM") is oom


@pytest.mark.parametrize("message", ["", "Unable to allocate 1.8 MiB for an array"])
def test_python_memory_error_is_oom_whatever_it_says(message: str) -> None:
    """MemoryError は文言が空のことが多い（PCM の変換の確保の失敗など）。文言ではなく型で OOM にする。ほかの例外は従来どおり。"""
    err = normalize_exception(MemoryError(message))
    assert err.error_class == "OOM"
    assert err.message                    # 空の last_error を残さない
    assert normalize_exception(ValueError("")).error_class == "INTERNAL"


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


@pytest.mark.parametrize("failure", ["die", "hang"])
@pytest.mark.parametrize("healthy_first", [True, False])
async def test_only_the_request_whose_worker_failed_is_blamed(failure: str, healthy_first: bool) -> None:
    """並行した 2 件のうち、失敗にするのは自分のワーカーが落ちた・固まった方だけ。1 つのプールを共有すると、落ちたときにどちらの要求も同じ例外を受け、
    先に気づいた方（先に始めた方）が原因にされる。無事な会議のモデルを落とし、落ちたモデルはそのまま再試行する。"""
    # Arrange
    ex = PoolExecutor(2, fn=probe_in_worker)
    order = ["slow", failure] if healthy_first else [failure, "slow"]
    try:
        # Act
        results = await asyncio.gather(*(ex.transcribe(_probe(mode), 1.0 if mode == "hang" else 30.0) for mode in order), return_exceptions=True)
        outcome = dict(zip(order, results, strict=True))
        # Assert: 無事な方は最後まで走る。落ちた方のワーカーだけを作り直し、次の要求はそのまま走る
        assert isinstance(outcome["slow"], STTResult)
        assert isinstance(outcome[failure], OOMError if failure == "die" else asyncio.TimeoutError)
        assert ex.recycle_count == 1
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_crash_is_reported_as_oom_even_if_a_waiting_request_takes_over_the_worker() -> None:
    """落ちたワーカーの空きを待つ要求があっても、落ちた要求は OOM のまま（モデルを 1 段落として再試行する）。待っていた要求が先に作り直し、
    落ちた要求が「ほかが止めた」とみなすと、同じモデルのまま再試行して、また落ちる。"""
    # Arrange: ワーカーは 1 本。2 件目は空きを待つ
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        # Act
        crashed, waited = await asyncio.gather(ex.transcribe(_probe("die"), 30.0), ex.transcribe(_probe("ok"), 30.0), return_exceptions=True)
        # Assert
        assert isinstance(crashed, OOMError)
        assert isinstance(waited, STTResult)
        assert ex.recycle_count == 1
    finally:
        ex.shutdown()


async def test_request_stopped_by_release_is_not_reported_as_oom() -> None:
    """release_models が止めたワーカーの要求は、メモリ不足とみなさない（モデルを落とさずに再試行する）。"""
    # Arrange: 走っている推論。実プロセスでは、始まる前に止めると取り消しになるので、渡した時点で実行中にするプールを使う
    ex, pool = PoolExecutor(1, fn=probe_in_worker), _ManualPool()
    ex._workers[0].pool = pool  # type: ignore[assignment]
    running = asyncio.create_task(ex.transcribe(_probe("first"), 30.0))
    await asyncio.sleep(0)
    # Act: 止められたプールは、走っていた推論を BrokenProcessPool で終わらせる
    ex.release_models()
    pool.futures[0].set_exception(BrokenProcessPool("stopped"))
    (stopped,) = await asyncio.wait_for(asyncio.gather(running, return_exceptions=True), 5)
    # Assert
    assert isinstance(stopped, JobError) and not isinstance(stopped, OOMError)
    assert (ex.recycle_count, pool.stopped) == (1, True)
    ex.shutdown()


async def test_worker_that_died_while_idle_is_not_blamed_on_the_next_request() -> None:
    """待機中に落ちたワーカー（OS のメモリ不足による kill など）は、次の要求のせいにしない。作り直して、その要求を走らせる。"""
    # Arrange
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        await ex.transcribe(_probe("ok"), 30.0)
        pool = ex._workers[0].pool
        for process in list(pool._processes.values()):
            process.kill()
            process.join(10)
        async with asyncio.timeout(10):
            while not pool._broken:                                   # プールの管理スレッドが気づくまで
                await asyncio.sleep(0.01)
        # Act / Assert
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok"
        assert ex.recycle_count == 1
    finally:
        ex.shutdown()


class _ManualPool:
    """推論がいつ終わるかをテストが決めるプール。"""

    def __init__(self) -> None:
        self.futures: list[Future[STTResult]] = []
        self.starts = True          # False なら、渡された推論を始めない（取り消せる）
        self.stopped = False

    def submit(self, _fn: object, _req: STTRequest) -> Future[STTResult]:
        future: Future[STTResult] = Future()
        if self.starts:
            future.set_running_or_notify_cancel()
        self.futures.append(future)
        return future

    def kill_workers(self) -> None:
        self.stopped = True

    def shutdown(self, **_kwargs: object) -> None:
        self.stopped = True


async def test_late_timeout_does_not_stop_the_worker_reused_by_another_request() -> None:
    """推論が終わるのと同時に期限が来ると、空いたワーカーで次の要求が始まった後に、前の要求が打ち切りに気づく。そこでワーカーを止めると、
    無関係な次の要求が失敗する。"""
    # Arrange: 1 件目が走り、2 件目がワーカーの空きを待つ
    ex, pool = PoolExecutor(1, fn=probe_in_worker), _ManualPool()
    ex._workers[0].pool = pool  # type: ignore[assignment]
    first = asyncio.create_task(ex.transcribe(_probe("first"), 0.2))
    second = asyncio.create_task(ex.transcribe(_probe("second"), 30.0))
    await asyncio.sleep(0)
    assert len(pool.futures) == 1
    # Act: 1 件目が終わった後（プールの管理スレッドが知らせる）、イベントループが次に回るまでに期限が過ぎる
    ending = threading.Thread(target=pool.futures[0].set_result, args=(STTResult(segments=(), language="ja", model_name="first"),))
    ending.start()
    ending.join()
    time.sleep(0.25)
    with pytest.raises(asyncio.TimeoutError):
        await first
    # Assert: 2 件目は同じワーカーで始まっていて、止められない
    assert len(pool.futures) == 2
    assert (ex.recycle_count, pool.stopped) == (0, False)
    pool.futures[1].set_result(STTResult(segments=(), language="ja", model_name="second"))
    assert (await asyncio.wait_for(second, 5)).model_name == "second"
    ex.shutdown()


async def test_cancelled_request_keeps_its_worker_busy_until_it_ends() -> None:
    """待つ側が取り消されても、推論のワーカーは止まらない。空いたとみなして次の要求を渡すと、終わるまで順番待ちになる。"""
    # Arrange: 1 件目の推論が走っている間に取り消す。busy は渡した時点で立ち、プールがまだ始めていない推論は取り消せてしまうので、
    # 走り始めたことは、渡した時点で実行中にするプールで決める
    ex, pool = PoolExecutor(2, fn=probe_in_worker), _ManualPool()
    running = ex._workers[0]
    running.pool = pool  # type: ignore[assignment]
    try:
        cancelled = asyncio.create_task(ex.transcribe(_probe("first"), 30.0))
        await asyncio.sleep(0)
        assert [f.running() for f in pool.futures] == [True]
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
        # Act / Assert: 空いている方のワーカーで走る（走っている方に渡すと、終わらない）
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok"
        assert len(pool.futures) == 1
        assert (ex.recycle_count, pool.stopped, running.busy) == (0, False, True)
        # Act / Assert: 推論が終われば空く
        pool.futures[0].set_result(STTResult(segments=(), language="ja", model_name="first"))
        async with asyncio.timeout(5):
            while running.busy:
                await asyncio.sleep(0)
    finally:
        ex.shutdown()


async def test_worker_that_died_after_its_request_was_cancelled_is_replaced() -> None:
    """取り消された要求のワーカーが後から落ちたら、失敗を受け取る要求はもう無い。それでも作り直し、次の要求を走らせる（塞がったままにしない）。"""
    # Arrange: 走っている推論の要求を取り消す
    ex, pool = PoolExecutor(1, fn=probe_in_worker), _ManualPool()
    ex._workers[0].pool = pool  # type: ignore[assignment]
    try:
        cancelled = asyncio.create_task(ex.transcribe(_probe("first"), 30.0))
        await asyncio.sleep(0)
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
        # Act
        pool.futures[0].set_exception(BrokenProcessPool("killed"))
        # Assert
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok"
        assert ex.recycle_count == 1
    finally:
        ex.shutdown()


@pytest.mark.parametrize("failure", ["crash", "timeout"])
async def test_worker_is_replaced_later_if_a_new_pool_cannot_be_created_now(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    """ワーカーが落ちた・固まったときに、資源の不足（ファイル記述子など）で新しいプールを作れなくても、失敗の理由を変えず、待っている要求を
    止めたままにしない。資源が戻れば、次の要求が作り直したワーカーで走る。"""
    # Arrange: 1 件目が走り、2 件目がワーカーの空きを待つ。新しいプールは作れない
    ex, pool = PoolExecutor(1, fn=probe_in_worker), _ManualPool()
    ex._workers[0].pool = pool  # type: ignore[assignment]

    def exhausted(*_args: object, **_kwargs: object) -> None:
        raise OSError(errno.EMFILE, "Too many open files")
    try:
        with monkeypatch.context() as m:
            m.setattr(executor, "ProcessPoolExecutor", exhausted)
            first = asyncio.create_task(ex.transcribe(_probe("first"), 30.0 if failure == "crash" else 0.05))
            waiting = asyncio.create_task(ex.transcribe(_probe("ok"), 30.0))
            await asyncio.sleep(0)
            # Act
            if failure == "crash":
                pool.futures[0].set_exception(BrokenProcessPool("killed"))
            failed, waited = await asyncio.wait_for(asyncio.gather(first, waiting, return_exceptions=True), 5)
        # Assert: 固まったワーカーは、代わりを作れなくても止める
        assert isinstance(failed, OOMError if failure == "crash" else asyncio.TimeoutError)
        assert isinstance(waited, OSError) and waited.errno == errno.EMFILE
        assert pool.stopped
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_request_whose_process_could_not_start_is_not_run_later(monkeypatch: pytest.MonkeyPatch) -> None:
    """プロセスを起動できなかった要求は失敗で返る。プールの列に残すと、資源が戻った後、次の要求がその推論の終わりを待つ。"""
    # Arrange
    ex = PoolExecutor(1, fn=probe_in_worker)

    def exhausted(_pool: object) -> None:
        raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
    try:
        with monkeypatch.context() as m:
            m.setattr(executor.ProcessPoolExecutor, "_adjust_process_count", exhausted)
            with pytest.raises(OSError):
                await ex.transcribe(_probe("hang"), 15.0)
        # Act / Assert
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_process_of_a_pool_that_could_not_take_its_first_request_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    """プロセスを起動した後に、プールの管理スレッドを起動できないことがある（スレッド数の上限など）。プールを捨てるだけでは、誰も使わない
    プロセスがサーバーの終了まで残る。"""
    # Arrange
    ex = PoolExecutor(1, fn=probe_in_worker)
    spawned: list[BaseProcess] = []

    def exhausted(thread: _ExecutorManagerThread) -> None:
        spawned.extend(thread.processes.values())
        raise RuntimeError("can't start new thread")
    try:
        # Act: 例外（failure）は最後まで持っておく。手放すとプールのセマフォも消え、起動中のプロセスが止めなくても落ちて、確かめにならない
        with monkeypatch.context() as m:
            m.setattr(_ExecutorManagerThread, "start", exhausted)
            with pytest.raises(RuntimeError) as failure:
                await ex.transcribe(_probe("hang"), 15.0)
        # Assert
        assert "can't start new thread" in str(failure.value)
        assert len(spawned) == 1
        await asyncio.to_thread(spawned[0].join, 5)
        assert not spawned[0].is_alive()
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok"
    finally:
        for process in spawned:
            process.kill()
        ex.shutdown()


async def test_pool_reports_and_releases_the_models_its_workers_hold() -> None:
    """ワーカーはジョブが終わってもモデルを抱えたまま。どのモデルを読んだかを答え、手放した後は空になり、次の STT はそのまま走る。"""
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        ex.release_models()                                           # まだ何も読んでいなければ作り直さない
        assert (set(ex.resident_models()), ex.recycle_count) == (set(), 0)
        await ex.transcribe(_probe("ok"), 30.0)
        assert set(ex.resident_models()) == {"ok"}
        ex.release_models()
        assert (set(ex.resident_models()), ex.recycle_count) == (set(), 1)
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_replaced_model_is_counted_until_the_worker_finishes_with_the_next_one() -> None:
    """別のモデルの要求を渡しただけでは、ワーカーは前のモデルを手放していない（手放すのは、次のモデルを読み始めるとき）。次のモデルでの推論が
    成功するまで両方を数える。渡した時点で前のモデルを忘れると、小さいモデルだけを見て、大きいモデルが残るメモリに LLM を重ねる。"""
    # Arrange: 前のモデルを抱えたワーカー
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        await ex.transcribe(_probe("ok"), 30.0)
        # Act: 別のモデルの要求を渡す
        switching = asyncio.create_task(ex.transcribe(_probe("slow"), 30.0))
        async with asyncio.timeout(10):
            while not ex._workers[0].busy:
                await asyncio.sleep(0.01)
        # Assert
        assert set(ex.resident_models()) == {"ok", "slow"}
        await switching
        assert set(ex.resident_models()) == {"slow"}
    finally:
        ex.shutdown()


async def test_failed_request_does_not_confirm_that_the_previous_model_was_released() -> None:
    """失敗した要求からは、前のモデルを手放したかが分からない。次の成功か、ワーカーの作り直しまで数え続ける。"""
    # Arrange
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        await ex.transcribe(_probe("ok"), 30.0)
        failing = _probe("fail")
        # Act
        with pytest.raises(RuntimeError):
            await ex.transcribe(failing, 30.0)
        # Assert
        assert set(ex.resident_models()) == {"ok", "fail"}
        ex.release_models()
        assert set(ex.resident_models()) == set()
        await ex.transcribe(_probe("ok"), 30.0)
        assert set(ex.resident_models()) == {"ok"}
    finally:
        ex.shutdown()


@pytest.mark.parametrize("previous", [None, "large-v3"])
async def test_request_cancelled_before_it_starts_leaves_the_worker_as_it_was(previous: str | None) -> None:
    """ワーカーに届く前に取り消された要求のモデルは、読み込まれていない。抱えているとみなすと、載る要約を待たせ、次の要求を渡すワーカーの
    順（reuse_rank）も誤って、別のワーカーに同じモデルをもう 1 つ読ませる。"""
    # Arrange: previous を抱えたワーカー（None は、まだ何も読んでいない）
    ex, pool = PoolExecutor(1, fn=probe_in_worker), _ManualPool()
    worker = ex._workers[0]
    worker.pool = pool  # type: ignore[assignment]
    if previous is not None:
        loading = asyncio.create_task(ex.transcribe(_probe(previous), 30.0))
        await asyncio.sleep(0)
        pool.futures[0].set_result(STTResult(segments=(), language="ja", model_name=previous))
        await loading
    # Act
    pool.starts = False
    cancelled = asyncio.create_task(ex.transcribe(_probe("tiny"), 30.0))
    await asyncio.sleep(0)
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    async with asyncio.timeout(5):
        while worker.busy:
            await asyncio.sleep(0)
    # Assert
    assert pool.futures[-1].cancelled()
    assert set(ex.resident_models()) == ({previous} if previous is not None else set())
    assert worker.model == previous
    ex.shutdown()


async def test_overlap_counts_a_model_left_in_an_idle_worker(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """実行中・待機中の STT が無くても、前のジョブで読んだ大きいモデルを抱えたワーカーがあれば、その分を引いて決める。"""
    # Arrange: 選定は small（0.5 GiB）で 8B 級（5 GiB）と重ねられる 6 GiB の GPU
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = tiers.classify(ctx.hardware), "llama3.1:8b", True
    # Act / Assert: large-v3（3 GiB）の再実行が終わった後は、残り 3 GiB で載らない
    monkeypatch.setattr(ctx.stt, "resident_models", lambda: frozenset({"small"}), raising=False)
    assert may_overlap(ctx, [])
    monkeypatch.setattr(ctx.stt, "resident_models", lambda: frozenset({"small", "large-v3"}), raising=False)
    assert not may_overlap(ctx, [])


@pytest.mark.parametrize(("overlap", "stt_status", "released"), [
    (False, None, True), (True, None, False),
    (False, "processing", False),          # 判定の間に状態が変わっても、走っている STT のワーカーは止めない
    (False, "handler", False),             # 行が消えた試行（STT の再実行・会議の削除）の推論も止めない
])
async def test_summary_that_cannot_overlap_starts_after_idle_workers_release(ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                            overlap: bool, stt_status: str | None, released: bool) -> None:
    """重ねない設定では、STT が終わっていてもワーカーがモデルを抱えている。手放してから要約を始める（始めないと LLM の分が空かない）。"""
    # Arrange
    ctx.models.allow_concurrent_stt_and_llm = overlap
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m','synthesize_minutes','pending',1,1)")
        if stt_status == "handler":
            ctx.stt_in_flight = 1
        elif stt_status is not None:
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('stt','m','transcribe_chunk',?,1,1)",
                         (stt_status,))
    events: list[str] = []
    monkeypatch.setattr(ctx.stt, "release_models", lambda: events.append("release"), raising=False)

    async def summarize(_ctx: AppContext, _job: Job) -> str | None:
        events.append("summary")
        return None
    runner = JobRunner(ctx, {"synthesize_minutes": summarize})
    monkeypatch.setattr(runner, "allowed_types", lambda: ["synthesize_minutes"])
    # Act
    assert await runner.run_once()
    # Assert
    assert events == (["release", "summary"] if released else ["summary"])


@pytest.mark.parametrize("pinned_by", ["job", "meeting"])
@pytest.mark.parametrize("stt_status", ["pending", "processing"])
async def test_overlap_follows_the_model_the_job_will_load(ctx: AppContext, pinned_by: str, stt_status: str) -> None:
    """STT と要約を重ねてよいかは、選定中のモデルではなく、ジョブが実際に読むモデルの目安で決める。再実行の sttModel と、前のモデルのままの会議は
    選定と違うモデルで走る。large-v3（3 GiB）と 8B 級（5 GiB）は 6 GiB に載らない。"""
    # Arrange: 選定は small（0.5 GiB）なので、選定だけを見れば重ねられる
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm = tiers.classify(ctx.hardware), "llama3.1:8b"
    ctx.models.stt = tiers.select_stt(ctx.models.tier, {"small"}, None, "small", "cuda")
    ctx.models.allow_concurrent_stt_and_llm = tiers.allow_concurrent_stt_and_llm(ctx.models.tier, ctx.hardware, ctx.models.stt, 5 * GIB, 1)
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


async def _budget(ctx: AppContext, llm_provider: FakeSummaryProvider, *, vram_gib: int, stt: str, llm: str, workers: int = 1) -> None:
    """vram_gib の CUDA で、stt（配置済み）と llm を選んだ状態にする。"""
    _install(ctx, stt, b"x")
    ctx.hardware = _cuda(vram_gib)
    ctx.settings = ctx.settings.with_overrides({"stt_model": stt, "llm_model": llm, "max_concurrent_stt": workers})
    llm_provider.models = ["llama3.2:3b", "llama3.1:8b", "llama2:13b"]
    ctx.models = select_models(ctx.settings, ctx.hardware, llm_provider.models, True)


async def _summarized_meeting(client: httpx.AsyncClient, runner: JobRunner) -> None:
    """要約まで終えた会議 m-1。"""
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()


async def _running_elsewhere(ctx: AppContext, job_type: str) -> None:
    """別の会議のジョブが、別のワーカーで実行中。"""
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m-other','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,lease_owner,lease_until,created_at,updated_at) "
                     "VALUES ('other','m-other',?,'processing','w-other',?,1,1)", (job_type, now_ms() + LEASE_MS))


async def test_summary_waits_when_the_llm_chosen_at_its_start_does_not_fit_beside_running_stt(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                             llm_provider: FakeSummaryProvider) -> None:
    """要約は始めるときに LLM を選び直す。lease のときより大きい LLM になり、実行中の STT と一緒に載らなければ、推論を始めずに待機へ戻す。"""
    # Arrange: 6 GiB。small（0.5 GiB）と 8B 級（5 GiB）は重ねられるが、13B 級（8 GiB）は載らない。STT は別の会議で実行中
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=6, stt="small", llm="llama3.1:8b")
    await _running_elsewhere(ctx, "transcribe_chunk")
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    llm_provider.requests.clear()
    ctx.settings = ctx.settings.with_overrides({"llm_model": "llama2:13b"})         # lease の判定は、まだ 8B 級で行う
    # Act
    assert await runner.run_once()
    # Assert: LLM を呼ばず、試行回数も使わない。会議は transcript を読める状態に戻る
    job = await _summary_job(ctx)
    assert llm_provider.requests == []
    assert (job.status, job.attempts) == ("pending", 0)
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "transcribed"
    # Assert: STT が走っている間は、取り直しを繰り返さない。終われば要約する
    assert await runner.run_once() is False
    async with ctx.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-other'")
    await runner.run_until_idle()
    assert (await client.get("/v1/meetings/m-1")).json()["latestSummaryVersion"] == 2


async def test_summary_releases_idle_stt_models_for_the_llm_chosen_at_its_start(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                llm_provider: FakeSummaryProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """選び直した LLM が待機中の STT のワーカーと一緒に載らなければ、モデルを手放してから推論を始める（lease のときの判定では手放していない）。"""
    # Arrange
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=6, stt="small", llm="llama3.1:8b")
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    ctx.settings = ctx.settings.with_overrides({"llm_model": "llama2:13b"})
    llm_provider.requests.clear()
    calls_at_release: list[int] = []
    monkeypatch.setattr(ctx.stt, "release_models", lambda: calls_at_release.append(len(llm_provider.requests)))
    # Act
    assert await runner.run_once()
    # Assert
    assert calls_at_release == [0]
    assert len(llm_provider.requests) == 1


async def test_summary_that_lost_its_job_while_choosing_the_llm_does_not_send_a_transcript(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                          llm_provider: FakeSummaryProvider,
                                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM の選び直しを待つ間に会議が削除され、同じ ID で作り直されても、前のジョブが新しい会議の transcript を LLM に送らない。"""
    # Arrange: 選び直しの間に、作り直した会議の transcript までできる
    await _summarized_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    llm_provider.requests.clear()
    real_list = llm_provider.list_models

    async def recreated_meanwhile() -> list[str] | None:
        monkeypatch.setattr(llm_provider, "list_models", real_list)
        assert (await delete_meeting(client, "m-1")).status_code == 204
        await create_meeting(client)
        await put_chunk(client, "m-1", 0, sine_pcm(1))
        await finalize(client, "m-1", mic=1)
        other = JobRunner(ctx, HANDLERS, 1)
        while (await client.get("/v1/meetings/m-1")).json()["transcriptVersion"] == 0:
            assert await other.run_once()
        return await real_list()
    monkeypatch.setattr(llm_provider, "list_models", recreated_meanwhile)
    ctx.models.allow_concurrent_stt_and_llm = True
    # Act
    assert await runner.run_once()
    # Assert
    assert llm_provider.requests == []
    assert ctx.llm_in_flight == []


@pytest.mark.parametrize("changed_by", ["settings", "models-screen"])
async def test_overlap_counts_the_llm_that_is_still_running(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, llm_provider: FakeSummaryProvider,
                                                            monkeypatch: pytest.MonkeyPatch, changed_by: str) -> None:
    """要約の推論中に LLM の指定を変えても、走っているのは前の LLM。重ねてよいかを変えた後の LLM だけで決めると、予算を超えて STT を始める。"""
    # Arrange: 12 GiB・large-v3（3 GiB）が 2 本。13B 級（8 GiB）は載らず、3B 級（2 GiB）なら載る
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=12, stt="large-v3", llm="llama2:13b", workers=2)
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    started, release = asyncio.Event(), asyncio.Event()
    real_generate = llm_provider.generate

    async def slow(req: LLMRequest) -> LLMResponse:
        started.set()
        await release.wait()
        return await real_generate(req)
    monkeypatch.setattr(llm_provider, "generate", slow)
    task = asyncio.create_task(runner.run_once())
    other = JobRunner(ctx, HANDLERS, 1)
    try:
        await asyncio.wait_for(started.wait(), 10)
        # Act
        if changed_by == "settings":
            assert (await client.put("/v1/settings", json={"llmModel": "llama3.2:3b"})).status_code == 200
        else:
            ctx.settings = ctx.settings.with_overrides({"llm_model": "llama3.2:3b"})
            assert (await client.get("/v1/models")).status_code == 200
        # Assert
        assert ctx.models.llm == "llama3.2:3b"
        assert ctx.models.allow_concurrent_stt_and_llm
        assert "transcribe_chunk" not in other.allowed_types()
    finally:
        release.set()
        await asyncio.wait_for(task, 10)
    assert "transcribe_chunk" in other.allowed_types()


async def test_stt_waits_when_the_model_chosen_at_its_start_does_not_fit_beside_a_running_summary(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                                  llm_provider: FakeSummaryProvider,
                                                                                                  stt_provider: FakeSTTProvider) -> None:
    """モデルが未配置のまま lease した STT は、始めるときにモデルを選ぶ。実行中の要約と一緒に載らなければ、推論を始めずに待機へ戻す。"""
    # Arrange: 6 GiB で 8B 級（5 GiB）の要約が実行中。STT のモデルは無く（目安 0）、始める直前に large-v3（3 GiB）が置かれる
    await _budget(ctx, llm_provider, vram_gib=6, stt="large-v3", llm="llama3.1:8b")
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "large-v3")
    model.rename(model.with_name("elsewhere"))
    refresh_stt(ctx)
    assert ctx.models.stt is None
    assert ctx.models.allow_concurrent_stt_and_llm
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once()                                    # vad
    await _running_elsewhere(ctx, "synthesize_minutes")
    model.with_name("elsewhere").rename(model)
    # Act
    assert await runner.run_once()
    # Assert: 要約が走っている間は取り直しを繰り返さない。終われば large-v3 で走る
    with ctx.db.read() as conn:
        [job] = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert stt_provider.calls == []
    assert (job.status, job.attempts) == ("pending", 0)
    assert await runner.run_once() is False
    async with ctx.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-other'")
    assert await runner.run_once()
    assert [c.model_name for c in stt_provider.calls] == ["large-v3"]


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


@pytest.mark.parametrize("returned_by", ["sweeper", "timeout", "user-retry"])
async def test_job_running_during_a_downgrade_uses_the_smaller_model_next_time(client: httpx.AsyncClient, ctx: AppContext,
                                                                               stt_provider: FakeSTTProvider, returned_by: str) -> None:
    """1 件目の OOM で会議のモデルを落としたとき実行中だったジョブも、次の実行は落とした後のモデルで走る。戻り方（lease 切れの回収・OOM 以外の失敗・
    回数切れの後の利用者の再試行）は問わない。前のモデルのままだと試行をもう 1 回失い、回数切れなら Chunk が failed になって merge を止める。"""
    # Arrange: 2 件目が small で実行中に、1 件目の OOM で会議を base に落とす
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    if returned_by == "sweeper":
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (j2.id,))
        assert await sweep_once(ctx.db, ctx.events) == 1
    elif returned_by == "timeout":
        await r2._on_failure(j2, JobTimeoutError("stt timeout"), 0)
    else:
        await r2._on_failure(j2, InvalidAudioError("unreadable"), 0)
        assert (await client.post(f"/v1/jobs/{j2.id}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = CASE id WHEN ? THEN 0 ELSE next_run_at END", (j2.id,))
    # Act
    assert await r2.run_once()
    # Assert: 使ったモデル・行の記録ともに base
    assert [c.model_name for c in stt_provider.calls] == ["base"]
    with ctx.db.read() as conn:
        done = repo.get_job(conn, j2.id)
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
    assert (done.status, done.model_name) == ("completed", "base")


async def test_leasing_does_not_move_a_job_to_a_larger_model(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    """会議のモデルの方が大きければ（落とした後ではない）、ジョブのモデルのまま走る。"""
    # Arrange: ジョブは small で作られ、会議のモデルは medium
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    assert await runner.run_once()                                    # vad → transcribe（small）
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="medium")
    # Act
    assert await runner.run_once()
    # Assert
    assert [c.model_name for c in stt_provider.calls] == ["small"]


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


@pytest.mark.parametrize("selected", ["medium", "tiny"])
async def test_downgrade_starts_from_the_model_that_ran_out_of_memory(client: httpx.AsyncClient, ctx: AppContext, selected: str) -> None:
    """会議のモデルが未記録なら、落とす前のモデルは OOM になったジョブが使ったモデル。今の設定で選んだモデルで決めると、ジョブを作った後に設定を
    変えた会議で落とす段を誤る（大きいモデルに変えていれば 1 段も落とさず、同じモデルで OOM を繰り返す）。"""
    # Arrange: small で走っている間に、利用者が設定のモデルを変えた
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    ctx.models.installed_stt = {"medium", "small", "base", "tiny"}
    ctx.models.stt = tiers.stt_candidate(ctx.models.tier, selected, None)
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert: small の 1 段下
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert (repo.get_job(conn, j1.id).status, repo.get_job(conn, j1.id).model_name) == ("retrying", "base")


async def test_downgrade_does_not_move_waiting_jobs_to_a_larger_model(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """落とした後のモデルより小さいモデルで待っているジョブ（設定を変えた後に作ったもの）は、そのままのモデルで走らせる。"""
    # Arrange: 2 件目は tiny で待っている
    r1, _, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'pending', model_name = 'tiny', lease_owner = NULL, lease_until = NULL WHERE id = ?", (j2.id,))
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base" and repo.get_job(conn, j2.id).model_name == "tiny"


async def _on_last_attempt(ctx: AppContext, job: Job) -> Job:
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (job.id,))
        last = repo.get_job(conn, job.id)
    assert last is not None
    return last


@pytest.mark.parametrize("ended_by", ["oom", "timeout", "lease-expired"])
async def test_last_attempt_still_tries_the_smaller_model_a_peer_selected(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider,
                                                                          monkeypatch: pytest.MonkeyPatch, ended_by: str) -> None:
    """最後の試行の間に、並行したジョブの OOM で会議のモデルが落とされていれば、回数切れでも落とした後のモデルで続ける。failed にすると、
    会議が選んだモデルを一度も試さないまま、その Chunk が merge を止める。"""
    # Arrange: 2 件目は small の最後の試行。その間に 1 件目の OOM で会議を base に落とす
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    j2 = await _on_last_attempt(ctx, j2)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    published: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    if ended_by == "lease-expired":
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (j2.id,))
        assert await sweep_once(ctx.db, ctx.events) == 1
    else:
        await r2._on_failure(j2, OOMError("out of memory") if ended_by == "oom" else JobTimeoutError("stt timeout"), 0)
    # Assert: 待機に戻り、Chunk は failed にならない。戻した行を流す
    with ctx.db.read() as conn:
        waiting = repo.get_job(conn, j2.id)
        assert (waiting.status, waiting.model_name, waiting.lease_owner) == ("retrying", "base", None)
        assert repo.get_chunk(conn, j2.chunk_id).stt_status != "failed"
    assert [(e["job"]["id"], e["job"]["status"], e["job"]["model_name"]) for e in published if e["type"] == "job"] == [(j2.id, "retrying", "base")]
    # Act / Assert: 次の実行は base で、会議は最後まで進む。試行回数（fencing token）は戻さない
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await r2.run_until_idle()
    assert {c.model_name for c in stt_provider.calls} == {"base"}
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).attempts == j2.attempts + 1
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_manual_job_timing_out_on_its_last_attempt_tries_the_smaller_model(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """手動 STT のジョブは行に model_name が無い。推論が時間切れになったときも、使ったモデルを失敗に付けて、小さいモデルがあるかを決められるようにする。"""
    # Arrange: 最後の試行（small）の間に、会議のモデルが base に落とされる
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    await runner.run_until_idle()
    job_id = (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).json()["jobId"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE id = ?", (job_id,))

    async def timed_out(req: STTRequest, timeout_s: float) -> STTResult:
        assert req.model_name == "small"
        async with ctx.db.write() as conn:
            repo.update_meeting(conn, "m-1", stt_model_used="base")
        raise asyncio.TimeoutError
    monkeypatch.setattr(ctx.stt, "transcribe", timed_out)
    # Act
    assert await runner.run_once()
    # Assert
    with ctx.db.read() as conn:
        job = repo.get_job(conn, job_id)
    assert (job.status, job.error_class, job.model_name) == ("retrying", "TIMEOUT", "base")


async def _manual_job(client: httpx.AsyncClient, ctx: AppContext, max_attempts: int) -> str:
    """無音とみなされた 1 Chunk の会議の、手動 STT のジョブ（行に model_name が無く、会議のモデルも未記録）。"""
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    await JobRunner(ctx, HANDLERS).run_until_idle()
    job_id = (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).json()["jobId"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = ? WHERE id = ?", (max_attempts, job_id))
        assert repo.get_job(conn, job_id).model_name is None and repo.get_meeting(conn, "m-1").stt_model_used is None
    return str(job_id)


async def _lose_worker(ctx: AppContext, handlers: dict) -> None:  # type: ignore[type-arg]
    """ワーカーごと落ちた試行を作る。取り消しは Runner も記録しない（行は processing のまま残る）ので、落ちたときと同じく lease 切れで回収する。"""
    with pytest.raises(asyncio.CancelledError):
        await JobRunner(ctx, handlers).run_once()
    async with ctx.db.write() as conn:
        assert conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE status = 'processing'").rowcount == 1


async def _lose_worker_during_inference(ctx: AppContext) -> list[str]:
    """推論の途中で落ちた試行を作る。戻り値は使っていたモデル。"""
    used: list[str] = []

    async def lost(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        raise asyncio.CancelledError
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ctx.stt, "transcribe", lost)
        await _lose_worker(ctx, HANDLERS)
    return used


async def test_manual_job_lost_with_its_worker_tries_the_smaller_model(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    """手動 STT の最後の試行がワーカーごと落ちたときも、その間に会議のモデルが落とされていれば、落とした後のモデルで続ける。失敗は報告されないので、
    使ったモデルを試行が控えておかないと、Sweeper は小さいモデルがあるかを決められず、Chunk を failed にして transcript の更新を止める。"""
    # Arrange: small の最後の試行の間に、並行したジョブの OOM で会議のモデルが base に落とされ、ワーカーが落ちる
    job_id = await _manual_job(client, ctx, max_attempts=1)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="base")
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        waiting = repo.get_job(conn, job_id)
        assert (waiting.status, waiting.model_name) == ("retrying", "base")
        assert repo.get_chunk(conn, waiting.chunk_id).stt_status != "failed"
    # Act / Assert: base で終わり、transcript の版が上がる
    await JobRunner(ctx, HANDLERS).run_until_idle()
    assert [c.model_name for c in stt_provider.calls] == ["base"]
    with ctx.db.read() as conn:
        assert repo.get_job(conn, job_id).status == "completed" and repo.get_meeting(conn, "m-1").transcript_version == 2


async def test_manual_job_lost_before_choosing_a_model_is_not_judged_by_the_previous_attempt(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """控えたモデルは、その試行だけのもの。モデルを決める前に落ちた試行を前の試行のモデルで比べると、試していない段を試したことにする。"""
    # Arrange: 1 回目は small の推論中に落ちる。2 回目（最後）は lease した直後に落ちる
    job_id = await _manual_job(client, ctx, max_attempts=2)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="base")

    async def lost_at_once(_ctx: AppContext, _job: Job) -> str | None:
        raise asyncio.CancelledError
    await _lose_worker(ctx, {"transcribe_chunk": lost_at_once})
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, job_id).status == "failed"


async def test_manual_job_uses_the_newly_selected_model_after_its_worker_was_lost(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  stt_provider: FakeSTTProvider) -> None:
    """試行が控えたモデルは、次の試行の指定にはならない。落ちた後に利用者が設定のモデルを変えれば、手動 STT は変えた後のモデルで走る。"""
    # Arrange
    await _manual_job(client, ctx, max_attempts=5)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    assert await sweep_once(ctx.db, ctx.events) == 1
    ctx.models.stt = tiers.stt_candidate(ctx.models.tier, "tiny", None)
    # Act
    assert await JobRunner(ctx, HANDLERS).run_once()
    # Assert
    assert [c.model_name for c in stt_provider.calls] == ["tiny"]


async def test_exhausted_job_fails_once_there_is_no_smaller_model_left(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """回数切れの後に続けるのは、使ったモデルより小さいモデルがある間だけ。どのモデルでも OOM になるジョブを、いつまでも実行しない。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    assert await runner.run_once()                                    # vad → transcribe（small）
    used: list[str] = []

    async def out_of_memory(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        raise OOMError("out of memory")
    monkeypatch.setattr(ctx.stt, "transcribe", out_of_memory)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE job_type = 'transcribe_chunk'")
    # Act
    for _ in range(6):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0")
        await runner.run_until_idle()
    # Assert
    assert used == ["small", "base", "tiny"]
    with ctx.db.read() as conn:
        assert [j.status for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"] == ["failed"]
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "failed"


async def test_lease_expiry_on_the_smaller_model_fails_the_exhausted_job(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """落とした後のモデルでもワーカーごと落ちるジョブは、もう一度は戻さない。"""
    # Arrange: 会議は base に落ちていて、2 件目は base で最後の試行をしている
    r1, _, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await _on_last_attempt(ctx, j2)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET model_name = 'base', lease_until = 0 WHERE id = ?", (j2.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).status == "failed" and repo.get_chunk(conn, j2.chunk_id).stt_status == "failed"


async def test_unreadable_audio_is_not_retried_on_a_smaller_model(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """再試行しない失敗（音声が読めない）は、会議のモデルが落ちていても failed のまま。モデルを替えても直らない。"""
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    await r2._on_failure(j2, InvalidAudioError("unreadable"), 0)
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).status == "failed" and repo.get_chunk(conn, j2.chunk_id).stt_status == "failed"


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


async def test_summary_waiting_for_a_model_that_fits_says_so(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            llm_provider: FakeSummaryProvider) -> None:
    """配置済みのモデルがどれも予算を超えて待つときは、「モデルが無い」と区別できる理由を残す。利用者が設定で指定すれば、予算を問わずに要約する。"""
    # Arrange: 予算（物理メモリ 16 GiB の半分）を超えるモデルだけがある
    llm_provider.models = ["llama3.1:70b"]
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    # Act
    await runner.run_until_idle()
    # Assert
    job = await _summary_job(ctx)
    assert (job.status, job.error_class) == ("retrying", "MODEL_MISSING") and "memory budget" in job.last_error
    # Act / Assert: 利用者の指定
    assert (await client.put("/v1/settings", json={"llmModel": "llama3.1:70b"})).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    done = await _summary_job(ctx)
    assert (done.status, done.model_name) == ("completed", "llama3.1:70b")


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


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("already_installed", [False, True], ids=["first-download", "download-again"])
def test_download_whose_directory_sync_fails_is_not_shown_as_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                       already_installed: bool) -> None:
    """置き換えの後のディレクトリの同期に失敗したら、初めての取得では model.bin を残さない。残すと、失敗と知らせたモデルが配置済みに見える。
    取り直しでは消さない（配置済みだったモデルまで使えなくなる）。"""
    # Arrange
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    dest = models_dir.whisper_model_dir(tmp_path, "tiny") / "model.bin"
    if already_installed:
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b"previous")
    real_fsync = os.fsync

    def failing_for_directories(fd: int) -> None:
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(5, "Input/output error")
        real_fsync(fd)

    def download() -> Path:
        client = _mock_client({src: httpx.Response(200, content=b"weights")}, [])
        return models_dir.download_file(src, dest, client=client, root=tmp_path)
    # Act
    with monkeypatch.context() as m:
        m.setattr(os, "fsync", failing_for_directories)
        with pytest.raises(OSError):
            download()
    # Assert
    assert models_dir.installed_whisper_models(tmp_path) == ({"tiny"} if already_installed else set())
    assert not dest.with_suffix(".bin.part").exists()
    # Act / Assert: もう一度取得すれば配置できる
    assert download().read_bytes() == b"weights" and models_dir.installed_whisper_models(tmp_path) == {"tiny"}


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


async def test_download_finishes_even_if_the_reselection_fails(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                               caplog: pytest.LogCaptureFixture) -> None:
    """モデルを置いた後の選び直し（refresh_stt）が失敗しても、取得は終わったと記録し、置いたモデルを残す。記録しないと、画面はいつまでも取得中のまま。"""
    # Arrange
    ctx.models.stt, ctx.models.installed_stt = None, set()

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest

    def failing_refresh(_ctx: AppContext) -> None:
        raise PermissionError("models directory is not readable")
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    with monkeypatch.context() as m:
        m.setattr("minutes_local.api.routes_models.refresh_stt", failing_refresh)
        assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "base"})).status_code == 202
        await ctx.downloads.wait()
    # Assert: 失敗は隠さずログに残す
    assert ctx.downloads.view() == [{"name": "base", "status": "completed", "error": None}]
    assert set(_contents(models_dir.whisper_model_dir(ctx.settings.models_dir, "base")).values()) == {b"new"}
    assert "models directory is not readable" in caplog.text
    # Assert: 次に設定画面を開けば選ばれる
    body = (await client.get("/v1/models")).json()
    assert [m["name"] for m in body["stt"] if m["installed"] and m["selected"]] == ["base"]


async def test_download_failure_is_reported_not_lost(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(url: str, dest: Path, **_: object) -> Path:
        raise models_dir.DisallowedHostError("download host not allowed: evil.example")

    monkeypatch.setattr("minutes_local.api.routes_models.download_file", refused)
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "tiny"})).status_code == 202
    await ctx.downloads.wait()                                       # バックグラウンドのタスクの例外として消えない
    downloads = (await client.get("/v1/models")).json()["downloads"]
    assert downloads == [{"name": "tiny", "status": "failed", "error": "download host not allowed: evil.example"}]


def _install(ctx: AppContext, name: str, content: bytes) -> Path:
    """配置済みのモデルを作る（全ファイルが同じ内容）。"""
    directory = models_dir.whisper_model_dir(ctx.settings.models_dir, name)
    directory.mkdir(parents=True)
    for fname in models_dir.whisper_files(name):
        (directory / fname).write_bytes(content)
    return directory


def _contents(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in directory.iterdir()}


async def _download(client: httpx.AsyncClient, ctx: AppContext, name: str) -> dict[str, str | None]:
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": name})).status_code == 202
    await ctx.downloads.wait()
    return (await client.get("/v1/models")).json()["downloads"][0]


@pytest.mark.parametrize("failing_file", ["tokenizer.json", "model.bin"])
async def test_failed_download_keeps_the_installed_model_unchanged(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                   failing_file: str) -> None:
    """取り直しが途中で失敗したら、配置済みのモデルを元のまま残す。1 ファイルずつ置き換えると、新しい設定と古い重みが混ざったモデルが配置済みに見える。"""
    # Arrange
    installed = _install(ctx, "base", b"old")
    before = _contents(installed)

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        if url.endswith(failing_file):
            raise httpx.ConnectError("connection lost")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    result = await _download(client, ctx, "base")
    # Assert
    assert result["status"] == "failed"
    assert _contents(installed) == before and models_dir.installed_whisper_models(ctx.settings.models_dir) == {"base"}


async def test_completed_download_replaces_the_whole_model(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """全ファイルがそろってから、モデルのディレクトリごと置き換える。前のモデルだけにあったファイルも、取得の作業場所も残さない。"""
    # Arrange: 前のモデルには、いまの一覧に無いファイルもある
    installed = _install(ctx, "base", b"old")
    (installed / "vocabulary.json").write_bytes(b"old")
    seen: list[dict[str, bytes]] = []

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        seen.append(_contents(installed))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    result = await _download(client, ctx, "base")
    # Assert: 取得の間、配置済みのモデルは前のまま
    assert result["status"] == "completed"
    assert all(set(snapshot.values()) == {b"old"} for snapshot in seen)
    assert _contents(installed) == dict.fromkeys(models_dir.whisper_files("base"), b"new")
    assert [p.name for p in installed.parent.iterdir()] == ["base"]


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("already_installed", [False, True], ids=["first-download", "download-again"])
def test_model_whose_publication_cannot_be_synced_is_rolled_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, already_installed: bool) -> None:
    """置き換えた後の同期に失敗したら、置き換えを戻す。初めての取得なら配置済みにせず、取り直しなら前のモデルを残す。"""
    # Arrange: 取得を終えた作業場所
    final = models_dir.whisper_model_dir(tmp_path, "tiny")
    if already_installed:
        final.mkdir(parents=True)
        (final / "model.bin").write_bytes(b"old")
    staging = models_dir.prepare_whisper_download(tmp_path, "tiny")
    staging.mkdir(parents=True)
    (staging / "model.bin").write_bytes(b"new")

    def failing(*_args: object) -> None:
        raise OSError(5, "Input/output error")
    # Act
    with monkeypatch.context() as m:
        m.setattr(models_dir, "sync_directories", failing)
        with pytest.raises(OSError):
            models_dir.publish_whisper_model(tmp_path, "tiny", tmp_path)
    # Assert
    assert models_dir.installed_whisper_models(tmp_path) == ({"tiny"} if already_installed else set())
    if already_installed:
        assert (final / "model.bin").read_bytes() == b"old"


@pytest.mark.parametrize("published", [False, True], ids=["before-the-new-model", "after-the-new-model"])
def test_interrupted_publication_is_settled(tmp_path: Path, published: bool) -> None:
    """置き換えの途中（前のモデルを退けた後）で落ちても、前のモデルか新しいモデルのどちらか 1 つがそろって残る。"""
    # Arrange: 前のモデルは退けてある。新しいモデルは置いた後か、置く前
    final = models_dir.whisper_model_dir(tmp_path, "tiny")
    previous = final.with_name(".tiny.previous")
    previous.mkdir(parents=True)
    (previous / "model.bin").write_bytes(b"old")
    if published:
        final.mkdir()
        (final / "model.bin").write_bytes(b"new")
    # Act
    models_dir.settle_whisper_downloads(tmp_path)
    # Assert
    assert (final / "model.bin").read_bytes() == (b"new" if published else b"old")
    assert [p.name for p in final.parent.iterdir()] == ["tiny"]


def _staged_replacement(models: Path) -> None:
    """配置済みの tiny（全ファイルが old）と、取得を終えた新しい tiny（全ファイルが new）を作る。"""
    final = models_dir.whisper_model_dir(models, "tiny")
    final.mkdir(parents=True)
    staging = models_dir.prepare_whisper_download(models, "tiny")
    staging.mkdir()
    for fname in models_dir.whisper_files("tiny"):
        (final / fname).write_bytes(b"old")
        (staging / fname).write_bytes(b"new")


def _lock_attempt(monkeypatch: pytest.MonkeyPatch, module: str, name: str) -> threading.Event:
    """module がモデル name のファイルのロックを取りに行く直前に立つ Event。待たせたい相手がロックまで来たことを確かめてから、待っているかを見る
    （来ていないだけのスレッドを、待たされていると取り違えない）。"""
    reached = threading.Event()

    def announced(models: Path, requested: str, *, exclusive: bool) -> AbstractContextManager[None]:
        if requested == name:
            reached.set()
        return model_files_lock(models, requested, exclusive=exclusive)
    monkeypatch.setattr(f"{module}.model_files_lock", announced)
    return reached


def test_model_is_not_replaced_while_it_is_being_loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """読み込みの途中では置き換えない。置き換えると、設定は前のモデル・重みは新しいモデル（か、ファイルが無い）で読み込みが続く。"""
    # Arrange: 読み込みは、設定を読んだ後に置き換えが始まり、それから重みを読む
    _staged_replacement(tmp_path)
    publisher = threading.Thread(target=models_dir.publish_whisper_model, args=(tmp_path, "tiny", tmp_path), daemon=True)
    at_lock = _lock_attempt(monkeypatch, "minutes_local.storage.models_dir", "tiny")
    read: list[bytes] = []
    waiting: list[bool] = []

    def slow_model(path: str, **_: object) -> object:
        read.append((Path(path) / "config.json").read_bytes())
        publisher.start()
        assert at_lock.wait(5)
        publisher.join(timeout=0.5)      # 置き換えが読み込みを待たなければ、ここで終わる
        waiting.append(publisher.is_alive())
        read.append((Path(path) / "model.bin").read_bytes())
        return object()
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=slow_model))
    # Act
    FasterWhisperProvider()._load(_req(tmp_path, "tiny"))
    publisher.join(timeout=5)
    # Assert: 置き換えはロックで待ち、読み込みは前のモデルでそろう。置き換えはその後に終わる
    assert waiting == [True] and read == [b"old", b"old"]
    assert set(_contents(models_dir.whisper_model_dir(tmp_path, "tiny")).values()) == {b"new"}


def test_model_load_started_during_the_replacement_waits_for_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """置き換えの途中に始まった読み込みは、終わるまで待つ。待たないと、モデルが無い・取り消されうるモデルを読む。ほかのモデルは待たせない。"""
    # Arrange: 置き換えは、新しいモデルを置いた後の同期で止まっている
    _staged_replacement(tmp_path)
    other = models_dir.whisper_model_dir(tmp_path, "base")
    other.mkdir()
    (other / "model.bin").write_bytes(b"other")
    placed, resume = threading.Event(), threading.Event()

    def stalled_sync(*_args: object) -> None:
        placed.set()
        assert resume.wait(5)
    monkeypatch.setattr(models_dir, "sync_directories", stalled_sync)
    loaded: list[bytes] = []
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(
        WhisperModel=lambda path, **_: loaded.append((Path(path) / "model.bin").read_bytes())))
    publisher = threading.Thread(target=models_dir.publish_whisper_model, args=(tmp_path, "tiny", tmp_path), daemon=True)
    loader = threading.Thread(target=lambda: FasterWhisperProvider()._load(_req(tmp_path, "tiny")), daemon=True)
    at_lock = _lock_attempt(monkeypatch, "minutes_local.stt.faster_whisper_provider", "tiny")
    # Act
    publisher.start()
    assert placed.wait(5)
    loader.start()
    assert at_lock.wait(5)
    FasterWhisperProvider()._load(_req(tmp_path, "base"))
    loader.join(timeout=0.3)
    waiting, during = loader.is_alive(), list(loaded)
    resume.set()
    publisher.join(timeout=5)
    loader.join(timeout=5)
    # Assert
    assert waiting and during == [b"other"] and loaded == [b"other", b"new"]
