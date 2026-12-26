# minutes_local/api/sse.py
"""GET /v1/meetings/{id}/events。event: に type、data: に JSON。"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .common import get_ctx

router = APIRouter(prefix="/v1")
KEEPALIVE_S = 15.0


def format_event(event: dict[str, object]) -> str:
    return f"event: {event.get('type', 'message')}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.get("/meetings/{meeting_id}/events")
async def events(meeting_id: str, request: Request) -> StreamingResponse:
    ctx = get_ctx(request)

    async def stream() -> AsyncIterator[bytes]:
        # キューを直接待つ。subscribe()（非同期ジェネレータ）の __anext__() を wait_for で包むと、
        # タイムアウトのキャンセルでジェネレータが終わり、最初の keepalive の次の周回で接続が落ちる
        q = ctx.events.attach(meeting_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=KEEPALIVE_S)
                except asyncio.TimeoutError:
                    yield b": keepalive\n\n"
                    continue
                if ev is None:
                    break       # 購読があふれた。接続を閉じ、画面につなぎ直させて補完させる（EventBroker._end）
                yield format_event(ev).encode("utf-8")
        finally:
            ctx.events.detach(meeting_id, q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
