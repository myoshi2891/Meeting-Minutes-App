# minutes_local/merge/normalize.py
"""基本設計 §11.2 の正規化（比較にのみ使い、表示は text を使う）と、§11.5 の短縮 ID。"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable

_PUNCT = re.compile(r"[。、，．,.!?！？「」()（）\[\]【】…・\s　]+")


def _hiragana_to_katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", text)       # 全角英数 → 半角、半角カナ → 全角カナ
    s = _PUNCT.sub("", s)
    s = s.lower()
    return s


def normalize_words(text: str) -> tuple[str, ...]:
    """normalize と同じ変換で、落とす記号・空白の位置で区切った語の列（つなげると normalize(text) になる）。英語の類似度を単語単位で取るのに使う。"""
    return tuple(_PUNCT.sub(" ", unicodedata.normalize("NFKC", text)).lower().split())


SEGMENT_REF_LENGTHS = (8, 12)


def segment_refs(ids: Iterable[str]) -> dict[str, str]:
    """セグメントの完全 ID → LLM に見せる短縮 ID（基本設計 §11.5）。先頭 8 桁、他と衝突すれば 12 桁、それでも衝突すれば完全 ID のまま。

    transcript の行（merger.format_for_llm）と、LLM が返した ID の解決（llm/validate.py の SegmentIndex）の両方がこの対応を使う。
    別々に作ると、行に出した ID が解決できない・別の行に解決する。
    """
    unique = tuple(dict.fromkeys(ids))
    counts = {n: Counter(i[:n] for i in unique) for n in SEGMENT_REF_LENGTHS}
    return {i: next((i[:n] for n in SEGMENT_REF_LENGTHS if counts[n][i[:n]] == 1), i) for i in unique}


def is_mostly_latin(s: str) -> bool:
    """英語判定（Levenshtein を単語単位で取るかの切り替え）。"""
    if not s:
        return False
    latin = sum(1 for c in s if c.isascii() and c.isalpha())
    return latin / len(s) > 0.6
