# minutes_local/merge/normalize.py
"""基本設計 §11.2 の正規化。比較にのみ使い、表示は text を使う。"""
from __future__ import annotations

import re
import unicodedata

_PUNCT = re.compile(r"[。、，．,.!?！？「」()（）\[\]【】…・\s　]+")


def _hiragana_to_katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", text)       # 全角英数 → 半角、半角カナ → 全角カナ
    s = _PUNCT.sub("", s)
    s = s.lower()
    return s


def is_mostly_latin(s: str) -> bool:
    """英語判定（Levenshtein を単語単位で取るかの切り替え）。"""
    if not s:
        return False
    latin = sum(1 for c in s if c.isascii() and c.isalpha())
    return latin / len(s) > 0.6
