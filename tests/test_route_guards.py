# tests/test_route_guards.py
"""状態を書き換えるエンドポイントが、前提を満たさない呼び出しを 4xx で断り、何も変えないこと。"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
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
from minutes_local.storage import deletion
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, delete_meeting, finalize, put_chunk, recording_dir, sine_pcm


def _link_directory(link: Path, target: Path) -> None:
    """ディレクトリへのシンボリックリンクを作る。作る権限の無い Windows（開発者モードでも管理者でもない。エラー 1314）でだけ skip し、ほかの失敗は隠さない。"""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:      # ERROR_PRIVILEGE_NOT_HELD
            pytest.skip("creating symbolic links needs a privilege on this Windows account")
        raise


@pytest.mark.parametrize(("winerror", "skipped"), [(1314, True), (5, False), (None, False)], ids=["privilege", "access-denied", "posix"])
def test_link_helper_skips_only_without_the_windows_privilege(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, winerror: int | None, skipped: bool) -> None:
    # Arrange
    error = OSError(22, "cannot create a link")
    if winerror is not None:
        error.winerror = winerror  # type: ignore[attr-defined]

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise error
    monkeypatch.setattr(Path, "symlink_to", refuse)
    # Act / Assert
    with pytest.raises(pytest.skip.Exception if skipped else OSError):
        _link_directory(tmp_path / "link", tmp_path)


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


def _record_events(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict[str, Any], dict[str, str]]]:
    """流したイベントと、流した時点でコミット済みのジョブの id と状態（読み取りの接続にはコミットした内容だけが見える）を控える。"""
    published: list[tuple[dict[str, Any], dict[str, str]]] = []

    def record(meeting_id: str, event: dict[str, Any]) -> None:
        assert meeting_id == "m-1"
        with ctx.db.read() as conn:
            published.append((event, {j.id: j.status for j in repo.list_jobs(conn, "m-1")}))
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
    assert jobs["type"] == "jobs" and [j["id"] for j in jobs["jobs"]] == list(committed)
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
    assert event["type"] == "job" and event["job"]["id"] == r.json()["jobId"]
    # 再生成は同じ行を待機に戻すので、id は前からある。コミットの前に流したことは、状態でしか分からない
    assert committed[r.json()["jobId"]] == "pending"
    assert (event["job"]["job_type"], event["job"]["status"]) == ("synthesize_minutes", "pending")


@pytest.mark.parametrize("status", ["leased", "processing"])
async def test_regenerate_is_refused_while_the_summary_is_running(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  monkeypatch: pytest.MonkeyPatch, status: str) -> None:
    """実行中の要約を待機に戻すと、LLM は動いたままなのに STT の排他（Runner.allowed_types）が外れ、同じ会議の要約も二重に走る。"""
    # Arrange: STT と要約を重ねない設定で、要約が動いている
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    ctx.models.allow_concurrent_stt_and_llm = False
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-active", ["synthesize_minutes"], now_ms())
        assert job is not None and (status == "leased" or repo.mark_processing(conn, job.id, "w-active", None))
    # Act
    with monkeypatch.context() as m:
        published = _record_events(ctx, m)
        r = await client.post("/v1/meetings/m-1/summary/regenerate")
    # Assert: 断り、何も変えない
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION" and published == []
    with ctx.db.read() as conn:
        assert repo.lease_is_current(conn, job.id, "w-active", job.attempts)
    assert "transcribe_chunk" not in runner.allowed_types()
    # 動いていた要約は保存でき、終わればまた受け付ける
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        assert repo.finish_job(conn, job.id, "w-active", job.attempts, "completed")
    assert (await _detail(client))["latestSummaryVersion"] == 2
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202


async def test_regenerate_restarts_a_summary_that_waits_for_its_retry(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """失敗して次の試行を待っている要約（Ollama の未起動など）は動いていないので、再生成ですぐに始める。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'retrying', next_run_at = ? WHERE job_type = 'synthesize_minutes'", (now_ms() + 3_600_000,))
    # Act
    r = await client.post("/v1/meetings/m-1/summary/regenerate")
    await runner.run_until_idle()
    # Assert
    assert r.status_code == 202 and (await _detail(client))["latestSummaryVersion"] == 2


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
    assert event["type"] == "jobs" and [j["id"] for j in event["jobs"]] == list(committed)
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

def _stored_audio(ctx: AppContext) -> list[str]:
    """データディレクトリに残っている録音（退けた場所を含む）のファイル名。"""
    return sorted(p.name for p in ctx.settings.recordings_dir.rglob("*.wav"))


async def _two_chunk_meeting(client: httpx.AsyncClient) -> str:
    """録音が 2 件ある会議を作り、世代を返す。"""
    await create_meeting(client)
    for seq in range(2):
        assert (await put_chunk(client, "m-1", seq, sine_pcm(1))).status_code == 201
    return str((await client.get("/v1/meetings/m-1")).json()["generation"])


def _half_removed(path: Path) -> None:
    """途中で失敗する録音の削除（開いているファイル・権限など）。"""
    sorted(Path(path).rglob("*.wav"))[0].unlink()
    raise PermissionError(13, "in use", str(path))


