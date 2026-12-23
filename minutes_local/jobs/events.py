# minutes_local/jobs/events.py
"""SSE 用のプロセス内イベント配信。購読者ごとに asyncio.Queue を持つ。"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any


class EventBroker:
    def __init__(self, max_queue: int = 256) -> None:
        self._subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._max_queue = max_queue

    def publish(self, meeting_id: str, event: dict[str, Any]) -> None:
        for q in list(self._subs.get(meeting_id, ())):
            if q.full():
                # 遅い購読者は古いイベントを落とす。再接続時に GET /jobs で補完する（基本設計 §14）。
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(event)

    def attach(self, meeting_id: str) -> asyncio.Queue[dict[str, Any]]:
        """購読を始め、イベントが届くキューを返す。使い終わったら必ず detach() する。

        タイムアウト付きで待つ側（SSE の keepalive）はこちらを使う。`wait_for(q.get())` はキャンセルしても
        キューが残るが、subscribe() の `__anext__()` をキャンセルするとジェネレータごと終わる。
        """
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(self._max_queue)
        self._subs.setdefault(meeting_id, set()).add(q)
        return q

    def detach(self, meeting_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        subs = self._subs.get(meeting_id)
        if subs is None:
            return
        subs.discard(q)
        if not subs:
            del self._subs[meeting_id]   # 開いた会議の数だけ空の集合が残らないようにする

    async def subscribe(self, meeting_id: str) -> AsyncIterator[dict[str, Any]]:
        """タイムアウトなしで順に受け取る用（テスト・内部利用）。`__anext__()` を wait_for で包まないこと。"""
        q = self.attach(meeting_id)
        try:
            while True:
                yield await q.get()
        finally:
            self.detach(meeting_id, q)

    def subscriber_count(self, meeting_id: str) -> int:
        return len(self._subs.get(meeting_id, ()))
