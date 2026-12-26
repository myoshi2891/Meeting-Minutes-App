# minutes_local/llm/fake_provider.py
"""テスト用 LLM。応答を順に返す。文字列または呼び出し可能で指定する。"""
from __future__ import annotations

from collections.abc import Callable

from .provider import LLMRequest, LLMResponse, SummaryProvider

Responder = str | Callable[[LLMRequest], str] | BaseException


class FakeSummaryProvider(SummaryProvider):
    def __init__(self, responses: list[Responder]) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []
        self.models: list[str] | None = ["fake-llm"]   # None = 届かない（Ollama 未起動）、[] = モデルなし

    async def list_models(self) -> list[str] | None:
        return None if self.models is None else list(self.models)

    async def generate(self, req: LLMRequest) -> LLMResponse:
        self.requests.append(req)
        if not self._responses:
            raise AssertionError("FakeSummaryProvider: no more responses")
        r = self._responses.pop(0)
        if isinstance(r, BaseException):
            raise r
        content = r(req) if callable(r) else r
        return LLMResponse(content=content, model=req.model, duration_ms=1)
