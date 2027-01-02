# minutes_local/llm/ollama_provider.py
"""Ollama /api/chat。httpx を使う 2 モジュールのうちの 1 つ。接続先は allowlist で 127.0.0.1 に限定。基本設計 §12.2。"""
from __future__ import annotations

import asyncio
import json
import time
from urllib.parse import urlparse

import httpx

from ..jobs.retry import JobTimeoutError, ModelMissingError, OOMError, ProviderUnreachableError
from .provider import LLMRequest, LLMResponse, SummaryProvider

ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# モデルの一覧（/api/tags）の期限。接続から応答の全体まで（要約の開始と設定画面が待つ）
INVENTORY_TIMEOUT_S = 2.0


def assert_local(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in ALLOWED_HOSTS:
        raise ProviderUnreachableError(f"ollama host not allowed: {host}")


class OllamaProvider(SummaryProvider):
    """接続先は 127.0.0.1 だけ（assert_local）。要求には transcript が載るので、環境変数・OS のプロキシも使わない（trust_env=False）。
    httpx の既定（trust_env=True）では、ループバックを除外していないプロキシの設定があると、URL が 127.0.0.1 でもプロキシへ送る。"""

    def __init__(self, base_url: str, connect_timeout_s: float, read_timeout_s: float,
                 keep_alive: str = "5m", supports_schema_format: bool = True) -> None:
        assert_local(base_url)
        self.base_url = base_url.rstrip("/")
        self.keep_alive = keep_alive
        self.supports_schema_format = supports_schema_format
        self._timeout = httpx.Timeout(connect=connect_timeout_s, read=read_timeout_s, write=30.0, pool=10.0)

    async def list_models(self) -> list[str] | None:
        """/api/tags のモデル名。届かない・期限内に終わらない・応答が壊れていれば None（[] は「届くがモデルがない」）。"""
        try:
            # httpx の期限は 1 回の読み取りごとなので、少しずつ届く応答は切れない。全体は asyncio.timeout で切る
            async with asyncio.timeout(INVENTORY_TIMEOUT_S), httpx.AsyncClient(timeout=httpx.Timeout(INVENTORY_TIMEOUT_S), trust_env=False) as c:
                r = await c.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                models = r.json().get("models")
                if not isinstance(models, list):
                    return None     # 一覧の形でない。空の一覧にすると「届くがモデルがない」になり、待たずに MODEL_MISSING と案内する
                return [m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)]
        except (httpx.HTTPError, TimeoutError, ValueError, AttributeError, TypeError, RecursionError):   # RecursionError は深すぎる入れ子の JSON
            return None

    async def generate(self, req: LLMRequest) -> LLMResponse:
        body = {
            "model": req.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
            "format": req.json_schema if self.supports_schema_format else "json",
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": req.temperature, "num_ctx": req.num_ctx},
        }
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as c:
                r = await c.post(f"{self.base_url}/api/chat", json=body)
        except httpx.TimeoutException as e:
            raise JobTimeoutError(f"ollama timeout: {e}") from e
        except httpx.HTTPError as e:
            raise ProviderUnreachableError(f"ollama unreachable: {e}") from e
        if r.status_code >= 500:
            text = r.text.lower()
            if "memory" in text or "oom" in text:
                raise OOMError(f"ollama {r.status_code}: {r.text[:200]}")
            raise ProviderUnreachableError(f"ollama {r.status_code}: {r.text[:200]}")
        if r.status_code == 404:
            # モデルが消された・名前が変わった。届いてはいるので「未到達」にしない（次の実行で選び直す）
            raise ModelMissingError(f"ollama model not found: {req.model}")
        if r.status_code >= 400:
            raise ProviderUnreachableError(f"ollama {r.status_code}: {r.text[:200]}")
        try:
            content = r.json()["message"]["content"]
        except (ValueError, KeyError, TypeError, RecursionError) as e:      # TypeError は形の違う JSON（"message" が null・本文が配列など）、RecursionError は深すぎる入れ子
            raise ProviderUnreachableError(f"ollama malformed response: {e}") from e
        return LLMResponse(content=content if isinstance(content, str) else json.dumps(content),
                           model=req.model, duration_ms=int((time.monotonic() - started) * 1000))
