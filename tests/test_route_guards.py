# tests/test_route_guards.py
"""状態を書き換えるエンドポイントが、前提を満たさない呼び出しを 4xx で断り、何も変えないこと。"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.jobs import handlers
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, delete_meeting, finalize, put_chunk, recording_dir, sine_pcm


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


def _record_events(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict[str, Any], list[str]]]:
    """流したイベントと、流した時点でコミット済みのジョブの id（読み取りの接続にはコミットした内容だけが見える）を控える。"""
    published: list[tuple[dict[str, Any], list[str]]] = []

    def record(meeting_id: str, event: dict[str, Any]) -> None:
        assert meeting_id == "m-1"
        with ctx.db.read() as conn:
            published.append((event, [j.id for j in repo.list_jobs(conn, "m-1")]))
    monkeypatch.setattr(ctx.events, "publish", record)
    return published


async def test_rerun_publishes_the_replaced_jobs_and_the_new_status_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の再実行はジョブを作り直して会議を transcribing に戻す。前のジョブが無くなったことを流さないと、開いている画面に前の id の行が残り、
    件数が合わない。1 件ずつの job イベントでは、消えた id を伝えられない。"""
    # Arrange
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        before = {j.id for j in repo.list_jobs(conn, "m-1")}
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})
    # Assert: 今のジョブの全件を 1 つのイベントで流し（購読のキューの上限に収まる）、その後に会議の状態を流す
    assert r.status_code == 202
    (jobs, committed), (status, _) = published
    assert jobs["type"] == "jobs" and [j["id"] for j in jobs["jobs"]] == committed
    assert [(j["job_type"], j["status"]) for j in jobs["jobs"]] == [("vad_chunk", "pending")] * 2
    assert before.isdisjoint(committed)
    assert status == {"type": "meeting_status", "status": "transcribing"}


async def test_regenerate_publishes_the_queued_summary_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """要約の再生成は、待機に戻したジョブを流す。流さないと、ほかのジョブが走っている間、開いている画面は completed のまま。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/summary/regenerate")
    # Assert
    assert r.status_code == 202
    [(event, committed)] = published
    assert event["type"] == "job" and event["job"]["id"] == r.json()["jobId"] and r.json()["jobId"] in committed
    assert (event["job"]["job_type"], event["job"]["status"]) == ("synthesize_minutes", "pending")


async def test_manual_transcribe_publishes_the_replaced_jobs_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """無音 Chunk の手動 STT は、作ったジョブを lease を待たずに流し、消した merge が無くなったことも伝える。作ったジョブだけを流すと、
    この STT が失敗して merge を作り直せない間、もう無い merge の行が開いている画面に残る。"""
    # Arrange
    await _all_skipped_meeting(client, ctx, runner)
    with ctx.db.read() as conn:
        merge = next(j.id for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript")
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    # Assert: 今のジョブの全件。作った transcribe を含み、消した merge を含まない
    assert r.status_code == 202
    [(event, committed)] = published
    assert event["type"] == "jobs" and [j["id"] for j in event["jobs"]] == committed
    assert merge not in committed
    created = next(j for j in event["jobs"] if j["id"] == r.json()["jobId"])
    assert (created["job_type"], created["status"]) == ("transcribe_chunk", "pending")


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
        failed = await delete_meeting(client, "m-1")
    # Assert: 消せたと返さず、会議を残す
    assert failed.status_code == 500 and failed.json()["code"] == "INTERNAL"
    assert (await client.get("/v1/meetings/m-1")).status_code == 200 and (rec / "mic/000001.wav").exists()
    # Act: やり直す
    retried = await delete_meeting(client, "m-1")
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
        assert (await delete_meeting(client, "m-1")).status_code == 500
    # Assert
    assert not rec.exists() and (await client.get("/v1/meetings/m-1")).status_code == 200
    assert (await delete_meeting(client, "m-1")).status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404


async def test_delete_resent_after_recreation_keeps_the_new_recording(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """削除の応答が失われて送り直した DELETE は、その間に同じ ID で作り直した会議を消さない。会議 ID だけでは、消してよい会議かを見分けられない。"""
    # Arrange: 前の会議を削除し（応答は失われた）、同じ ID で録音をやり直す
    await create_meeting(client)
    generation = (await client.get("/v1/meetings/m-1")).json()["generation"]
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    await create_meeting(client)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 201
    # Act
    resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 前の会議は既に無い（404）。作り直した会議と録音は残る
    assert resent.status_code == 404 and resent.json()["code"] == "NOT_FOUND"
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["generation"] != generation and (recording_dir(ctx, "m-1") / "mic/000000.wav").exists()
    listed = (await client.get("/v1/meetings")).json()["meetings"]
    assert [m["generation"] for m in listed] == [detail["generation"]]


async def test_delete_requires_the_generation(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """世代の無い削除は断る（無条件の削除にしない）。通すと、送り直した削除が作り直した会議を消す。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    # Act
    missing = await client.delete("/v1/meetings/m-1")
    empty = await client.delete("/v1/meetings/m-1", headers={"If-Match": ""})
    # Assert
    assert missing.status_code == 428 and missing.json()["code"] == "VALIDATION"
    assert empty.status_code == 404
    assert (recording_dir(ctx, "m-1") / "mic/000000.wav").exists()
    assert (await client.get("/v1/meetings/m-1")).status_code == 200


