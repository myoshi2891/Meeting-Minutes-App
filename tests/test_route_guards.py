# tests/test_route_guards.py
"""状態を書き換えるエンドポイントが、前提を満たさない呼び出しを 4xx で断り、何も変えないこと。"""
from __future__ import annotations

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.jobs import handlers
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, sine_pcm


async def _detail(client: httpx.AsyncClient) -> dict:  # type: ignore[type-arg]
    return (await client.get("/v1/meetings/m-1")).json()


async def test_rerun_is_refused_while_recording_and_upload_continues(client: httpx.AsyncClient) -> None:
    await create_meeting(client)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code in (200, 201)
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    # 通すと会議が transcribing に進み、以後の Chunk の PUT が「確定済み」の 409 になる（録音の保存が止まる）
    assert (await _detail(client))["status"] not in ("transcribing", "transcribed")
    assert (await put_chunk(client, "m-1", 1, sine_pcm(30))).status_code in (200, 201)


async def test_rerun_rejects_a_model_that_is_not_installed(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "large-v3"})   # 配置済みは small / base / tiny
    assert r.status_code == 422 and (await _detail(client))["status"] == "completed"           # 何も消していない
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})
    assert r.status_code == 202 and r.json()["jobsCreated"] == 1
    await runner.run_until_idle()
    assert (await _detail(client))["sttModelUsed"] == "base"



async def _all_skipped_meeting(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # サーバー VAD がすべて無音と判定する（false negative の再現）
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    d = await _detail(client)
    assert d["sttStatusCounts"]["skipped"] == 2 and d["transcriptVersion"] == 1


async def test_manual_transcribe_of_skipped_chunk_reaches_the_transcript(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.get("/v1/meetings/m-1/transcript")).json()["segments"] == []
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    assert r.status_code == 202 and isinstance(r.json()["jobId"], str)
    await runner.run_until_idle()
    d = await _detail(client)
    assert d["sttStatusCounts"] == {"pending": 0, "queued": 0, "processing": 0, "completed": 1, "skipped": 1, "failed": 0}
    # merge をやり直して版が上がる（完了済みの merge ジョブが残ったままだと、STT の結果が transcript に入らない）
    assert d["transcriptVersion"] == 2
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert t["segments"] and {s["chunkSequenceNo"] for s in t["segments"]} == {1}
    # 要約は自動では作り直さない（transcribed に戻る。利用者が再生成を押す）
    assert d["status"] == "transcribed" and d["latestSummaryVersion"] == 1


async def test_manual_stt_committed_during_merge_schedules_followup_merge(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """merge の書き込みの後・完了の記録の前に、手動 STT の Chunk が初めて完了しても、その merge の後に作り直す merge が入れる（§12）。"""
    # Arrange: 1 つ目の Chunk の手動 STT で merge を作り直させ、その merge の実行中に 2 つ目の Chunk の手動 STT を完了させる
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 202
    real_merge = runner.handlers["merge_transcript"]
    done_during_merge = False

    async def merge_then_transcribe(c: AppContext, merge_job: Job) -> str | None:
        nonlocal done_during_merge
        result = await real_merge(c, merge_job)
        if not done_during_merge:
            done_during_merge = True
            assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
            async with c.db.write() as conn:
                job = repo.lease_job(conn, "w-manual", ["transcribe_chunk"], now_ms())
                assert job is not None
            await handlers.handle_transcribe(c, job)
            async with c.db.write() as conn:
                assert repo.finish_job(conn, job.id, "w-manual", job.attempts, "completed")
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_transcribe)   # HANDLERS は共有なのでテスト後に戻す
    # Act
    await runner.run_until_idle()
    # Assert: 作り直した merge（版 3）に両方の Chunk が入る
    d = await _detail(client)
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert done_during_merge and d["transcriptVersion"] == 3
    assert {s["chunkSequenceNo"] for s in t["segments"]} == {0, 1}


async def test_manual_stt_finishing_after_running_merge_remerges(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """受け付けた時点で実行中だった merge（消せない）が先に終わっても、その Chunk の STT の完了で merge を作り直す（§12）。"""
    # Arrange: 1 つ目の Chunk の手動 STT で作り直した merge の実行中に、2 つ目の Chunk の手動 STT を受け付ける
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 202
    real_merge = runner.handlers["merge_transcript"]
    requested = False

    async def merge_then_request(c: AppContext, merge_job: Job) -> str | None:
        nonlocal requested
        result = await real_merge(c, merge_job)
        if not requested:
            requested = True
            assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_request)
    # Act
    await runner.run_until_idle()
    # Assert: 完了済みの merge が残ったままだと、2 つ目の Chunk は版 2 の後の transcript に入らない
    d = await _detail(client)
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert requested and d["transcriptVersion"] == 3
    assert {s["chunkSequenceNo"] for s in t["segments"]} == {0, 1}


async def test_manual_transcribe_is_refused_unless_the_chunk_is_skipped(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
    # 2 回目：もう skipped ではない。通すと、ジョブを作れない（一意制約）まま Chunk だけ queued になり、merge が永久に止まる
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    await runner.run_until_idle()
    assert (await _detail(client))["sttStatusCounts"]["queued"] == 0
    assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 422   # completed の Chunk も同じ
    assert (await client.post("/v1/meetings/m-1/chunks/mic/9/transcribe")).status_code == 404


async def test_manual_transcribe_is_refused_before_the_transcript_exists(client: httpx.AsyncClient) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 422   # 録音中
    await finalize(client, "m-1", mic=1)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 422   # transcribing（merge 前）


async def test_settings_are_validated_and_model_can_be_reset_to_auto(client: httpx.AsyncClient, ctx: AppContext) -> None:
    for bad in ({"language": "xx"}, {"sttModel": "bogus"}, {"vadSamplingRatio": 7}, {"vadSamplingRatio": -0.1}, {"llmModel": "  "}):
        r = await client.put("/v1/settings", json=bad)
        assert r.status_code == 422 and r.json()["code"] == "VALIDATION", bad
    with ctx.db.read() as conn:
        assert repo.get_settings(conn) == {}                          # 1 つも保存していない
    assert ctx.settings.language == "ja" and ctx.settings.stt_model is None
    r = await client.put("/v1/settings", json={"language": "auto", "sttModel": "tiny", "vadSamplingRatio": 0.1})
    assert r.status_code == 200 and r.json()["updated"] == ["language", "stt_model", "vad_sampling_ratio"]
    assert ctx.settings.stt_model == "tiny"
    r = await client.put("/v1/settings", json={"sttModel": ""})       # 空文字 = 指定を外して自動選定に戻す
    assert r.status_code == 200 and ctx.settings.stt_model is None
    with ctx.db.read() as conn:
        assert repo.get_settings(conn)["stt_model"] is None


async def test_exclude_failed_on_unknown_meeting_is_404(client: httpx.AsyncClient) -> None:
    r = await client.post("/v1/meetings/nope/jobs/exclude-failed")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"     # 外部キー違反の 500 にしない
