# minutes_local/hw/tiers.py
"""基本設計 §7.2 の区分表とモデル選定規則。数値は候補を絞る閾値であり精度の保証ではない。"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from .detect import Hardware

Tier = Literal["gpu_large", "gpu_medium", "gpu_small", "cpu_only"]
GIB = 1024 ** 3
CPU_COMPUTE_TYPE = "int8"


@dataclass(frozen=True)
class SttCandidate:
    name: str
    compute_type: str
    estimated_memory_bytes: int
    device: str = "cpu"     # "cuda" | "cpu"。compute_type からは推測しない（int8 は CUDA でも CPU でも動く）


@dataclass(frozen=True)
class LlmCandidate:
    pattern: str            # Ollama モデル名に含まれる文字列（"13b" / "8b" / "7b" / "3b"）
    estimated_memory_bytes: int


# 優先順。installed かつ予算内の最初のものを採用する。
STT_CANDIDATES: dict[Tier, tuple[SttCandidate, ...]] = {
    "gpu_large": (
        SttCandidate("large-v3", "float16", 3 * GIB, "cuda"),
        SttCandidate("medium", "float16", int(1.5 * GIB), "cuda"),
        SttCandidate("small", "float16", int(0.6 * GIB), "cuda"),
    ),
    "gpu_medium": (
        SttCandidate("medium", "int8_float16", 1 * GIB, "cuda"),
        SttCandidate("small", "int8_float16", int(0.5 * GIB), "cuda"),
        SttCandidate("base", "int8_float16", int(0.3 * GIB), "cuda"),
    ),
    "gpu_small": (
        SttCandidate("small", "int8", int(0.5 * GIB), "cuda"),
        SttCandidate("base", "int8", int(0.3 * GIB), "cuda"),
        SttCandidate("tiny", "int8", int(0.15 * GIB), "cuda"),
    ),
    "cpu_only": (
        SttCandidate("base", "int8", int(0.3 * GIB)),
        SttCandidate("tiny", "int8", int(0.15 * GIB)),
    ),
}

LLM_CANDIDATES: dict[Tier, tuple[LlmCandidate, ...]] = {
    "gpu_large": (LlmCandidate("13b", 8 * GIB), LlmCandidate("8b", 5 * GIB)),
    "gpu_medium": (LlmCandidate("8b", 5 * GIB), LlmCandidate("7b", int(4.5 * GIB))),
    "gpu_small": (LlmCandidate("7b", int(4.5 * GIB)), LlmCandidate("3b", 2 * GIB)),
    "cpu_only": (LlmCandidate("3b", 2 * GIB), LlmCandidate("1.5b", int(1.2 * GIB))),
}

# 同一区分内でのダウングレード順（§13）。
STT_DOWNGRADE_ORDER: tuple[str, ...] = ("large-v3", "medium", "small", "base", "tiny")


def classify(hw: Hardware) -> Tier:
    if not hw.gpu.available:
        return "cpu_only"
    if hw.gpu.backend == "apple":
        mem = hw.total_memory_bytes
        if mem >= 32 * GIB:
            return "gpu_large"
        if mem >= 16 * GIB:
            return "gpu_medium"
        return "gpu_small"
    vram = hw.gpu.vram_bytes or 0
    if vram >= 12 * GIB:
        return "gpu_large"
    if vram >= 6 * GIB:
        return "gpu_medium"
    return "gpu_small"


def max_concurrent_stt(tier: Tier, cpu_cores: int) -> int:
    if tier == "gpu_large":
        return 2
    if tier == "cpu_only" and cpu_cores >= 8:
        return 2
    return 1


def for_backend(c: SttCandidate, backend: str | None) -> SttCandidate:
    """候補を実行デバイスに合わせる。CUDA 以外（Apple Silicon・GPU なし）は CPU の int8（基本設計 §7.2）。

    faster-whisper（CTranslate2）は Metal を使わない。区分表の device="cuda" と float16 / int8_float16 を
    そのまま渡すと、Apple Silicon ではモデルのロードが必ず失敗する（区分は物理メモリで gpu_* になる）。
    """
    if backend == "cuda":
        return c
    return replace(c, device="cpu", compute_type=CPU_COMPUTE_TYPE)


def select_stt(tier: Tier, installed: set[str], budget_bytes: int | None, forced: str | None,
               backend: str | None) -> SttCandidate | None:
    """installed かつ予算内の最初の候補。forced は予算を無視して採用（警告は呼び出し側）。backend は Hardware.gpu.backend。"""
    candidates = STT_CANDIDATES[tier]
    if forced is not None:
        for c in candidates:
            if c.name == forced and forced in installed:
                return for_backend(c, backend)
        # 区分外のモデルが強制指定された場合も候補として返す
        if forced in installed:
            return for_backend(SttCandidate(forced, candidates[-1].compute_type, 0, candidates[-1].device), backend)
        return None
    for c in candidates:
        if c.name not in installed:
            continue
        if budget_bytes is not None and c.estimated_memory_bytes > budget_bytes:
            continue
        return for_backend(c, backend)
    return None


def select_llm(tier: Tier, available: list[str], forced: str | None) -> str | None:
    if forced is not None:
        return forced if forced in available else None
    for cand in LLM_CANDIDATES[tier]:
        for name in available:
            if cand.pattern in name.lower():
                return name
    return available[0] if available else None


def downgrade_stt(current: str) -> str | None:
    """1 段小さいモデル名。これ以上落とせなければ None。"""
    if current not in STT_DOWNGRADE_ORDER:
        return None
    i = STT_DOWNGRADE_ORDER.index(current)
    return STT_DOWNGRADE_ORDER[i + 1] if i + 1 < len(STT_DOWNGRADE_ORDER) else None


def allow_concurrent_stt_and_llm(tier: Tier, hw: Hardware, stt: SttCandidate | None, llm_bytes: int | None) -> bool:
    """基本設計 §5.2 の VRAM 予算判定。"""
    if tier == "cpu_only":
        return True
    if tier == "gpu_small":
        return False
    vram = hw.gpu.vram_bytes or 0
    used = stt.estimated_memory_bytes if stt is not None else 0
    need = llm_bytes if llm_bytes is not None else 5 * GIB
    return vram - used >= need