# ---- 大文字小文字だけが違う会議 ID（録音のディレクトリを共有しうる） ----

@pytest.mark.parametrize("directory", ["present", "missing"])
async def test_create_rejects_an_id_that_differs_only_in_case(client: httpx.AsyncClient, ctx: AppContext, directory: str) -> None:
    """大文字小文字を区別しないファイルシステム（macOS・Windows の既定）では、同じ録音のディレクトリになる。既にある会議のディレクトリがまだ無くても断る。"""
    # Arrange: 区別するファイルシステムでは、2 つの ID が同じディレクトリを指す形をシンボリックリンクで再現する
    await create_meeting(client, "m-1")
    rec, shared = recording_dir(ctx, "m-1"), recording_dir(ctx, "M-1")
    if not shared.exists():
        shared.symlink_to(rec, target_is_directory=True)
    if directory == "missing":
        shutil.rmtree(rec)
    body = {"title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 48000, "consentConfirmedAt": 1}
    # Act
    other = await client.post("/v1/meetings", json={"meetingId": "M-1", **body})
    same = await client.post("/v1/meetings", json={"meetingId": "m-1", **body})
    # Assert: 同じ ID の再送は従来どおり冪等
    assert other.status_code == 422 and other.json()["code"] == "VALIDATION"
    assert same.status_code == 200
    assert [m["meetingId"] for m in (await client.get("/v1/meetings")).json()["meetings"]] == ["m-1"]


async def test_create_accepts_a_case_variant_that_has_its_own_directory(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """大文字小文字を区別するファイルシステムでは、録音のディレクトリが別になるので断らない（Phase 1 と同じく 2 つの会議になる）。"""
    # Arrange: 区別しないファイルシステムで走らせても、2 つのパスを別の実体として扱わせる
    await create_meeting(client, "m-1")
    monkeypatch.setattr(os.path, "samefile", lambda _a, _b: False)
    body = {"title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 48000, "consentConfirmedAt": 1}
    # Act
    other = await client.post("/v1/meetings", json={"meetingId": "M-1", **body})
    # Assert
    assert other.status_code == 201
    assert {m["meetingId"] for m in (await client.get("/v1/meetings")).json()["meetings"]} == {"m-1", "M-1"}


async def test_delete_does_not_remove_recordings_shared_with_another_meeting(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """作成の検査より前からある組（Phase 1 の DB の行など）でも、片方の削除がもう片方の録音を消さない。"""
    # Arrange: 2 つの ID が同じディレクトリを指す。大文字小文字を区別するファイルシステムではシンボリックリンクで再現する
    await create_meeting(client, "m-1")
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        assert repo.insert_meeting(conn, repo.get_meeting(conn, "m-1").model_copy(update={"id": "M-1"}))
    rec, shared = recording_dir(ctx, "m-1"), recording_dir(ctx, "M-1")
    if not shared.exists():
        shared.symlink_to(rec, target_is_directory=True)
    # Act
    r = await delete_meeting(client, "M-1")
    # Assert: 断り、どちらの会議も録音も残す
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    assert (rec / "mic/000000.wav").exists()
    assert (await client.get("/v1/meetings/M-1")).status_code == 200


# ---- ノートの楽観ロック（基本設計 §14：If-Match は必須） ----

async def test_notes_of_a_recreated_meeting_do_not_accept_a_revision_of_the_deleted_one(client: httpx.AsyncClient) -> None:
    """削除して同じ ID で作り直した会議のノートは、消した会議が使った revision を使わない。使うと、消した会議で待っていた保存が一致して上書きする。"""
    # Arrange: revision 2 まで進めて削除する。ノートを作らないまま、もう一度削除しても忘れない
    async def save(json: object, revision: int) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": json}, headers={"If-Match": str(revision)})
    await create_meeting(client)
    for revision in range(2):
        assert (await save(["前の会議"], revision)).json()["revision"] == revision + 1
    for _ in range(2):
        assert (await delete_meeting(client, "m-1")).status_code == 204
        await create_meeting(client)
    empty = (await client.get("/v1/meetings/m-1/notes")).json()
    assert empty["blocknoteJson"] is None and empty["revision"] == 4       # 使った番号（0〜2）の次の 3 は、間に作り直した会議のもの
    # Act: 作り直した会議のノートを作った後に、前の会議の保存が届く
    created = await save(["作り直した会議"], 4)
    stale = [(await save(["前の会議の保存"], revision)).status_code for revision in (0, 1, 2, 3)]
    # Assert
    assert created.status_code == 200 and created.json()["revision"] == 5
    assert stale == [409, 409, 409, 409]
    assert (await client.get("/v1/meetings/m-1/notes")).json()["blocknoteJson"] == ["作り直した会議"]
    assert (await save(["続き"], 5)).json()["revision"] == 6


@pytest.mark.parametrize("stale_first", [True, False], ids=["stale-save-first", "new-save-first"])
async def test_first_save_of_a_deleted_meeting_does_not_enter_its_replacement(client: httpx.AsyncClient, stale_first: bool) -> None:
    """ノートを一度も保存しないまま削除した会議の最初の保存（If-Match: 0）は、作り直した会議のノートにならない。どちらが先に届いても同じ。"""
    # Arrange: どちらの画面も、ノートがまだ無い状態で revision を読んでいる
    async def save(json: object, revision: int) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": json}, headers={"If-Match": str(revision)})

    async def revision() -> int:
        value = (await client.get("/v1/meetings/m-1/notes")).json()["revision"]
        assert isinstance(value, int)
        return value
    await create_meeting(client)
    old = await revision()
    assert (await delete_meeting(client, "m-1")).status_code == 204
    await create_meeting(client)
    new = await revision()
    # Act
    sends = [("前の会議", old), ("作り直した会議", new)]
    results = {text: (await save([text], rev)).status_code for text, rev in (sends if stale_first else reversed(sends))}
    # Assert: 初めて作った会議の revision は従来どおり 0
    assert old == 0 and new != old
    assert results == {"前の会議": 409, "作り直した会議": 200}
    assert (await client.get("/v1/meetings/m-1/notes")).json()["blocknoteJson"] == ["作り直した会議"]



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


@pytest.mark.parametrize(("sent", "stored"), [({}, 2), ({"lastAppliedSummaryVersion": None}, None), ({"lastAppliedSummaryVersion": 3}, 3)],
                         ids=["omitted", "null", "number"])
async def test_notes_put_distinguishes_null_from_an_omitted_summary_version(client: httpx.AsyncClient, sent: dict[str, int | None],
                                                                            stored: int | None) -> None:
    """反映した要約の版は、省略なら前の値のまま、null なら消す。null を省略と同じに扱うと、要約を反映していない内容に置き換えても前の版が残る。"""
    # Arrange: 要約の版 2 を反映したノート
    await create_meeting(client)
    first = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["要約入り"], "lastAppliedSummaryVersion": 2}, headers={"If-Match": "0"})
    assert first.json()["lastAppliedSummaryVersion"] == 2
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["書き直し"], **sent}, headers={"If-Match": "1"})
    # Assert
    assert r.status_code == 200 and r.json()["lastAppliedSummaryVersion"] == stored
    assert (await client.get("/v1/meetings/m-1/notes")).json()["lastAppliedSummaryVersion"] == stored
