# tests/test_route_guards.py
"""状態を書き換えるエンドポイントが、前提を満たさない呼び出しを 4xx で断り、何も変えないこと。"""
from __future__ import annotations

import shutil
from pathlib import Path

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.jobs import handlers
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, recording_dir, sine_pcm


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


async def test_exclude_failed_is_refused_while_recording_and_upload_continues(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """Chunk がまだ 1 件も無い録音中の会議で通すと、merge が作られて会議が transcribed に進み、以後の Chunk の PUT が 409 になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    # Assert: 断り、ジョブを作らない。録音の保存は続けられる
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    with ctx.db.read() as conn:
        assert repo.list_jobs(conn, "m-1") == []
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 201


# ---- 会議の削除（確認項目書 DL-01） ----

async def test_delete_keeps_the_meeting_until_its_recordings_are_removed(client: httpx.AsyncClient, ctx: AppContext,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """録音を消せなければ会議の行を残し、もう一度の削除でやり直せる。行を先に消すと、残った録音の掃除に二度と届かない（次の削除は 404）。"""
    # Arrange: 録音の削除が途中で失敗する（開いているファイル・権限など）
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    rec = recording_dir(ctx, "m-1")

    def half_removed(path: Path, ignore_errors: bool = False) -> None:
        (rec / "mic/000000.wav").unlink()
        if not ignore_errors:
            raise PermissionError(13, "in use", str(path))
    # Act
    with monkeypatch.context() as m:
        m.setattr(shutil, "rmtree", half_removed)
        failed = await client.delete("/v1/meetings/m-1")
    # Assert: 消せたと返さず、会議を残す
    assert failed.status_code == 500 and failed.json()["code"] == "INTERNAL"
    assert (await client.get("/v1/meetings/m-1")).status_code == 200 and (rec / "mic/000001.wav").exists()
    # Act: やり直す
    retried = await client.delete("/v1/meetings/m-1")
    # Assert
    assert retried.status_code == 204 and not rec.exists()
    assert (await client.get("/v1/meetings/m-1")).status_code == 404


async def test_delete_interrupted_after_removing_recordings_can_be_retried(client: httpx.AsyncClient, ctx: AppContext,
                                                                           monkeypatch: pytest.MonkeyPatch) -> None:
    """録音を消した後・会議の行を消す前に落ちても行が残る。次の削除は、もう無い録音を消せたものとして扱い、行を消す。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    rec = recording_dir(ctx, "m-1")

    def interrupted(*_args: object) -> None:
        raise RuntimeError("interrupted")
    # Act
    with monkeypatch.context() as m:
        m.setattr(repo, "delete_meeting", interrupted)
        assert (await client.delete("/v1/meetings/m-1")).status_code == 500
    # Assert
    assert not rec.exists() and (await client.get("/v1/meetings/m-1")).status_code == 200
    assert (await client.delete("/v1/meetings/m-1")).status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404


# ---- ノートの楽観ロック（基本設計 §14：If-Match は必須） ----

@pytest.mark.parametrize(("if_match", "status"), [
    (None, 428),                                     # 付け忘れ
    ("", 422), ('"1"', 422), ("*", 422), ("-1", 422), ("1.0", 422),
    (b"\xb2", 422),                                  # 「²」。str.isdigit() は通すが int() は受けない
    ("9" * 5000, 422),                               # int() の桁数の上限を超える
], ids=["missing", "empty", "quoted", "any", "negative", "decimal", "superscript", "too-long"])
async def test_notes_put_requires_a_revision(client: httpx.AsyncClient, if_match: str | bytes | None, status: int) -> None:
    """If-Match が無い・revision として読めない保存は、無条件の上書きにせず断る。通すと、別の画面の新しい保存を 409 なしで消す。"""
    # Arrange: revision 1 のノート
    await create_meeting(client)
    saved = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["保存済み"]}, headers={"If-Match": "0"})
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["上書き"]},
                         headers={} if if_match is None else {"If-Match": if_match})
    # Assert
    assert r.status_code == status and r.json()["code"] == "VALIDATION"
    notes = (await client.get("/v1/meetings/m-1/notes")).json()
    assert notes["blocknoteJson"] == ["保存済み"] and notes["revision"] == 1
