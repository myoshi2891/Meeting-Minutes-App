# minutes_local/llm/map_reduce.py
"""長い会議の分割（基本設計 §12.3）。窓が 1 つなら Reduce を省く。Reduce の入力が予算を超えるなら、段階を分けてまとめる。"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

from ..jobs.retry import SchemaValidationError
from .prompts import map_prompt, reduce_prompt, system_prompt
from .provider import LLMRequest, SummaryProvider
from .schema import MeetingSummaryDraft, draft_json_schema
from .validate import parse_draft

OUTPUT_RESERVE_TOKENS = 2048
LETTERS_PER_TOKEN = 3        # 英字と空白。英文の実測は 4〜5 文字で 1 トークン
_LETTERS = re.compile(r"[A-Za-z \t\n]")


def estimate_tokens(text: str) -> int:
    """text のトークン数の多めの見積もり。英字と空白は 3 文字で 1、ほか（日本語・数字・記号）は 1 文字で 1 と数える。

    モデルのトークナイザは Ollama の API から使えないので、文字の種類で見積もる。少なく見積もると num_ctx を超え、Ollama が入力を黙って切る。
    Qwen2.5・Qwen3・Llama 3.1・Gemma 2 のトークナイザで数えると、文字起こしの行（日本語）は 1 トークンあたり 1.4〜1.8 文字で、この見積もりは
    実測の 1.05〜1.4 倍になる（2026-12-28）。難しい漢字や絵文字ばかりの文は 1 文字で 2 トークンを超えるので、その分は fill_ratio の余裕で受ける
    """
    letters = len(_LETTERS.findall(text))
    return len(text) - letters + math.ceil(letters / LETTERS_PER_TOKEN)


@dataclass(frozen=True)
class SynthesisResult:
    draft: MeetingSummaryDraft
    raw: str
    map_windows: int
    schema_retries: int


def split_windows(lines: list[str], max_tokens: int) -> list[list[str]]:
    """発話境界（行）で切る。1 行が max_tokens（estimate_tokens）を超えても分割しない。"""
    windows: list[list[str]] = []
    cur: list[str] = []
    size = 0
    for ln in lines:
        tokens = estimate_tokens(ln + "\n")
        if cur and size + tokens > max_tokens:
            windows.append(cur)
            cur, size = [], 0
        cur.append(ln)
        size += tokens
    if cur:
        windows.append(cur)
    return windows


def group_partials(partials: list[str], system: str, max_tokens: int) -> list[list[str]]:
    """隣り合う区間の要約を、指示文（system と reduce_prompt）を含めて max_tokens に収まる組にまとめる。1 つで超えるものは単独の組にする。"""
    groups: list[list[str]] = []
    for p in partials:
        if groups and estimate_tokens(system + reduce_prompt([*groups[-1], p])) <= max_tokens:
            groups[-1].append(p)
        else:
            groups.append([p])
    return groups


def concatenate_partials(partials: list[str]) -> MeetingSummaryDraft:
    """区間の要約を LLM を通さずにつなぐ。項目と根拠は元のまま残り、同じ内容の項目は検証（validate の DUPLICATE）が落とす。"""
    drafts = [parse_draft(p) for p in partials]
    return MeetingSummaryDraft(
        summary="\n".join(d.summary for d in drafts), topics=[t for d in drafts for t in d.topics],
        decisions=[x for d in drafts for x in d.decisions], actionItems=[a for d in drafts for a in d.actionItems],
    )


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
    lines = transcript_text.splitlines()
    max_tokens = max(int((model_ctx_tokens - OUTPUT_RESERVE_TOKENS) * fill_ratio), 200)
    windows = split_windows(lines, max_tokens)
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
    # 全区間を 1 回でまとめると、長い会議では num_ctx を超え、Ollama が入力を黙って切る（切られた区間の決定事項が消える）。
    # 予算に収まる組ごとにまとめ、1 つの組に収まるまで繰り返す。2 つ以上の組は必ず 1 つに減るので、件数は段階ごとに減る
    while True:
        groups = group_partials(partials, sys_p, max_tokens) or [[]]     # 発言の無い会議（区間 0 件）も、空の入力で 1 回だけ生成する
        if len(groups) == len(partials):
            # どの隣り合う 2 つも 1 回に入らず、これ以上まとめられない。予算を超えて送らずにつなぐ
            draft = concatenate_partials(partials)
            return SynthesisResult(draft, draft.model_dump_json(), len(windows), retries)
        reduced: list[str] = []
        for g in groups:
            if len(g) == 1:
                reduced.append(g[0])       # 組めなかった区間は、作り直さずに次の段階へ渡す
                continue
            draft, raw, r = await _generate_with_retry(provider, model, sys_p, reduce_prompt(g), num_ctx)
            retries += r
            if len(groups) == 1:
                return SynthesisResult(draft, raw, len(windows), retries)
            reduced.append(json.dumps(draft.model_dump(), ensure_ascii=False))
        partials = reduced
