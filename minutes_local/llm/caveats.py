# minutes_local/llm/caveats.py
"""基本設計 §12.6。モデル名のパターンで引く静的テーブル。実測で更新する。"""
from __future__ import annotations

import re

STT_CAVEATS: list[tuple[str, str]] = [
    (r"^(tiny|base)$", "STT: 日本語の固有名詞・数字の誤認識が多いモデルです。専門用語は用語リストに登録してください。"),
    (r"^(small|medium)$", "STT: 話者交代の直後の単語を落とすことがあります。"),
]
# 大きさの表記は全体で比べる（「13b」の「3b」、「27b」の「7b」に当てない。境目は hw/tiers.py の _LLM_SIZE と同じ）
LLM_CAVEATS: list[tuple[str, str]] = [
    (r"(?<![a-z0-9.])(1\.5b|3b)(?![a-z0-9])", "LLM: 担当者・期限の抽出精度が低く、除外率が高くなります。決定事項は要約より信頼できます。"),
    (r"(?<![a-z0-9.])(7b|8b)(?![a-z0-9])", "LLM: 長い会議では区間をまたぐ話題の統合が弱いことがあります。"),
]
GENERAL = "各項目の根拠（sourceSegmentIds）を必ず確認してください。"


def caveats_for(stt_model: str | None, llm_model: str | None) -> list[str]:
    out: list[str] = []
    for pat, msg in STT_CAVEATS:
        if stt_model and re.search(pat, stt_model):
            out.append(msg)
    for pat, msg in LLM_CAVEATS:
        if llm_model and re.search(pat, llm_model.lower()):
            out.append(msg)
    out.append(GENERAL)
    return out
