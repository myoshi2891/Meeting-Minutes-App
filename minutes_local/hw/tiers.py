# minutes_local/hw/tiers.py
"""基本設計 §7.2 の区分表とモデル選定規則。数値は候補を絞る閾値であり精度の保証ではない。"""
from __future__ import annotations

import re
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
    size_b: float           # パラメータ数（10 億）。Ollama のモデル名の大きさの表記と比べる（llm_size_b）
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
    "gpu_large": (LlmCandidate(13, 8 * GIB), LlmCandidate(8, 5 * GIB)),
    "gpu_medium": (LlmCandidate(8, 5 * GIB), LlmCandidate(7, int(4.5 * GIB))),
    "gpu_small": (LlmCandidate(7, int(4.5 * GIB)), LlmCandidate(3, 2 * GIB)),
    "cpu_only": (LlmCandidate(3, 2 * GIB), LlmCandidate(1.5, int(1.2 * GIB))),
}
# モデル名の大きさの表記（「7b」「1.5b」）。前後に英数字や「.」が続けば別の表記の一部なので当てない
# （「13b」の「3b」、「3.8b」の「8b」、MoE の「8x7b」の「7b」・「30b-a3b」の「3b」）。桁数を限るのは、長い数字の列で照合の時間が延びないようにするため
_LLM_SIZE = re.compile(r"(?<![a-z0-9.])(\d{1,4}(?:\.\d{1,4})?)b(?![a-z0-9])")
# モデル名の量子化の表記：「q8_0」「iq4_xs」「int8」と、量子化していない「fp16」「bf16」「f32」。表の目安は q4 の値なので、ビット数に合わせて増やす
_LLM_QUANT = re.compile(r"(?<![a-z0-9])(?:(?:i?q|int)(\d)|(?:bf|fp|f)(16|32))(?![0-9])")
_TABLE_QUANT_BITS = 4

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


def _forced_stt_bytes(name: str) -> int:
    """区分の候補に無いモデルを指定したときの目安メモリ。どの区分のどの計算型の値かを問わず、表のそのモデルの最大（少なく見積もらない）。
    0 にすると、VRAM 予算の判定（allow_concurrent_stt_and_llm）が場所を取らないとみなし、大きい STT と LLM を重ねる。
    配置できるモデル（models_dir.WHISPER_MODELS）はすべて表にある。表に無い名前は、表全体の最大にする。"""
    table = [c for candidates in STT_CANDIDATES.values() for c in candidates]
    return max(c.estimated_memory_bytes for c in ([c for c in table if c.name == name] or table))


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
            return for_backend(SttCandidate(forced, candidates[-1].compute_type, _forced_stt_bytes(forced), candidates[-1].device), backend)
        return None
    for c in candidates:
        if c.name not in installed:
            continue
        if budget_bytes is not None and c.estimated_memory_bytes > budget_bytes:
            continue
        return for_backend(c, backend)
    return None


def stt_candidate(tier: Tier, name: str, backend: str | None) -> SttCandidate:
    """ジョブ・会議が指定した名前のモデルを、この区分で走らせるときの候補（目安メモリ）。設定で強制指定したとき（select_stt の forced）と同じ規則。"""
    chosen = select_stt(tier, {name}, None, name, backend)
    assert chosen is not None      # installed に name を渡しているので、必ず見つかる
    return chosen


def llm_size_b(name: str) -> float | None:
    """Ollama のモデル名から読んだ大きさ（10 億パラメータ）。表記が無ければ（「mistral:latest」）None。"""
    m = _LLM_SIZE.search(name.lower())
    return float(m.group(1)) if m is not None else None


def _llm_quant_factor(name: str) -> float:
    """q4 の目安に掛ける倍率。表記が無ければ 1（Ollama の既定のタグは q4）。q4 より小さい量子化でも減らさない（少なく見積もらない）。"""
    bits = [int(q or f) for q, f in _LLM_QUANT.findall(name.lower())]
    return max([1.0, *(b / _TABLE_QUANT_BITS for b in bits)])


