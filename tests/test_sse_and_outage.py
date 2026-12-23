# tests/test_sse_and_outage.py
from __future__ import annotations

import asyncio

import httpx
import pytest

from minutes_local.api.sse import format_event
from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.events import EventBroker
from minutes_local.jobs.retry import ProviderUnreachableError
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm, valid_summary_response


async def test_event_broker_delivers_and_drops_when_full() -> None:
    broker = EventBroker(max_queue=2)
    gen = broker.subscribe("m")
    task = asyncio.create_task(gen.__anext__())
    await asyncio.sleep(0)
    broker.publish("m", {"type": "job", "n": 1})
    assert (await task)["n"] == 1
    for n in (2, 3, 4):
        broker.publish("m", {"type": "job", "n": n})
    assert (await gen.__anext__())["n"] == 3                              # 古い 2 は落ちる
    assert (await gen.__anext__())["n"] == 4
    await gen.aclose()
    assert broker.subscriber_count("m") == 0


async def test_sse_stream_survives_keepalive(ctx: AppContext, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """無通信の keepalive を挟んでも購読が続く。

    wait_for で非同期ジェネレータの __anext__() を待つと、タイムアウトのキャンセルでジェネレータごと終わり、
    最初の keepalive の次の周回で接続が落ちた（15 秒静かな会議は必ず切れた）。
    """
    from types import SimpleNamespace

    from minutes_local.api import sse

    monkeypatch.setattr(sse, "KEEPALIVE_S", 0.02)
    disconnected = False

    async def is_disconnected() -> bool:
        return disconnected

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=ctx)), is_disconnected=is_disconnected)
    response = await sse.events("m-1", request)  # type: ignore[arg-type]
    body = response.body_iterator
    assert await asyncio.wait_for(body.__anext__(), 1) == b": keepalive\n\n"
    assert await asyncio.wait_for(body.__anext__(), 1) == b": keepalive\n\n"      # 2 回目の周回でも落ちない
    assert ctx.events.subscriber_count("m-1") == 1                                 # 購読は外れていない
    ctx.events.publish("m-1", {"type": "meeting_status", "status": "transcribing"})
    chunk = await asyncio.wait_for(body.__anext__(), 1)
    while chunk == b": keepalive\n\n":
        chunk = await asyncio.wait_for(body.__anext__(), 1)
    assert chunk.startswith(b"event: meeting_status\n")
    disconnected = True
    async for _ in body:                                                           # 切断を見て抜け、購読を外す
        pass
    assert ctx.events.subscriber_count("m-1") == 0


def test_format_event() -> None:
    assert format_event({"type": "meeting_status", "status": "completed"}) == 'event: meeting_status\ndata: {"type": "meeting_status", "status": "completed"}\n\n'


async def test_runner_publishes_job_events(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    received: list[dict] = []

    async def collect() -> None:
        async for ev in ctx.events.subscribe("m-1"):
            received.append(ev)
            if ev.get("type") == "summary_version":
                break

    t = asyncio.create_task(collect())
    await asyncio.sleep(0)
    await runner.run_until_idle()
    await asyncio.wait_for(t, 5)
    types = [e["type"] for e in received]
    assert "job" in types and "transcript_version" in types and types[-1] == "summary_version"


@pytest.mark.parametrize("silent", [False, True])
async def test_created_merge_job_is_published_while_pending(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch, silent: bool) -> None:
    """transcribe の完了（silent=False）・vad の完了（silent=True）で作った merge は、lease される前（pending）にも流す（§13）。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30) if silent else sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    published: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner.run_until_idle()
    # Assert: 作った時点の pending から流れる（流さないと、lease されるまで UI は待ちの merge を知らない）
    merges = [e["job"]["status"] for e in published if e.get("type") == "job" and e["job"]["job_type"] == "merge_transcript"]
    assert merges[0] == "pending" and "completed" in merges


async def test_ollama_outage_leaves_transcribed_then_completes(client: httpx.AsyncClient, ctx: AppContext,
                                                             runner: JobRunner, llm_provider: FakeSummaryProvider) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    llm_provider._responses = [ProviderUnreachableError("connection refused")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert m.status == "transcribed" and len(segs) == 6                     # transcript は残る（Invariant 2）
    assert job.status == "retrying" and job.error_class == "PROVIDER_UNREACHABLE" and job.attempts == 0
    # Ollama 復帰
    llm_provider._responses = [valid_summary_response]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
