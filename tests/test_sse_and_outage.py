# tests/test_sse_and_outage.py
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from minutes_local.api.sse import format_event
from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.events import EventBroker
from minutes_local.jobs.retry import InvalidAudioError, ProviderUnreachableError
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.stt.fake_provider import FakeSTTProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm, valid_summary_response


async def _rest(stream: AsyncIterator[Any]) -> list[Any]:
    """終わるまでの残り。終わらない不具合でテストが止まらないよう、呼び出し側で wait_for を付ける。"""
    return [item async for item in stream]


async def test_event_broker_ends_the_subscription_when_the_queue_overflows() -> None:
    """あふれた購読は終わらせる。古いイベントだけを落として続けると、受け手は欠けたことに気づかない。上限は超えない。"""
    # Arrange: 遅い購読者（slow）と、同じ会議を見ている普通の購読者（other）
    broker = EventBroker(max_queue=2)
    slow, other = broker.attach("m"), broker.attach("m")
    # Act
    for n in (1, 2, 3, 4):
        broker.publish("m", {"type": "job", "n": n})
        assert other.get_nowait() == {"type": "job", "n": n}              # ほかの購読には影響しない
    # Assert: 入っていた分の後に終わりの印が来て、以後のイベントは入らない
    assert slow.qsize() == 2
    assert slow.get_nowait() == {"type": "job", "n": 2} and slow.get_nowait() is None
    assert broker.subscriber_count("m") == 1
    broker.detach("m", slow)                                              # SSE の後始末。2 回目でも構わない
    assert broker.subscriber_count("m") == 1


async def test_event_broker_subscribe_delivers_and_stops_after_overflow() -> None:
    broker = EventBroker(max_queue=2)
    gen = broker.subscribe("m")
    task = asyncio.create_task(gen.__anext__())
    await asyncio.sleep(0)
    broker.publish("m", {"type": "job", "n": 1})
    assert (await asyncio.wait_for(task, 1))["n"] == 1
    for n in (2, 3, 4):
        broker.publish("m", {"type": "job", "n": n})
    assert [ev["n"] for ev in await asyncio.wait_for(_rest(gen), 1)] == [3]   # あふれたら終わる（待ち続けない）
    assert broker.subscriber_count("m") == 0


async def test_sse_stream_closes_when_the_subscriber_falls_behind(ctx: AppContext) -> None:
    """購読があふれたら接続を閉じる。開いたままだと、画面はつなぎ直さず（open が来ず）、落ちたイベントを補完で取り戻せない。"""
    # Arrange: 読み取りの遅い画面
    from types import SimpleNamespace

    from minutes_local.api import sse

    async def is_disconnected() -> bool:
        return False

    ctx.events = EventBroker(max_queue=2)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=ctx)), is_disconnected=is_disconnected)
    body = (await sse.events("m-1", request)).body_iterator  # type: ignore[arg-type]
    first = asyncio.create_task(body.__anext__())
    await asyncio.sleep(0)
    ctx.events.publish("m-1", {"type": "job", "n": 0})
    await asyncio.wait_for(first, 1)
    # Act: 読まれないうちに上限を超える
    for n in (1, 2, 3):
        ctx.events.publish("m-1", {"type": "job", "n": n})
    rest = await asyncio.wait_for(_rest(body), 1)
    # Assert: ストリームが終わり、購読も残らない
    assert rest == [format_event({"type": "job", "n": 2}).encode()]
    assert ctx.events.subscriber_count("m-1") == 0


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
    async with asyncio.timeout(5):                                                 # 1 回ごとの上限だけだと、keepalive が続く限り終わらない
        chunk = await asyncio.wait_for(body.__anext__(), 1)
        while chunk == b": keepalive\n\n":
            chunk = await asyncio.wait_for(body.__anext__(), 1)
    assert chunk.startswith(b"event: meeting_status\n")
    disconnected = True
    await asyncio.wait_for(_rest(body), 5)                                         # 切断を見て抜け、購読を外す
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


async def test_created_summary_job_is_published_while_pending(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """merge が作った要約ジョブも、lease される前（pending）に流す。流すのは merge のコミットの後（§13）。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    published: list[tuple[str, str]] = []

    def record(_meeting_id: str, event: dict) -> None:  # type: ignore[type-arg]
        if event["type"] == "transcript_version":
            published.append(("transcript_version", ""))
        elif event["type"] == "job" and event["job"]["job_type"] == "synthesize_minutes":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]) is not None      # コミットした内容だけが見える接続
            published.append(("job", event["job"]["status"]))
    monkeypatch.setattr(ctx.events, "publish", record)
    # Act
    await runner.run_until_idle()
    # Assert
    assert published[:2] == [("transcript_version", ""), ("job", "pending")] and published[-1] == ("job", "completed")


async def _meeting_with_a_failed_chunk(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                       monkeypatch: pytest.MonkeyPatch) -> tuple[str, list[dict]]:  # type: ignore[type-arg]
    """transcribe が 1 件 failed の会議を作り、以後に流れた job を記録する（流した時点でコミット済みの状態と一致すること）。"""
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        [failed] = [j.id for j in repo.list_jobs(conn, "m-1") if j.status == "failed"]
        conn.execute("UPDATE processing_jobs SET updated_at = 1 WHERE id = ?", (failed,))
    published: list[dict] = []  # type: ignore[type-arg]

    def record(_meeting_id: str, event: dict) -> None:  # type: ignore[type-arg]
        if event["type"] == "job":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]).status == event["job"]["status"]
            published.append(event["job"])
    monkeypatch.setattr(ctx.events, "publish", record)
    return failed, published


async def test_retry_publishes_the_pending_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """再試行は、ワーカーが拾うのを待たずに pending を流す。流さないと、別の画面は（ほかのジョブが走っている間）failed のまま。"""
    # Arrange
    failed, published = await _meeting_with_a_failed_chunk(client, ctx, runner, stt_provider, monkeypatch)
    # Act
    assert (await client.post(f"/v1/jobs/{failed}/retry")).status_code == 200
    refused = await client.post(f"/v1/jobs/{failed}/retry")
    # Assert: 断った再試行では流さない
    assert refused.status_code == 422
    assert [(j["id"], j["status"]) for j in published] == [(failed, "pending")]


async def test_exclude_failed_publishes_every_changed_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                         stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """除外は、cancelled にしたジョブと、それで作った merge を流す。cancelled の updated_at も進める（画面は古い行を捨てる）。"""
    # Arrange
    failed, published = await _meeting_with_a_failed_chunk(client, ctx, runner, stt_provider, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    # Assert
    assert r.json() == {"meetingId": "m-1", "excluded": 1}
    assert [(j["job_type"], j["status"]) for j in published] == [("transcribe_chunk", "cancelled"), ("merge_transcript", "pending")]
    assert published[0]["id"] == failed and published[0]["updated_at"] > 1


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