@pytest.mark.parametrize("failing", ["rename", "sync", "row", "commit"])
async def test_failed_delete_keeps_every_recording_of_the_remaining_meeting(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch, failing: str) -> None:
    """削除が失敗して会議が残るなら、録音は 1 つも欠けない。ブラウザを経ずに届いた録音（IndexedDB に保存できなかった Chunk）は手元に控えが無く、
    一部でも先に消すと、残った会議の録音を二度と直せない。もう一度の削除でやり直せる。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    rec, real_rename, real_delete = recording_dir(ctx, "m-1"), os.rename, repo.delete_meeting

    def in_use(src: Any, dst: Any) -> None:
        if Path(src) == rec:
            raise PermissionError(13, "in use", str(src))
        real_rename(src, dst)

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")

    def delete_then_break_the_commit(conn: Any, meeting_id: str) -> None:
        real_delete(conn, meeting_id)
        conn.execute("PRAGMA defer_foreign_keys = ON")              # 外部キーの検査を COMMIT まで遅らせる
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('x','gone','merge_transcript','pending',1,1)")
    # Act
    with monkeypatch.context() as m:
        if failing == "rename":
            m.setattr(os, "rename", in_use)
        elif failing == "sync":
            m.setattr(deletion, "sync_directories", broken)
        else:
            m.setattr(repo, "delete_meeting", broken if failing == "row" else delete_then_break_the_commit)
        failed = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 会議も録音も元のまま（一覧でも登録済みのまま）
    assert failed.status_code == 500 and failed.json()["code"] == "INTERNAL"
    assert (await client.get("/v1/meetings/m-1")).status_code == 200
    assert [(rec / f"mic/{seq:06d}.wav").is_file() for seq in range(2)] == [True, True]
    assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]
    # Act / Assert: やり直せば、どこにも残らない
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404 and _stored_audio(ctx) == [] and not rec.exists()


@pytest.mark.parametrize("recreated", [False, True])
async def test_delete_whose_audio_could_not_be_removed_is_finished_by_resending_it(client: httpx.AsyncClient, ctx: AppContext,
                                                                                   monkeypatch: pytest.MonkeyPatch, recreated: bool) -> None:
    """会議の行を消した後で録音を消せなければ、消せたとは返さない（500）。会議は残らず、同じ要求を送り直せば続きを消す（確認項目書 DL-01）。
    その間に同じ ID で作り直した会議の録音は消さない。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    # Act
    with monkeypatch.context() as m:
        m.setattr(shutil, "rmtree", _half_removed)
        failed = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 欠けた録音の会議を残さない
    assert failed.status_code == 500 and _stored_audio(ctx) != []
    assert (await client.get("/v1/meetings/m-1")).status_code == 404 and (await client.get("/v1/meetings")).json()["meetings"] == []
    if recreated:
        await create_meeting(client)
        assert (await put_chunk(client, "m-1", 7, sine_pcm(1))).status_code == 201
    # Act
    resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 消し終えた後の送り直しは、従来どおり 404
    assert resent.status_code == 204 and _stored_audio(ctx) == (["000007.wav"] if recreated else [])
    assert (await client.get("/v1/meetings/m-1")).status_code == (200 if recreated else 404)
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 404


def _meetings_after_power_loss(ctx: AppContext, copy_path: Path) -> int:
    """DB の本体だけ（電源断で WAL を失った状態）に残る会議の数。"""
    copy = sqlite3.connect(shutil.copyfile(ctx.settings.db_path, copy_path))
    try:
        return int(copy.execute("SELECT COUNT(*) FROM meetings").fetchone()[0])
    finally:
        copy.close()


async def test_recordings_are_removed_only_after_the_row_deletion_is_on_disk(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """録音は、会議の行の削除がディスクに残ってから消す。コミットしただけ（WAL。synchronous = NORMAL）だと、電源断で行だけが戻り、録音の無い会議が残る。"""
    # Arrange: 録音を消し始めた時点の DB の本体（電源断で WAL を失った状態）を控える。会議は、もう本体に書かれている
    generation = await _two_chunk_meeting(client)
    await ctx.db.flush()
    real_rmtree = shutil.rmtree
    assert _meetings_after_power_loss(ctx, tmp_path / "copy.sqlite") == 1
    seen: list[int] = []

    def snapshot_then_remove(path: Path) -> None:
        seen.append(_meetings_after_power_loss(ctx, tmp_path / "copy.sqlite"))
        real_rmtree(path)
    # Act
    with monkeypatch.context() as m:
        m.setattr(shutil, "rmtree", snapshot_then_remove)
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    # Assert
    assert seen == [0]


@pytest.mark.parametrize("generation", ["", ".", "..", "../recordings", "../m-1", "../../recordings/m-1"])
async def test_delete_never_uses_the_generation_header_as_a_path(client: httpx.AsyncClient, ctx: AppContext, generation: str) -> None:
    """If-Match は外部入力。退けた録音を探すときにパスへつなぐと、ほかの会議の録音やデータディレクトリを消せてしまう。"""
    # Arrange: 退けたままの録音がある
    await _two_chunk_meeting(client)
    leftover = ctx.settings.recordings_dir / deletion.DELETED_DIR / "someone-else" / "mic" / "000009.wav"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"x")
    # Act
    responses = [await client.delete(f"/v1/meetings/{meeting}", headers={"If-Match": generation}) for meeting in ("m-1", "unknown")]
    # Assert
    assert [r.status_code for r in responses] == [404, 404]
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav", "000009.wav"]


@pytest.mark.parametrize("committed", [False, True])
async def test_interrupted_delete_is_settled_at_startup(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                        committed: bool) -> None:
    """削除の途中で落ちたら、次の起動で決着させる。会議の行が残っていれば（コミットの前に落ちた）録音を戻し、消えていれば録音を消す。"""
    # Arrange: 録音を退けた後に落ちた。もう 1 つ、前から消せずに残っている録音がある
    generation = await _two_chunk_meeting(client)
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        if committed:
            repo.delete_meeting(conn, "m-1")
    stuck = ctx.settings.recordings_dir / deletion.DELETED_DIR / "00-stuck"
    (stuck / "mic").mkdir(parents=True)
    real_rmtree = shutil.rmtree

    def remove(path: Path) -> None:
        if Path(path) == stuck:
            raise PermissionError(13, "in use", str(path))
        real_rmtree(path)
    monkeypatch.setattr(shutil, "rmtree", remove)
    # Act: 1 つを消せなくても、残りを片付ける（起動を止めない）
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert
    assert _stored_audio(ctx) == ([] if committed else ["000000.wav", "000001.wav"]) and stuck.exists()
    assert (recording_dir(ctx, "m-1") / "mic/000001.wav").exists() is not committed
    if not committed:
        assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]


