# tests/test_sync_samples.py
from __future__ import annotations

import base64
import json

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.jobs.context import AppContext
from tests.conftest import create_meeting, put_chunk, sine_pcm


def _meta(seq: int, source: str, drift: float | None, **overrides: object) -> str:
    m: dict[str, object] = {
        "meetingId": "m-1", "source": source, "sequenceNo": seq, "sampleCount": 480000,
        "startOffsetMs": seq * 30000, "endOffsetMs": (seq + 1) * 30000, "durationMs": 30000,
        "wallClockStartEpochMs": 1_700_000_000_000 + seq * 30000, "vadScore": 0.5, "hasVoice": True,
    }
    if drift is not None:
        m["frameClockDriftMs"] = drift
    m.update(overrides)
    return base64.urlsafe_b64encode(json.dumps(m).encode()).decode().rstrip("=")


async def test_drift_samples_are_stored_and_aggregated(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(4):
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="mic", meta=_meta(seq, "mic", 0.0))
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="system", meta=_meta(seq, "system", -float(seq)))

    detail = (await client.get("/v1/meetings/m-1")).json()
    # mic と system の差の絶対値は 0・1・2・3。nearest-rank なので、4 件の p95・p99 はどちらも最大の値
    assert detail["syncDriftMs"] == {"p95": 3.0, "p99": 3.0}

    # サーバー再起動後も SQLite から同じ値が出る（メモリ上のキャッシュを持たない）
    with ctx.db.read() as conn:
        again = repo.sync_drift_percentiles(conn, "m-1")
    assert again == detail["syncDriftMs"]


async def test_drift_difference_beyond_float_does_not_break_the_meeting(client: httpx.AsyncClient) -> None:
    """どちらも有限の値でも、差は無限大になりうる。JSON にできず会議の詳細が 500 になるので、集計から除く。"""
    # Arrange: 0 番の組だけ、差が float の範囲を超える
    await create_meeting(client)
    for seq, mic, system in ((0, 1e308, -1e308), (1, 5.0, 3.0)):
        for source, drift in (("mic", mic), ("system", system)):
            assert (await put_chunk(client, "m-1", seq, sine_pcm(30), source=source, meta=_meta(seq, source, drift))).status_code == 201
    # Act
    detail = await client.get("/v1/meetings/m-1")
    # Assert
    assert detail.status_code == 200
    assert detail.json()["syncDriftMs"] == {"p95": 2.0, "p99": 2.0}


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


@pytest.mark.parametrize(("overrides", "samples"), [
    ({"wallClockStartEpochMs": 2**63}, 1),
    ({"wallClockStartEpochMs": 2**63 - 1}, 1),            # 値は収まるが、Chunk の長さを足すと超える
    ({"wallClockStartEpochMs": -(2**64)}, 1),
    ({"frameClockDriftMs": 10**400}, 0),                  # float にできない整数
])
async def test_out_of_range_telemetry_does_not_reject_the_audio(client: httpx.AsyncClient, ctx: AppContext,
                                                                overrides: dict[str, object], samples: int) -> None:
    """計測値が SQLite の INTEGER・float に収まらなくても、録音の保存は止めない（500 で巻き戻すと、同じ Chunk を送り直しても通らない）。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0, **overrides))
    # Assert: 時刻が使えなければ、時刻が無いときと同じく受け取った時刻で記録する
    assert r.status_code == 201
    with ctx.db.read() as conn:
        rows = conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples WHERE meeting_id = 'm-1'").fetchall()
    assert len(rows) == samples and all(abs(row["t"] - now_ms()) < 300_000 for row in rows)


@pytest.mark.parametrize("wall_start", [None, "later", True, 2**63], ids=["null", "text", "bool", "out-of-range"])
async def test_sample_without_a_usable_wall_clock_is_stored_at_the_receipt_time(client: httpx.AsyncClient, ctx: AppContext,
                                                                                wall_start: object) -> None:
    """録音の開始時刻が使えなければ、受け取った時刻をそのまま記録する。Chunk の長さを足すと、受け取った時より後（未来）の時刻になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0, wallClockStartEpochMs=wall_start))
    # Assert: Chunk の登録時刻と同じ値
    assert r.status_code == 201
    with ctx.db.read() as conn:
        sampled_at = conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples WHERE meeting_id = 'm-1'").fetchone()["t"]
        assert sampled_at == repo.get_chunk_by_key(conn, "m-1", "mic", 0).created_at


async def test_valid_wall_clock_is_stored_as_the_end_of_the_chunk(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0))
    with ctx.db.read() as conn:
        assert conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples").fetchone()["t"] == 1_700_000_030_000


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
