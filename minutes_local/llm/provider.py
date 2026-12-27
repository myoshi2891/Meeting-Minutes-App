# minutes_local/llm/provider.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    user: str
    json_schema: dict[str, Any]
    temperature: float
    num_ctx: int


@dataclass(frozen=True)
class LLMResponse:
    content: str          # JSON 文字列（検証前）
    model: str
    duration_ms: int


class SummaryProvider(Protocol):
    async def generate(self, req: LLMRequest) -> LLMResponse: ...

    async def list_models(self) -> list[str] | None:
        """使えるモデル名の一覧。Provider に届かなければ None、届くがモデルがなければ []（区別して表示・分類する）。"""
        ...
