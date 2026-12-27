# minutes_local/merge/dedupe.py
"""基本設計 §11.3 の判定。純関数。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .normalize import is_mostly_latin

Decision = Literal["keep_both", "keep_a", "keep_b"]


@dataclass(frozen=True)
class Candidate:
    id: str
    chunk_id: str
    start_ms: int
    end_ms: int
    norm: str                   # normalize の結果（空白なし）。包含の判定と日本語の類似度に使う
    words: tuple[str, ...]      # normalize_words の結果。英語の類似度に使う（norm には語の境目が残っていない）
    confidence: float
    sequence_no: int = 0        # Chunk の連番。確信度が同点のとき、先行 Chunk を残すのに使う


def levenshtein(a: list[str] | str, b: list[str] | str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similarity(a: Candidate, b: Candidate) -> float:
    """基本設計 §11.3。日本語は文字単位、英語は単語単位。正規化後が空なら 0.0（＝別発話扱い）を返す。

    空同士を 1.0（完全一致）にすると、記号やフィラーだけの発話が必ず重複判定され、
    片方が削除される。取りこぼしより二重残しを選ぶ方針（§11.3）にも反する。
    ここで 0.0 を返すことで max(len_a, len_b) == 0 での除算も起きない。
    """
    if not a.norm or not b.norm:
        return 0.0
    if is_mostly_latin(a.norm) and is_mostly_latin(b.norm):
        ua, ub = list(a.words), list(b.words)
    else:
        ua, ub = list(a.norm), list(b.norm)
    denom = max(len(ua), len(ub))
    if denom == 0:
        return 0.0
    return 1.0 - levenshtein(ua, ub) / denom


def time_overlap_ratio(a: Candidate, b: Candidate) -> float:
    overlap = min(a.end_ms, b.end_ms) - max(a.start_ms, b.start_ms)
    shortest = min(a.end_ms - a.start_ms, b.end_ms - b.start_ms)
    if shortest <= 0:
        return 0.0
    return max(0.0, overlap / shortest)


def containment(norm_a: str, norm_b: str, min_ratio: float, max_ratio: float) -> Literal["a_in_b", "b_in_a", None]:
    if not norm_a or not norm_b:
        return None
    if norm_a in norm_b and min_ratio <= len(norm_a) / len(norm_b) <= max_ratio:
        return "a_in_b"
    if norm_b in norm_a and min_ratio <= len(norm_b) / len(norm_a) <= max_ratio:
        return "b_in_a"
    return None


def decide_pair(a: Candidate, b: Candidate, *, overlap_ratio: float, text_similarity: float,
                containment_min: float, containment_max: float) -> Decision:
    """a は先に始まる側。先行 Chunk とは限らない（境界の時刻は揺れ、後の Chunk の行が先に始まることがある）ので、同点は連番で決める。"""
    if a.chunk_id == b.chunk_id:
        return "keep_both"
    if time_overlap_ratio(a, b) < overlap_ratio:
        return "keep_both"
    c = containment(a.norm, b.norm, containment_min, containment_max)
    if c == "a_in_b":
        return "keep_b"   # 部分重複：長い方を残す
    if c == "b_in_a":
        return "keep_a"
    if similarity(a, b) < text_similarity:
        return "keep_both"  # 別発話とみなす（取りこぼしより二重残しを選ぶ）
    if b.confidence != a.confidence:
        return "keep_b" if b.confidence > a.confidence else "keep_a"
    return "keep_b" if b.sequence_no < a.sequence_no else "keep_a"          # 同点は先行 Chunk 側
