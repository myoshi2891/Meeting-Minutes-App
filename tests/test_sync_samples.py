# tests/test_sync_samples.py
from __future__ import annotations

import base64
import json

import httpx

from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from tests.conftest import create_meeting, put_chunk, sine_pcm


def _meta(seq: int, source: str, drift: float | None) -> str:
    m: dict[str, object] = {
        "meetingId": "m-1", "source": source, "sequenceNo": seq, "sampleCount": 480000,
        "startOffsetMs": seq * 30000, "endOffsetMs": (seq + 1) * 30000, "durationMs": 30000,
        "wallClockStartEpochMs": 1_700_000_000_000 + seq * 30000, "vadScore": 0.5, "hasVoice": True,
    }
    if drift is not None:
        m["frameClockDriftMs"] = drift
    return base64.urlsafe_b64encode(json.dumps(m).encode()).decode().rstrip("=")


async def test_drift_samples_are_stored_and_aggregated(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(4):
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="mic", meta=_meta(seq, "mic", 0.0))
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="system", meta=_meta(seq, "system", -float(seq)))

    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["syncDriftMs"] is not None
    assert detail["syncDriftMs"]["p99"] >= detail["syncDriftMs"]["p95"] >= 0

    # サーバー再起動後も SQLite から同じ値が出る（メモリ上のキャッシュを持たない）
    with ctx.db.read() as conn:
        again = repo.sync_drift_percentiles(conn, "m-1")
    assert again == detail["syncDriftMs"]


async def test_missing_drift_field_is_ignored_not_rejected(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """Phase 1 クライアントは frameClockDriftMs を送らない。422 にせず行も作らない（§2 の後方互換）。"""
    await create_meeting(client)
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", None))
    assert r.status_code == 201
    r = await put_chunk(client, "m-1", 1, sine_pcm(30), source="mic", meta=_meta(1, "mic", float("nan")))
    assert r.status_code == 201
    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sync_samples WHERE meeting_id='m-1'").fetchone()["n"] == 0
        assert repo.sync_drift_percentiles(conn, "m-1") is None


async def test_mic_only_meeting_has_no_drift(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.5))
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["syncDriftMs"] is None      # system のサンプルがなければ組を作れない


async def test_resend_does_not_duplicate_samples(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for _ in range(2):        # 冪等再送
        await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0))
    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sync_samples WHERE meeting_id='m-1'").fetchone()["n"] == 1