def select_llm(tier: Tier, available: list[str], budget_bytes: int | None, forced: str | None) -> str | None:
    """区分の候補の順に、予算内で配置済みの最初のモデル。候補に無い大きさしか無ければ、予算内の先頭。予算内に無ければ None（select_stt と同じ）。
    forced は予算を無視して採用する。"""
    if forced is not None:
        return forced if forced in available else None
    fitting = [name for name in available if budget_bytes is None or not _llm_exceeds(name, budget_bytes)]
    for cand in LLM_CANDIDATES[tier]:
        for name in fitting:
            if llm_size_b(name) == cand.size_b:
                return name
    return fitting[0] if fitting else None


def _llm_exceeds(name: str, budget_bytes: int) -> bool:
    """目安メモリが予算を超えるか。大きさを読めない名前（「mistral:latest」）は、超えるとは言えないので False。
    表の最大より大きいモデル（70B など。estimate_llm_bytes は None）は、少なくとも表の最大の値より多く使うものとして比べる。"""
    if llm_size_b(name) is None:
        return False
    estimated = estimate_llm_bytes(name)
    if estimated is not None:
        return estimated > budget_bytes
    return max(c.estimated_memory_bytes for cands in LLM_CANDIDATES.values() for c in cands) * _llm_quant_factor(name) >= budget_bytes


def estimate_llm_bytes(name: str | None) -> int | None:
    """選んだ LLM の目安メモリ（基本設計 §7.2 の表。q4 の値に、名前の量子化の表記に合わせた倍率を掛ける）。見積もれなければ None。

    表に無い大きさは、それ以上で最小の表の値にする（9B は 13B 級の値）。表の最大を超えるもの・名前から大きさを読めないものは見積もらない。
    """
    size = llm_size_b(name) if name is not None else None
    if name is None or size is None:
        return None
    table = min((c.estimated_memory_bytes for cands in LLM_CANDIDATES.values() for c in cands if c.size_b >= size), default=None)
    return None if table is None else int(table * _llm_quant_factor(name))


def downgrade_stt(current: str) -> str | None:
    """1 段小さいモデル名。これ以上落とせなければ None。"""
    if current not in STT_DOWNGRADE_ORDER:
        return None
    i = STT_DOWNGRADE_ORDER.index(current)
    return STT_DOWNGRADE_ORDER[i + 1] if i + 1 < len(STT_DOWNGRADE_ORDER) else None


def is_smaller_stt(name: str, than: str) -> bool:
    """name が than より小さい（STT_DOWNGRADE_ORDER で後ろの）モデルか。表に無い名前は比べられないので False。"""
    if name not in STT_DOWNGRADE_ORDER or than not in STT_DOWNGRADE_ORDER:
        return False
    return STT_DOWNGRADE_ORDER.index(name) > STT_DOWNGRADE_ORDER.index(than)


def allow_concurrent_stt_and_llm(tier: Tier, hw: Hardware, stt: SttCandidate | None, llm_bytes: int | None, stt_workers: int) -> bool:
    """基本設計 §5.2 の VRAM 予算判定。llm_bytes は選んだ LLM の目安（estimate_llm_bytes）。目安なので、重ねても OOM しない保証ではない。
    stt_workers は STT のワーカーの本数。ワーカーは 1 本ずつモデルを抱え、ジョブが終わっても手放さないので、走っている数ではなく本数分を引く。"""
    if tier == "cpu_only":
        return True
    if tier == "gpu_small":
        return False
    if llm_bytes is None:
        return False            # 見積もれない（未選定・大きさ不明・表の最大超え）。小さいとみなさず、STT が終わってから要約する
    vram = hw.gpu.vram_bytes or 0
    used = stt.estimated_memory_bytes * stt_workers if stt is not None else 0
    return vram - used >= llm_bytes