async def _crashed_after_committing_the_delete(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """会議の削除をコミットした後、ディスクに残す（Database.flush）前にプロセスが落ちた状態。行の削除は WAL にだけある。"""
    generation = await _two_chunk_meeting(client)
    await ctx.db.flush()
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        repo.delete_meeting(conn, "m-1")


async def test_startup_removes_recordings_only_after_the_row_deletion_is_on_disk(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """起動時の後始末も、会議の行の削除がディスクに残ってから録音を消す。前のプロセスのコミットは、見えていてもディスクに残っているとは限らない。"""
    # Arrange
    await _crashed_after_committing_the_delete(client, ctx)
    assert _meetings_after_power_loss(ctx, tmp_path / "copy.sqlite") == 1
    real_rmtree = shutil.rmtree
    seen: list[int] = []

    def snapshot_then_remove(path: Path) -> None:
        seen.append(_meetings_after_power_loss(ctx, tmp_path / "copy.sqlite"))
        real_rmtree(path)
    monkeypatch.setattr(shutil, "rmtree", snapshot_then_remove)
    # Act
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert
    assert seen == [0] and _stored_audio(ctx) == []


async def test_startup_keeps_recordings_while_the_row_deletion_cannot_be_flushed(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """行の削除をディスクに残せなければ、録音を消さずに残す（起動は止めない）。次の起動で消す。"""
    # Arrange: 別の接続が前の状態を読んだままで、チェックポイントが終わらない
    await _two_chunk_meeting(client)
    reader = sqlite3.connect(ctx.settings.db_path, isolation_level=None)
    reader.execute("BEGIN")
    assert reader.execute("SELECT COUNT(*) FROM meetings").fetchone()[0] == 1
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), repo.get_meeting(conn, "m-1").generation)
        repo.delete_meeting(conn, "m-1")

    def settle() -> None:
        with ctx.db.read() as conn:
            conn.execute("PRAGMA busy_timeout = 0")
            deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Act / Assert
    try:
        settle()
        assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    finally:
        reader.close()
    settle()
    assert _stored_audio(ctx) == []


async def _delete_that_cannot_be_put_back(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, generation: str) -> None:
    """録音を退けた後の同期に失敗し、元へ戻す rename にも失敗した削除。会議は残り、録音は .deleted に退けたまま。"""
    rec, real_rename = recording_dir(ctx, "m-1"), os.rename

    def only_away(src: Any, dst: Any) -> None:
        if Path(dst) == rec:
            raise PermissionError(13, "in use", str(dst))
        real_rename(src, dst)

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")
    with monkeypatch.context() as m:
        m.setattr(os, "rename", only_away)
        m.setattr(deletion, "sync_directories", broken)
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 500
    assert not rec.exists()
    assert len(_stored_audio(ctx)) == 2


@pytest.mark.parametrize("then", ["restart", "delete"])
async def test_recordings_left_aside_are_recovered_after_the_directory_was_recreated(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch, then: str) -> None:
    """退けたまま戻せなかった録音は、その間に再送が同じ場所を作り直していても、残りを戻せる。ディレクトリごとの rename は、中身のある場所へは
    必ず失敗するので、残りの録音がいつまでも読めない。書き直された録音は、退けた方で上書きしない。"""
    # Arrange: 2 件とも退けたまま。1 件目だけを再送で書き戻す
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    repaired = (rec / "mic/000000.wav").stat().st_ino
    if then == "delete":
        # Act / Assert: 起動し直さなくても、もう一度の削除で消し終える
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
        assert _stored_audio(ctx) == []
        assert not rec.exists()
        return
    # Act: 次の起動
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert: 2 件とも元の場所にあり、.deleted には残らない
    assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]
    assert (rec / "mic/000000.wav").stat().st_ino == repaired
    assert (rec / "meeting.json").is_file()
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)
    assert (await finalize(client, "m-1", mic=2)).status_code == 200


