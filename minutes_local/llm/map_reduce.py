# minutes_local/llm/map_reduce.py
"""長い会議の分割（基本設計 §12.3）。窓が 1 つなら Reduce を省く。"""
from __future__ import annotations

import json
from dataclasses import dataclass

from ..jobs.retry import SchemaValidationError
from .prompts import map_prompt, reduce_prompt, system_prompt
from .provider import LLMRequest, SummaryProvider
from .schema import MeetingSummaryDraft, draft_json_schema
from .validate import parse_draft

CHARS_PER_TOKEN = 3          # 日本語混じりの保守的な換算
OUTPUT_RESERVE_TOKENS = 2048


@dataclass(frozen=True)
class SynthesisResult:
    draft: MeetingSummaryDraft
    raw: str
    map_windows: int
    schema_retries: int


def split_windows(lines: list[str], max_chars: int) -> list[list[str]]:
    """発話境界（行）で切る。1 行が max_chars を超えても分割しない。"""
    windows: list[list[str]] = []
    cur: list[str] = []
    size = 0
    for ln in lines:
        if cur and size + len(ln) + 1 > max_chars:
            windows.append(cur)
            cur, size = [], 0
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        windows.append(cur)
    return windows


async def _generate_with_retry(provider: SummaryProvider, model: str, system: str, user: str,
                               num_ctx: int) -> tuple[MeetingSummaryDraft, str, int]:
    retries = 0
    temperature = 0.2
    while True:
        resp = await provider.generate(LLMRequest(model, system, user, draft_json_schema(), temperature, num_ctx))
        try:
            return parse_draft(resp.content), resp.content, retries
        except SchemaValidationError:
            if retries >= 1:
                raise
            retries += 1
            temperature = 0.0


async def synthesize(provider: SummaryProvider, model: str, language: str, transcript_text: str,
                     model_ctx_tokens: int, fill_ratio: float) -> SynthesisResult:
    budget_chars = int((model_ctx_tokens - OUTPUT_RESERVE_TOKENS) * fill_ratio * CHARS_PER_TOKEN)
    lines = transcript_text.splitlines()
    windows = split_windows(lines, max(budget_chars, 200))
    sys_p = system_prompt(language)
    num_ctx = model_ctx_tokens
    retries = 0

    if len(windows) == 1:
        draft, raw, r = await _generate_with_retry(provider, model, sys_p, map_prompt("\n".join(windows[0]), 0, 1), num_ctx)
        return SynthesisResult(draft, raw, 1, r)

    partials: list[str] = []
    for i, w in enumerate(windows):
        draft, raw, r = await _generate_with_retry(provider, model, sys_p, map_prompt("\n".join(w), i, len(windows)), num_ctx)
        retries += r
        partials.append(json.dumps(draft.model_dump(), ensure_ascii=False))
    draft, raw, r = await _generate_with_retry(provider, model, sys_p, reduce_prompt(partials), num_ctx)
    return SynthesisResult(draft, raw, len(windows), retries + r)
