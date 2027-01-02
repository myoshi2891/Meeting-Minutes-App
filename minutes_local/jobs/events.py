# minutes_local/jobs/events.py
"""SSE 用のプロセス内イベント配信。購読者ごとに asyncio.Queue を持つ。"""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator
from typing import Any

from ..db import repo

EventQueue = asyncio.Queue[dict[str, Any] | None]
"""購読のキュー。None は購読の終わり（あふれたので外した）の印で、以後は何も届かない。受け取ったら読むのをやめる。"""


def jobs_event(conn: sqlite3.Connection, meeting_id: str) -> dict[str, Any]:
    """会議の今のジョブの全件。受け取った画面は、手元のジョブをこの一覧で置き換える（一覧に無い id は消えた）。

    ジョブの行を消し、同じ種別の行を作り直さなかったときに流す。1 件ずつの job では消えた id を伝えられない。
    1 つのイベントにまとめる。「消した」と 1 件ずつの job に分けると、長い会議では件数が購読のキューの上限（EventBroker）を超え、
    接続を閉じてつなぎ直すことになる
    """
    return {"type": "jobs", "jobs": [j.model_dump() for j in repo.list_jobs(conn, meeting_id)]}


class EventBroker:
    def __init__(self, max_queue: int = 256) -> None:
        self._subs: dict[str, set[EventQueue]] = {}
        self._max_queue = max_queue

    def publish(self, meeting_id: str, event: dict[str, Any]) -> None:
        for q in list(self._subs.get(meeting_id, ())):
            if q.full():
                self._end(meeting_id, q)
            else:
                q.put_nowait(event)

    def _end(self, meeting_id: str, q: EventQueue) -> None:
        """読み取りの遅い購読を終わらせる。SSE は接続を閉じ、画面はつなぎ直して GET /jobs などで補完する（基本設計 §14）。

        古いイベントだけを落として続けると、接続は開いたままなので補完が走らず、画面は欠けたことに気づかないまま古い状態を出し続ける。
        印は 1 件落とした場所に入れる（キューの上限は超えない。落とした分も補完で戻る）
        """
        self.detach(meeting_id, q)
        q.get_nowait()
        q.put_nowait(None)

    def attach(self, meeting_id: str) -> EventQueue:
        """購読を始め、イベントが届くキューを返す。None が届いたら終わり（EventQueue）。使い終わったら必ず detach() する。

        タイムアウト付きで待つ側（SSE の keepalive）はこちらを使う。`wait_for(q.get())` はキャンセルしても
        キューが残るが、subscribe() の `__anext__()` をキャンセルするとジェネレータごと終わる。
        """
        q: EventQueue = asyncio.Queue(self._max_queue)
        self._subs.setdefault(meeting_id, set()).add(q)
        return q

    def detach(self, meeting_id: str, q: EventQueue) -> None:
        subs = self._subs.get(meeting_id)
        if subs is None:
            return
        subs.discard(q)
        if not subs:
            del self._subs[meeting_id]   # 開いた会議の数だけ空の集合が残らないようにする

    async def subscribe(self, meeting_id: str) -> AsyncIterator[dict[str, Any]]:
        """タイムアウトなしで順に受け取る用（テスト・内部利用）。あふれたら終わる。`__anext__()` を wait_for で包まないこと。"""
        q = self.attach(meeting_id)
        try:
            while (event := await q.get()) is not None:
                yield event
        finally:
            self.detach(meeting_id, q)

    def subscriber_count(self, meeting_id: str) -> int:
        return len(self._subs.get(meeting_id, ()))