async def test_set_aside_copy_is_kept_until_the_rewritten_recording_is_on_disk(client: httpx.AsyncClient, ctx: AppContext,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """退けた録音を消すのは、書き直された録音のディレクトリを同期した後。再送の書き込みが rename の後の同期に失敗していると（PUT は 500）、録音は
    見えていても電源断で失われうるので、先に消すと両方を失う。同期できなければ消さずに残し、次の起動でやり直す。"""
    # Arrange: 2 件とも退けたまま。1 件目だけを再送で書き戻す
    generation = await _two_chunk_meeting(client)
    rec, recordings = recording_dir(ctx, "m-1"), ctx.settings.recordings_dir
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    aside, real_sync = recordings / deletion.DELETED_DIR / generation / "mic/000000.wav", deletion.sync_directories
    synced: list[tuple[Path, Path, bool]] = []

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")

    def recorded(leaf: Path, top: Path) -> None:
        synced.append((leaf, top, aside.exists()))
        real_sync(leaf, top)
    # Act: 同期できない起動
    with monkeypatch.context() as m:
        m.setattr(deletion, "sync_directories", broken)
        _settle(ctx)
    # Assert
    assert aside.is_file()
    # Act: 次の起動
    monkeypatch.setattr(deletion, "sync_directories", recorded)
    _settle(ctx)
    # Assert: 退けた録音があるうちに、recordings/ まで同期している（後の 2 回は、移した後、退けた側のディレクトリを消す前の同期）
    assert synced == [(rec / "mic", recordings, True), (rec / "mic", recordings, False), (rec, recordings, False)]
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    assert not deletion.is_set_aside(recordings, generation)


@pytest.mark.parametrize("case", ["files", "directory", "retry"])
async def test_set_aside_directory_is_removed_only_after_the_moved_recordings_are_on_disk(client: httpx.AsyncClient, ctx: AppContext,
                                                                                          monkeypatch: pytest.MonkeyPatch, case: str) -> None:
    """重なるファイルが無くても、退けた側のディレクトリを消すのは、移した先を同期した後。移しただけでは、電源断で移動が失われ、退けた側の削除だけが
    残りうる（録音がどちらからも見えなくなる）。前の起動が移した後の同期に失敗していれば、もう移すものが無くても同期する。"""
    # Arrange: 2 件とも退けたまま。作り直された場所には、退けた録音と重なるファイルが無い（directory では mic/ ごと無い）
    generation = await _two_chunk_meeting(client)
    rec, recordings = recording_dir(ctx, "m-1"), ctx.settings.recordings_dir
    aside, real_sync = recordings / deletion.DELETED_DIR / generation, deletion.sync_directories
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    if case == "directory":
        rec.mkdir()
    else:
        assert (await put_chunk(client, "m-1", 2, sine_pcm(1))).status_code == 201
    source, target = (aside, rec) if case == "directory" else (aside / "mic", rec / "mic")
    synced: list[tuple[Path, Path]] = []

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")

    def recorded(leaf: Path, top: Path) -> None:
        if source.exists() and all((rec / f"mic/{seq:06d}.wav").is_file() for seq in range(2)):
            synced.append((leaf, top))
        real_sync(leaf, top)
    if case == "retry":
        with monkeypatch.context() as m:
            m.setattr(deletion, "sync_directories", broken)
            _settle(ctx)
        assert source.is_dir()
        assert list(source.iterdir()) == []
    monkeypatch.setattr(deletion, "sync_directories", recorded)
    # Act
    _settle(ctx)
    # Assert: 録音を移した後、退けた側のディレクトリがあるうちに、recordings/ まで同期している
    assert (target, recordings) in synced
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav", *([] if case == "directory" else ["000002.wav"])]
    assert not deletion.is_set_aside(recordings, generation)


async def _damaged_rewrite_beside_the_set_aside_copy(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> tuple[str, bytes]:
    """録音は 2 件とも退けたまま。1 件目は再送で書き戻され、控えも今の世代で書かれた後に、書き戻した方のファイルだけが壊れた。
    戻り値は会議の世代と、退けてある 1 件目の内容（無事な唯一の写し）。"""
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    good = (rec / "mic/000000.wav").read_bytes()
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    await create_meeting(client)
    assert deletion.generation_of(rec) == generation
    (rec / "mic/000000.wav").write_bytes(b"damaged")
    return generation, good


async def test_set_aside_recording_that_differs_from_the_kept_one_is_not_removed(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """退けた録音を合わせるとき、同じ名前の録音が既にあっても、内容が違えば消さずに別の名前で残す。書き戻した方が後から壊れていると、退けた方が
    無事な唯一の写しになる。前に残した写しも上書きしない。録音としては数えず、控え（meeting.json）は今の行の内容の方だけを残す。"""
    # Arrange: 前の合わせで残した写しもある
    generation, good = await _damaged_rewrite_beside_the_set_aside_copy(client, ctx, monkeypatch)
    rec, aside = recording_dir(ctx, "m-1"), ctx.settings.recordings_dir / deletion.DELETED_DIR / generation
    (rec / "mic/000000.wav.1.aside").write_bytes(b"kept earlier")
    (aside / "mic/000000.wav.1.aside").write_bytes(b"kept even earlier")
    (aside / "meeting.json").write_bytes(b"{}")
    synced: list[tuple[Path, bool]] = []
    real_sync = deletion.sync_directories

    def recorded(leaf: Path, top: Path) -> None:
        synced.append((leaf, any(p.read_bytes() == good for p in leaf.glob("*.aside"))))
        real_sync(leaf, top)
    monkeypatch.setattr(deletion, "sync_directories", recorded)
    # Act
    _settle(ctx)
    # Assert: どの内容も失われず、移した後に同期している
    mic = {p.name: p.read_bytes() for p in (rec / "mic").iterdir()}
    assert sorted(mic.values()) == sorted([b"damaged", b"kept earlier", b"kept even earlier", good, good])
    assert (mic["000000.wav"], mic["000000.wav.1.aside"], mic["000001.wav"]) == (b"damaged", b"kept earlier", good)
    assert (rec / "mic", True) in synced
    assert sorted(p.name for p in rec.iterdir()) == ["meeting.json", "mic"]
    assert deletion.generation_of(rec) == generation
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)
    # Act / Assert: 壊れた方は再送で直り、削除すれば残した写しも消える
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    assert _files(ctx) == {}


async def test_set_aside_recording_is_kept_when_it_cannot_be_compared(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """重なった録音を読めず、同じ内容か確かめられなければ、どちらも残して、ほかの録音は戻す。"""
    # Arrange
    generation, good = await _damaged_rewrite_beside_the_set_aside_copy(client, ctx, monkeypatch)

    def unreadable(path: Path) -> str:
        raise OSError(5, "Input/output error", str(path))
    monkeypatch.setattr(deletion, "sha256_file", unreadable)
    # Act
    _settle(ctx)
    # Assert
    mic = recording_dir(ctx, "m-1") / "mic"
    assert sorted(p.read_bytes() for p in mic.iterdir()) == sorted([b"damaged", good, good])
    assert (mic / "000001.wav").is_file()
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


@pytest.mark.parametrize(("kept", "aside", "winner"), [
    ("damaged", "own", "aside"), ("damaged", "other generation", "kept"), ("damaged", "damaged", "kept"), ("own", "own", "kept")])
async def test_set_aside_snapshot_replaces_a_damaged_one(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                         kept: str, aside: str, winner: str) -> None:
    """行き先の控えが壊れていて世代が分からなければ、退けた控えで置き換える（消すと、会議の世代・題名・終了時刻を書いた写しが残らない）。
    退けた控えも読めない・別の世代のものなら置き換えず、行き先の控えが読めれば従来どおり残す。"""
    # Arrange: 録音は 2 件とも退けたまま。1 件目と控えは書き戻された
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    await create_meeting(client)
    healthy = json.loads((rec / "meeting.json").read_text(encoding="utf-8"))
    contents = {"own": json.dumps({**healthy, "title": "set aside"}), "damaged": '{"meetingId": "m-1", "gener',
                "other generation": json.dumps({**healthy, "generation": "0" * 32})}
    snapshots = {"kept": json.dumps(healthy) if kept == "own" else contents[kept], "aside": contents[aside]}
    (rec / "meeting.json").write_text(snapshots["kept"], encoding="utf-8")
    (ctx.settings.recordings_dir / deletion.DELETED_DIR / generation / "meeting.json").write_text(snapshots["aside"], encoding="utf-8")
    # Act
    _settle(ctx)
    # Assert
    assert (rec / "meeting.json").read_text(encoding="utf-8") == snapshots[winner]
    assert deletion.generation_of(rec) == (generation if "own" in (kept, aside) else None)
    assert sorted(p.name for p in rec.iterdir()) == ["meeting.json", "mic"]
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


@pytest.mark.parametrize("commit", [True, False])
async def test_delete_merges_set_aside_recordings_without_reading_them(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                       commit: bool) -> None:
    """もう一度の削除は、残っている分を先に合わせるが、どうせ全部消すので内容を比べない（ここで読むと、書き込みロックを持ったままイベントループが
    止まり、壊れて読めない録音のある会議を消せない）。比べていないので、コミットに失敗したときのために、重なった録音はどちらも残す。"""
    # Arrange
    generation, good = await _damaged_rewrite_beside_the_set_aside_copy(client, ctx, monkeypatch)
    real_delete, read = repo.delete_meeting, []

    def unreadable(path: Path) -> str:
        read.append(path)
        raise OSError(5, "Input/output error", str(path))

    def delete_then_break_the_commit(conn: Any, meeting_id: str) -> None:
        real_delete(conn, meeting_id)
        conn.execute("PRAGMA defer_foreign_keys = ON")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('x','gone','merge_transcript','pending',1,1)")
    # Act
    with monkeypatch.context() as m:
        m.setattr(deletion, "sha256_file", unreadable)
        if not commit:
            m.setattr(repo, "delete_meeting", delete_then_break_the_commit)
        deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert read == []
    if commit:
        assert deleted.status_code == 204
        assert _files(ctx) == {}
        return
    assert deleted.status_code == 500
    mic = recording_dir(ctx, "m-1") / "mic"
    assert sorted(p.read_bytes() for p in mic.iterdir()) == sorted([b"damaged", good, good])


async def test_recordings_are_put_back_under_a_parent_that_does_not_exist_yet(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """戻す先の親ディレクトリが無ければ作る。Phase 3 は録音を利用者ごとの場所（recordings/local/…）へ移すので、移行の前に落ちた削除を戻す時点では、まだ無い。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
    moved = ctx.settings.recordings_dir / "local" / "m-1"
    # Act
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda _m: moved)
    # Assert
    assert (moved / "mic/000001.wav").is_file()
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


def _files(ctx: AppContext) -> dict[str, bytes]:
    """recordings/ の下のすべてのファイルの内容。"""
    root = ctx.settings.recordings_dir
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


async def _older_row_restored_over_a_new_recording(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, leftover: bool,
                                                   freq: float = 880) -> str:
    """2 件の会議を削除し、同じ ID で 3 件の別の録音をした後、DB だけを削除の前の控えに戻した状態を作る。戻り値は前の会議の世代。

    leftover：前の録音は消し終えず、.deleted に残っている（削除のコミットの後、録音を消すところで失敗した）
    freq：後の録音の音の高さ。440 なら、初めの 2 件は前の録音と同じ内容になる（ブラウザが同じ録音を送り直した）
    """
    generation = await _two_chunk_meeting(client)
    backup = sqlite3.connect(":memory:")
    with ctx.db.read() as conn:
        conn.backup(backup)
    with monkeypatch.context() as m:
        if leftover:
            m.setattr(deletion.shutil, "rmtree", _refuse_removal)
        deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    assert deleted.status_code == (500 if leftover else 204)
    await create_meeting(client)
    for seq in range(3):
        assert (await put_chunk(client, "m-1", seq, sine_pcm(1, freq=freq))).status_code == 201
    restored = sqlite3.connect(ctx.db.path)
    backup.backup(restored)
    restored.close()
    backup.close()
    return generation


def _refuse_removal(path: Path) -> None:
    raise PermissionError(13, "in use", str(path))


def _settle(ctx: AppContext) -> None:
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))


@pytest.mark.parametrize("snapshot", [True, False])
async def test_startup_does_not_mix_recordings_of_two_generations(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                  snapshot: bool) -> None:
    """戻す先に、同じ ID で録り直した別の世代の録音があれば、退けた録音を混ぜない。どちらも動かさず、消さない。混ぜると、DB を元に戻しても
    分けられず、重なった番号の退けた録音は失われる。控え（meeting.json）が失われていても、登録済みの録音と違うことで見分ける。"""
    # Arrange
    await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=True)
    if not snapshot:
        (recording_dir(ctx, "m-1") / "meeting.json").unlink()
    before = _files(ctx)
    # Act
    _settle(ctx)
    # Assert
    assert len([name for name in before if name.endswith(".wav")]) == 5
    assert _files(ctx) == before


@contextmanager
def _unlistable(directory: Path) -> Iterator[None]:
    """directory の一覧だけを失敗させる（中のファイルの名前の変更・削除はできる）。"""
    directory.chmod(0o300)
    try:
        yield
    finally:
        if directory.exists():
            directory.chmod(0o700)


# Windows は os.geteuid が無く、chmod で一覧を禁止できない
_needs_permissions = pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                                        reason="chmod で読めなくできない環境（Windows）か、権限に関係なく読める root")


@_needs_permissions
async def test_startup_does_not_mix_recordings_it_cannot_list(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """戻す先の録音の一覧を読めなければ、どの世代のものか確かめられないので、どちらも動かさない。録音が無いとみなすと、別の録音に混ぜ、
    重なった番号の退けた録音を消す。"""
    # Arrange: 戻す先は、控えの失われた別の世代の録音
    await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=True)
    (recording_dir(ctx, "m-1") / "meeting.json").unlink()
    before = _files(ctx)
    # Act
    with _unlistable(recording_dir(ctx, "m-1") / "mic"):
        _settle(ctx)
    # Assert
    assert len([name for name in before if name.endswith(".wav")]) == 5
    assert _files(ctx) == before


@_needs_permissions
async def test_delete_fails_when_the_recordings_cannot_be_listed(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """別の世代の控えがある場所の録音の一覧を読めなければ、この会議の録音が無いとは言えない。残したまま、削除に成功したことにしない。"""
    # Arrange: 録り直した録音は、初めの 2 件がこの会議に登録済みの内容
    generation = await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=False, freq=440)
    before = _files(ctx)
    # Act
    with _unlistable(recording_dir(ctx, "m-1") / "mic"):
        deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 500
    assert (await client.get("/v1/meetings/m-1")).status_code == 200
    assert _files(ctx) == before


async def _meeting_whose_delete_reads_recordings(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, place: str) -> str:
    """削除の前に、録音の場所がこの会議のものかを、録音を読んで確かめる会議。戻り値は会議の世代。"""
    if place == "another-generation":
        return await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=False)
    # 録音は退けたまま。再送が作り直した場所には、控えが無い
    generation = await _two_chunk_meeting(client)
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    return generation


class _StalledReads:
    """deletion の録音の読み取りを、resume まで止める。イベントループの上で読んでもテストが固まらないよう、1 件ごとに上限を付ける。"""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.reading, self.resume = threading.Event(), threading.Event()
        real = deletion.sha256_file

        def stalled(path: Path) -> str:
            self.reading.set()
            self.resume.wait(timeout=1)
            return real(path)
        monkeypatch.setattr(deletion, "sha256_file", stalled)

    async def started(self) -> None:
        async with asyncio.timeout(5):
            while not self.reading.is_set():
                await asyncio.sleep(0)


@pytest.mark.parametrize("place", ["another-generation", "recreated"])
async def test_delete_checks_recordings_without_blocking_other_requests(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                        place: str) -> None:
    """削除の前の照合は録音をすべて読むので、イベントループの外で行う。ループで読むと、その間 API・SSE・lease の延長がすべて止まる。"""
    # Arrange
    generation = await _meeting_whose_delete_reads_recordings(client, ctx, monkeypatch, place)
    reads = _StalledReads(monkeypatch)
    # Act
    deleting = asyncio.create_task(client.delete("/v1/meetings/m-1", headers={"If-Match": generation}))
    await reads.started()
    listed = await client.get("/v1/meetings")
    still_checking = not deleting.done() and ctx.db._lock.locked()
    reads.resume.set()
    deleted = await asyncio.wait_for(deleting, 5)
    # Assert: 照合の間も応答し、書き込みロックは手放さない（Chunk の PUT と入れ替わらない）
    assert still_checking
    assert [m["meetingId"] for m in listed.json()["meetings"]] == ["m-1"]
    assert deleted.status_code == 204
    assert _stored_audio(ctx) == (["000000.wav", "000001.wav", "000002.wav"] if place == "another-generation" else [])


async def test_delete_cancelled_while_checking_recordings_changes_nothing(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の途中で要求が取り消されても、読み終わるまで書き込みロックを持ち、会議の行も録音も変えずに終わる。"""
    # Arrange
    generation = await _meeting_whose_delete_reads_recordings(client, ctx, monkeypatch, "recreated")
    before, reads = _files(ctx), _StalledReads(monkeypatch)
    deleting = asyncio.create_task(client.delete("/v1/meetings/m-1", headers={"If-Match": generation}))
    await reads.started()
    # Act
    for _ in range(3):
        deleting.cancel()
        await asyncio.sleep(0.01)
    still_locked = not deleting.done() and ctx.db._lock.locked()
    reads.resume.set()
    (ended,) = await asyncio.wait_for(asyncio.gather(deleting, return_exceptions=True), 5)
    # Assert
    assert still_locked
    assert isinstance(ended, asyncio.CancelledError)
    assert not ctx.db._lock.locked()
    assert (await client.get("/v1/meetings/m-1")).json()["generation"] == generation
    assert _files(ctx) == before


@pytest.mark.parametrize("snapshot", [True, False])
async def test_ordinary_delete_does_not_read_recordings(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, snapshot: bool) -> None:
    """控えがこの会議のものか、控えが無くても退けた録音が残っていなければ、録音を読まずに消す。読むと、長い会議の削除が遅くなり、壊れて読めない
    録音のある会議を消せなくなる。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    if not snapshot:
        (recording_dir(ctx, "m-1") / "meeting.json").unlink()

    def unreadable(path: Path) -> str:
        raise OSError(5, "Input/output error", str(path))
    monkeypatch.setattr(deletion, "sha256_file", unreadable)
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 204
    assert _stored_audio(ctx) == []


@pytest.mark.parametrize("place", ["another-generation", "recreated"])
async def test_stalled_recording_fails_the_delete_and_releases_the_write_lock(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                              place: str) -> None:
    """照合で読む録音が止まったら（取り外し中の記憶装置など）、1 件ごとの上限で打ち切り、書き込みロックを手放す。止まったままだと、PUT もジョブの記録も
    lease の延長もすべて待つ。誰の録音か分からないので何も消さず、後から読み終わっても使わない。"""
    # Arrange
    generation = await _meeting_whose_delete_reads_recordings(client, ctx, monkeypatch, place)
    before = _files(ctx)
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 0.05, raising=False)
    with monkeypatch.context() as m:
        reads = _StalledReads(m)
        # Act
        deleted = await asyncio.wait_for(client.delete("/v1/meetings/m-1", headers={"If-Match": generation}), 10)
        locked, still_reading = ctx.db._lock.locked(), not reads.resume.is_set()
        reads.resume.set()
    # Assert
    assert deleted.status_code == 500
    assert deleted.json()["code"] == "INTERNAL"
    assert (locked, still_reading) == (False, True)
    await asyncio.sleep(0.05)
    assert (await client.get("/v1/meetings/m-1")).json()["generation"] == generation
    assert _files(ctx) == before
    # Act / Assert: 読めるようになれば、やり直しで消える
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 10.0, raising=False)
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204


async def test_read_limit_applies_to_each_recording_not_to_the_whole_meeting(client: httpx.AsyncClient, ctx: AppContext,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """上限は録音 1 件ごと。全体に付けると、録音の多い長い会議が、どれも読めているのに、いつまでも消せない。"""
    # Arrange: 3 件。1 件ずつは上限に収まり、合わせると超える
    generation = await _meeting_whose_delete_reads_recordings(client, ctx, monkeypatch, "another-generation")
    real = deletion.sha256_file
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 0.6, raising=False)

    def slow(path: Path) -> str:
        time.sleep(0.25)
        return real(path)
    monkeypatch.setattr(deletion, "sha256_file", slow)
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 204


@pytest.mark.parametrize("operation", ["reregister", "finalize"])
async def test_stalled_recording_does_not_hold_the_lock_while_writing_the_snapshot(client: httpx.AsyncClient, ctx: AppContext,
                                                                                   monkeypatch: pytest.MonkeyPatch, operation: str) -> None:
    """控えを書く前の照合も、録音 1 件ごとの上限で打ち切る。誰の録音か確かめられないので控えは書かず、後から読み終わっても書かない。
    登録と確定は成功のまま（失敗を返すと、残りの録音を保存できない）。"""
    # Arrange: 控えが失われた会議
    await _two_chunk_meeting(client)
    snapshot = recording_dir(ctx, "m-1") / "meeting.json"
    snapshot.unlink()
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 0.05, raising=False)
    with monkeypatch.context() as m:
        reads = _StalledReads(m)
        # Act（create_meeting は成功の応答を確かめる）
        if operation == "reregister":
            await create_meeting(client)
        else:
            assert (await finalize(client, "m-1", mic=2)).status_code == 200
        locked = ctx.db._lock.locked()
        reads.resume.set()
    await asyncio.sleep(0.05)
    # Assert
    assert not locked
    assert not snapshot.exists()
    # Act / Assert: 読めるようになれば、登録の再送が書く
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 10.0, raising=False)
    await create_meeting(client)
    assert snapshot.is_file()


async def test_stalled_reads_do_not_pile_up(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """打ち切った読み取りのスレッドは止められない。止まっている間に何度やり直しても、同時に読むのは 2 件まで。"""
    # Arrange
    generation = await _meeting_whose_delete_reads_recordings(client, ctx, monkeypatch, "another-generation")
    resume, started = threading.Event(), []
    monkeypatch.setattr(deletion, "AUDIO_READ_TIMEOUT_S", 0.05, raising=False)

    def stalled(path: Path) -> str:
        started.append(path)
        resume.wait(timeout=5)
        return ""
    monkeypatch.setattr(deletion, "sha256_file", stalled)
    # Act
    try:
        statuses = [(await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code for _ in range(4)]
    finally:
        resume.set()
    # Assert
    assert statuses == [500] * 4
    assert len(started) == 2


@pytest.mark.parametrize("leftover", [True, False])
async def test_registering_again_does_not_claim_a_recording_of_another_generation(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  monkeypatch: pytest.MonkeyPatch, leftover: bool) -> None:
    """控えが失われた別の世代の録音に、会議の登録の再送が今の行の世代を書かない。書くと、次の起動で同じ世代の録音とみなして合わせ、重なった番号の
    退けた録音を消す。"""
    # Arrange: 古い DB から戻った会議。録り直した別の録音の控えは失われている
    await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover)
    (recording_dir(ctx, "m-1") / "meeting.json").unlink()
    before = _files(ctx)
    # Act: ブラウザは、残りを送る前に登録からやり直す。その後に起動し直す
    await create_meeting(client)
    _settle(ctx)
    # Assert
    assert _files(ctx) == before


@pytest.mark.parametrize("snapshot", [True, False])
async def test_finalize_does_not_claim_a_recording_of_another_generation(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                         snapshot: bool) -> None:
    """確定の再送も、別の世代の録音の控えを、今の行の世代で書き直さない。登録済みの録音は内容がそろっているので、確定は成功させる（失敗を返すと、
    ブラウザは何度やり直しても確定できない）。"""
    # Arrange: 録り直した録音は、初めの 2 件が前と同じ内容で、3 件目は行に無い
    await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=True, freq=440)
    if not snapshot:
        (recording_dir(ctx, "m-1") / "meeting.json").unlink()
    before = _files(ctx)
    # Act
    finalized = await finalize(client, "m-1", mic=2)
    _settle(ctx)
    # Assert
    assert finalized.status_code == 200
    assert _files(ctx) == before


async def test_recreated_meeting_does_not_claim_the_recording_kept_by_the_delete(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """戻った古い会議を削除すると、録り直した録音はその場所に残る。その後に同じ ID で登録された会議も、その録音を自分のものとして控えを書かない。"""
    # Arrange
    generation = await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=False)
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    before = _files(ctx)
    # Act
    await create_meeting(client)
    # Assert
    assert len([name for name in before if name.endswith(".wav")]) == 3
    assert _files(ctx) == before


async def test_snapshot_follows_the_row_once_every_recording_there_is_registered(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """DB の行だけが失われ、ブラウザが登録からやり直して同じ録音をすべて送り直したら、控えも新しい行の世代になる。前の世代のまま残すと、その会議の
    録音が、いつまでも別の世代のものとみなされる。"""
    # Arrange
    older = await _two_chunk_meeting(client)
    async with ctx.db.write() as conn:
        repo.delete_meeting(conn, "m-1")
    # Act
    newer = await _two_chunk_meeting(client)
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    # Assert
    assert newer != older
    assert deletion.generation_of(recording_dir(ctx, "m-1")) == newer


async def test_finalize_records_the_end_time_while_recordings_are_set_aside(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """同じ会議の録音だと確かめられれば、退けたままの録音があっても、確定時の控えを書く。書かないと、次の起動で戻るのは終了時刻の無い控えで、
    DB を失った後の復旧が、確定した会議を録音中に戻す。"""
    # Arrange: 録音を退けたまま、2 件とも送り直した
    generation = await _two_chunk_meeting(client)
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    for seq in range(2):
        assert (await put_chunk(client, "m-1", seq, sine_pcm(1))).status_code == 200
    # Act
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    _settle(ctx)
    # Assert
    snapshot = json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))
    assert (snapshot["generation"], snapshot["endedAtEpochMs"] is not None) == (generation, True)
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


async def test_meeting_with_a_lost_snapshot_and_a_broken_recording_can_still_be_repaired(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """控えが失われ、録音も壊れている会議でも、登録の再送は成功する。ブラウザは Chunk を送る前に必ず登録するので、ここで失敗を返すと、壊れた録音を
    書き戻せない。書き戻して確定すれば、控えも戻る。"""
    # Arrange: 壊れた録音は、別の録音と見分けられない
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    (rec / "meeting.json").unlink()
    (rec / "mic/000000.wav").write_bytes(b"broken")
    # Act / Assert
    await create_meeting(client)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    assert deletion.generation_of(rec) == generation


async def test_registering_again_keeps_the_snapshot_that_was_set_aside(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """同じ会議の録音が退けたままの間に登録を再送しても成功し、次の起動で録音も控えも元の場所に戻る。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    # Act
    await create_meeting(client)
    _settle(ctx)
    # Assert
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    assert deletion.generation_of(recording_dir(ctx, "m-1")) == generation
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


@pytest.mark.parametrize("leftover", [True, False])
async def test_deleting_a_restored_meeting_keeps_the_newer_recording(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                     leftover: bool) -> None:
    """古い DB から戻った会議を削除しても、消すのはその会議の録音だけ。同じ場所にある、録り直した別の世代の録音は残す（画面にも出ていない）。"""
    # Arrange
    generation = await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover)
    newer = {name: data for name, data in _files(ctx).items() if not name.startswith(deletion.DELETED_DIR)}
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404
    assert _files(ctx) == newer


@pytest.mark.parametrize(("unregistered", "status"), [(False, 204), (True, 500)])
async def test_delete_never_reports_success_while_its_own_audio_remains(client: httpx.AsyncClient, ctx: AppContext, unregistered: bool, status: int) -> None:
    """控えの世代が違っていても、この会議に登録済みの録音がそこにあるなら、残したまま 204 を返さない（削除した会議の録音は必ず消える。DL-01）。
    すべて登録済みなら消し、登録していない録音も混ざっていれば、失敗にして何も消さない。"""
    # Arrange: 控えの世代だけが行と食い違う（世代の列が無い控えに DB を戻し、移行で振り直したなど）
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    snapshot = json.loads((rec / "meeting.json").read_text(encoding="utf-8"))
    (rec / "meeting.json").write_text(json.dumps({**snapshot, "generation": "0" * 32}), encoding="utf-8")
    if unregistered:
        (rec / "mic/000002.wav").write_bytes(b"another recording")
    before = _files(ctx)
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == status
    assert _files(ctx) == (before if unregistered else {})


async def test_recordings_are_matched_by_number_not_by_file_name(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """登録済みの録音との照合は、連番を数として比べる。Phase 3 の rebuild は mic/0.wav も連番 0 として登録するので、名前の桁数で比べると、
    同じ内容でも別の録音とみなして、削除も復旧も断る。"""
    # Arrange: 桁数の違う名前で登録された録音。控えの世代は行と食い違う
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    (rec / "mic/000000.wav").rename(rec / "mic/0.wav")
    async with ctx.db.write() as conn:
        conn.execute("UPDATE audio_chunks SET local_path = 'recordings/m-1/mic/0.wav' WHERE sequence_no = 0")
    snapshot = json.loads((rec / "meeting.json").read_text(encoding="utf-8"))
    (rec / "meeting.json").write_text(json.dumps({**snapshot, "generation": "0" * 32}), encoding="utf-8")
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 204
    assert _files(ctx) == {}


async def test_delete_fails_when_it_cannot_tell_whose_recording_is_there(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """控えが失われ、どの世代の録音か決められなければ、削除を失敗にして何も消さない。"""
    # Arrange
    generation = await _older_row_restored_over_a_new_recording(client, ctx, monkeypatch, leftover=True)
    (recording_dir(ctx, "m-1") / "meeting.json").unlink()
    before = _files(ctx)
    # Act
    deleted = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert deleted.status_code == 500
    assert (await client.get("/v1/meetings/m-1")).status_code == 200
    assert _files(ctx) == before


async def test_recordings_are_put_back_next_to_a_chunk_recorded_meanwhile(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """退けたまま戻せなかった間に届いた新しい Chunk だけがディレクトリにあっても、会議の行に登録済みの内容なら同じ会議の録音とみなして戻す。
    録音でないファイル（macOS の .DS_Store、書きかけの .part）は、判断に使わない。"""
    # Arrange: 録音は .deleted に退けたまま。控えの無いディレクトリに、3 件目だけが届く
    generation = await _two_chunk_meeting(client)
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 2, sine_pcm(1))).status_code == 201
    for name in (".DS_Store", "000003.wav.x1.part"):
        (recording_dir(ctx, "m-1") / "mic" / name).write_bytes(b"x")
    # Act
    _settle(ctx)
    # Assert
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav", "000002.wav"]
    assert not deletion.is_set_aside(ctx.settings.recordings_dir, generation)
    assert (recording_dir(ctx, "m-1") / "meeting.json").is_file()


_OTHER = "0" * 32
_UUID = "00000000-0000-4000-8000-000000000000"


@pytest.mark.parametrize(("content", "expected"), [
    (f'{{"meetingId": "m-1", "generation": "{_UUID}"}}', _UUID),
    (f'{{"meetingId": "m-1", "generation": "{_OTHER}"}}', _OTHER),
    ('{"meetingId": "m-1"}', None),                                            # Phase 1 が書いた控え
    (f'{{"meetingId": "m-2", "generation": "{_OTHER}"}}', None),               # 手で写した、別の会議の控え
    ('{"meetingId": "m-1", "generation": "../m-2"}', None),                    # サーバーが振る形でない（後でパスになる）
    ('{"meetingId": "m-1", "generation": 1}', None),
    ("[]", None), ("{", None), ("[" * 100_000, None), (None, None),
], ids=["created", "migrated", "phase1", "copied", "path", "number", "array", "broken", "nested", "missing"])
def test_generation_is_read_only_from_a_well_formed_snapshot(tmp_path: Path, content: str | None, expected: str | None) -> None:
    """録音の世代は、控えに決まった形で書いてあるときだけ使う。控えは手で編集・破損しうるので、それ以外は「分からない」にする。"""
    # Arrange
    directory = tmp_path / "m-1"
    directory.mkdir()
    if content is not None:
        (directory / "meeting.json").write_text(content, encoding="utf-8")
    # Act / Assert
    assert deletion.generation_of(directory) == expected


async def test_snapshot_records_the_generation_of_the_meeting(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """会議の控えには、作成時も確定時も、行と同じ世代を書く。書かないと、DB を戻した後に、どの世代の録音かが分からない。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    # Act / Assert
    assert deletion.generation_of(recording_dir(ctx, "m-1")) == generation
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    assert deletion.generation_of(recording_dir(ctx, "m-1")) == generation


async def test_startup_continues_when_set_aside_recordings_cannot_be_listed(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                            caplog: pytest.LogCaptureFixture) -> None:
    """退けた録音の一覧を読めなくても（権限など）、起動を止めず、消さずに記録して次の起動に回す。削除の要求では、読めないことを「無い」とみなさない。"""
    # Arrange: 会議の行は消えていて、録音だけが退けたまま
    generation = await _two_chunk_meeting(client)
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        repo.delete_meeting(conn, "m-1")
    real_iterdir = Path.iterdir

    def unreadable(path: Path) -> Any:
        if path.name == deletion.DELETED_DIR:
            raise PermissionError(13, "Permission denied", str(path))
        return real_iterdir(path)

    def settle() -> None:
        with ctx.db.read() as conn:
            deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Act
    with monkeypatch.context() as m:
        m.setattr(Path, "iterdir", unreadable)
        settle()
        resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    assert any(r.exc_info for r in caplog.records)
    assert resent.status_code == 500
    settle()
    assert _stored_audio(ctx) == []


async def test_delete_refuses_a_linked_recordings_directory(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path) -> None:
    """会議の録音のディレクトリがリンクなら、会議を残して断る。rmtree はリンクを消さないので、行だけを消すと録音が残り続ける。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    rec, elsewhere = recording_dir(ctx, "m-1"), tmp_path / "elsewhere"
    rec.rename(elsewhere)
    _link_directory(rec, elsewhere)
    # Act
    r = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert r.status_code == 500 and (await client.get("/v1/meetings/m-1")).status_code == 200
    assert len(list(elsewhere.rglob("*.wav"))) == 2 and rec.is_symlink()


async def test_delete_of_a_meeting_without_recordings_succeeds(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音のディレクトリが既に無ければ、消せたものとして扱う。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    shutil.rmtree(recording_dir(ctx, "m-1"))
    # Act / Assert
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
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
        _link_directory(shared, rec)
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
        _link_directory(shared, rec)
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


async def test_notes_of_a_deleted_meeting_do_not_expose_the_next_revision(client: httpx.AsyncClient) -> None:
    """会議が無ければ、ノートの読み取りも 404。控えた番号を返すと、消した会議の画面がそれを自分の revision とみなし、同じ ID で作り直した会議の
    最初のノートとして保存できてしまう。"""
    # Arrange / Act
    await create_meeting(client)
    assert (await delete_meeting(client, "m-1")).status_code == 204
    gone, unknown = await client.get("/v1/meetings/m-1/notes"), await client.get("/v1/meetings/unknown/notes")
    # Assert: 作り直した会議には、控えた番号を従来どおり返す
    assert [(r.status_code, r.json()["code"]) for r in (gone, unknown)] == [(404, "NOT_FOUND")] * 2
    await create_meeting(client)
    assert (await client.get("/v1/meetings/m-1/notes")).json()["revision"] == 1


@pytest.mark.parametrize("value", [2**63, -(2**63) - 1, 10**30])
async def test_numbers_beyond_the_database_integers_are_rejected(client: httpx.AsyncClient, value: int) -> None:
    """SQLite の整数（64 ビット）に収まらない番号は 422。そのまま渡すと OverflowError で 500 になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    responses = [await client.get("/v1/meetings/m-1/summary", params={"version": value}),
                 await client.post(f"/v1/meetings/m-1/chunks/mic/{value}/transcribe"),
                 await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [], "lastAppliedSummaryVersion": value}, headers={"If-Match": "0"})]
    # Assert
    assert [(r.status_code, r.json()["code"]) for r in responses] == [(422, "VALIDATION")] * 3
    # 収まる番号は、無ければ従来どおり 404
    assert (await client.get("/v1/meetings/m-1/summary", params={"version": 2**63 - 1})).status_code == 404
    assert (await client.get("/v1/meetings/m-1/summary")).status_code == 404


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
