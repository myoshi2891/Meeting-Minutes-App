# tests/test_jobs.py
from __future__ import annotations

import asyncio
import base64
import json
import logging
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.config import MAX_CONCURRENT_STT_LIMIT, Settings
from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job, JobType
from minutes_local.hw.tiers import SttCandidate
from minutes_local.jobs import handlers, pipeline, sweeper
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.retry import JobError, JobTimeoutError, OOMError, ReadSlotBusyError, decide, InvalidAudioError, ModelMissingError, normalize_exception
from minutes_local.jobs.runner import JobRunner
from minutes_local.jobs.sweeper import resume_finalized, sweep_once
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.provider import STTRequest, STTSegment
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, delete_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def _seed(client: httpx.AsyncClient, n: int = 2) -> None:
    await create_meeting(client)
    for seq in range(n):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    assert (await finalize(client, "m-1", mic=n)).status_code == 200


async def test_lease_is_exclusive(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await _seed(client, 1)
    now = now_ms()
    async with ctx.db.write() as conn:
        a = repo.lease_job(conn, "w1", ["vad_chunk"], now)
        b = repo.lease_job(conn, "w1", ["vad_chunk"], now)
    assert a is not None and a.status == "leased" and a.attempts == 1
    assert b is None


async def test_sweeper_recovers_expired_lease_and_ignores_stale_owner(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "dead-worker", ["vad_chunk"], now_ms() - 600_000, lease_ms=1)
    assert job is not None
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        assert repo.get_job(conn, job.id).status == "pending"
        # 旧ワーカーの完了報告は無視される（基本設計 §9.3）
        assert repo.finish_job(conn, job.id, "dead-worker", job.attempts, "completed") is False
        assert repo.get_job(conn, job.id).status == "pending"


async def test_resume_finalized_creates_vad_jobs_for_meetings_finalized_before_migration(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: Phase 1 のサーバーで確定した会議（finalized でジョブなし）と、Chunk のない確定済み会議を再現する
    await create_meeting(client, "m-1")
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    await create_meeting(client, "m-empty")
    # ファイルが壊れた確定済み会議は始めない（失敗する vad ジョブで止めず、直れば次の起動で拾う）
    await create_meeting(client, "m-broken")
    await put_chunk(client, "m-broken", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized' WHERE id IN ('m-1', 'm-empty', 'm-broken')")
        broken = repo.list_chunks(conn, "m-broken")[0]
    broken_path = ctx.settings.data_dir / broken.local_path
    original = broken_path.read_bytes()
    broken_path.write_bytes(original[:-2] + b"\x01\x00")
    # Act
    resumed = await resume_finalized(ctx.db, ctx.settings.data_dir)
    # Assert: vad_chunk が Chunk ごとに 1 つでき、パイプラインが始まる。Chunk のない会議は merge まで進む
    assert resumed == 2
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "transcribing"
        assert sorted(j.job_type for j in repo.list_jobs(conn, "m-1")) == ["vad_chunk", "vad_chunk"]
        assert [j.job_type for j in repo.list_jobs(conn, "m-empty")] == ["merge_transcript"]
        assert repo.get_meeting(conn, "m-broken").status == "finalized"
        assert repo.list_jobs(conn, "m-broken") == []
    # 2 回目の起動では拾わず、ジョブも増えない（finalize の冪等性と同じ）。直した会議は拾う
    assert await resume_finalized(ctx.db, ctx.settings.data_dir) == 0
    broken_path.write_bytes(original)
    assert await resume_finalized(ctx.db, ctx.settings.data_dir) == 1
    with ctx.db.read() as conn:
        assert len(repo.list_jobs(conn, "m-1")) == 2


async def test_resume_finalized_skips_meeting_when_file_check_raises(client: httpx.AsyncClient, ctx: AppContext,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 確定済みの会議のファイルを読むと OSError（権限など）になる
    await create_meeting(client, "m-1")
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized' WHERE id = 'm-1'")

    def denied(_path: object) -> str:
        raise PermissionError("denied")

    monkeypatch.setattr("minutes_local.jobs.pipeline.sha256_file", denied)
    # Act: 例外で起動を止めない
    resumed = await resume_finalized(ctx.db, ctx.settings.data_dir)
    # Assert: 欠損として扱い、finalized のまま残す
    assert resumed == 0
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "finalized"
        assert repo.list_jobs(conn, "m-1") == []


async def test_resume_finalized_checks_files_off_the_event_loop_and_skips_stalled_reads(client: httpx.AsyncClient, ctx: AppContext,
                                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """起動時の照合は、イベントループの外のデーモンのスレッドで読み、止まった読み取りは打ち切ってその会議だけを残す。

    ループで読むと、止まった記憶装置（取り外し中など）でサーバーがいつまでも起動しない。枠はジョブの読み取りと分ける（止まった照合が VAD・STT を止めない）
    """
    # Arrange: 確定済みの会議 2 つ。先の会議の録音は、読み取りが止まる
    for mid in ("m-1", "m-2"):
        await create_meeting(client, mid)
        for seq in range(2):
            await put_chunk(client, mid, seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized'")
    release = threading.Event()
    readers: list[threading.Thread] = []
    stalled: list[str] = []
    real_sha256 = pipeline.sha256_file

    def sha256_or_stall(path: Path) -> str:
        readers.append(threading.current_thread())
        if "m-2" in path.parts:
            return real_sha256(path)
        stalled.append(path.parts[-3])
        release.wait(5)
        raise OSError("stalled read")
    monkeypatch.setattr(pipeline, "sha256_file", sha256_or_stall)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.3)
    monkeypatch.setattr(sweeper, "_resume_read_slots", threading.BoundedSemaphore(sweeper.RESUME_READ_MAX_WORKERS))
    job_slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(handlers, "_read_slots", job_slots)
    try:
        # Act
        resumed = await asyncio.wait_for(resume_finalized(ctx.db, ctx.settings.data_dir), 10)
        # Assert: 止まった会議は 1 件目で打ち切り、残りの Chunk を読み始めない。無事な会議は進める
        assert resumed == 1 and stalled == ["m-1"]
        assert all(t is not threading.main_thread() and t.daemon for t in readers)
        assert job_slots.acquire(blocking=False)      # ジョブの読み取りの枠は使っていない
        with ctx.db.read() as conn:
            assert [repo.get_meeting(conn, m).status for m in ("m-1", "m-2")] == ["finalized", "transcribing"]
            # 無事かどうか分からないだけなので、欠損とは記録しない
            assert all(c.save_status != "missing" for c in repo.list_chunks(conn, "m-1"))
    finally:
        release.set()


async def test_resume_finalized_stops_starting_reads_when_its_slots_are_stalled(client: httpx.AsyncClient, ctx: AppContext,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """止まった読み取りが枠を埋めたら、残りの会議は読み始めずに次の起動へ回す（会議の数だけスレッドと待ち時間を増やさない）。"""
    # Arrange: 枠は 1 つ。どの会議の録音も読み取りが止まる
    for mid in ("m-1", "m-2", "m-3"):
        await create_meeting(client, mid)
        await put_chunk(client, mid, 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized'")
    release = threading.Event()
    started: list[bool] = []

    def stall(_path: Path) -> str:
        started.append(True)
        release.wait(5)
        raise OSError("stalled read")
    monkeypatch.setattr(pipeline, "sha256_file", stall)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05)
    monkeypatch.setattr(sweeper, "_resume_read_slots", threading.BoundedSemaphore(1), raising=False)
    try:
        # Act
        resumed = await asyncio.wait_for(resume_finalized(ctx.db, ctx.settings.data_dir), 10)
    finally:
        release.set()
    # Assert
    assert (resumed, started) == (0, [True])
    with ctx.db.read() as conn:
        skipped = conn.execute("SELECT amount FROM usage_metrics WHERE metric = 'resume_finalized_skipped'").fetchall()
        assert [r[0] for r in skipped] == [3]


async def test_recreated_job_gets_a_larger_creation_seq(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """作り直したジョブの番号（creation_seq）は、消した前のジョブより必ず大きい。一番新しい行を消しても番号を使い回さない。
    画面は、これで作り直したジョブと入れ替える（時刻では、時計が戻ると前のジョブを新しいとみなす）。"""
    # Arrange
    await create_meeting(client)
    seqs: list[int] = []
    # Act: 会議で唯一の（一番新しい）merge を消して作り直す
    for _ in range(3):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET status = 'completed'")
            repo.delete_finished_job(conn, "m-1", "merge_transcript")
            job = repo.get_job(conn, repo.insert_job(conn, "m-1", "merge_transcript") or "")
        assert job is not None
        seqs.append(job.creation_seq)
    # Assert: 一覧（GET /jobs）とイベント（model_dump）のどちらにも載る
    assert seqs == sorted(set(seqs))
    assert (await client.get("/v1/meetings/m-1/jobs")).json()["jobs"][0]["creationSeq"] == seqs[-1]
    assert job.model_dump()["creation_seq"] == seqs[-1]


def test_retry_decisions() -> None:
    now = 1_000_000
    d = decide(OOMError("cuda out of memory"), attempts=1, max_attempts=5, now=now)
    assert d.next_status == "retrying" and d.consume_attempt and d.next_run_at > now
    d = decide(OOMError("x"), attempts=5, max_attempts=5, now=now)
    assert d.next_status == "failed"
    d = decide(InvalidAudioError("bad"), attempts=1, max_attempts=5, now=now)
    assert d.next_status == "failed"
    d = decide(ModelMissingError("none"), attempts=99, max_attempts=5, now=now)
    assert d.next_status == "retrying" and not d.consume_attempt and d.next_run_at == now + 300_000
    assert normalize_exception(RuntimeError("CUDA error: out of memory")).error_class == "OOM"
    assert normalize_exception(ValueError("boom")).error_class == "INTERNAL"


@pytest.mark.parametrize(("device", "expected_s"), [("cpu", 1800.0), ("cuda", 300.0)])
async def test_stt_timeout_follows_device_not_tier(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                   device: str, expected_s: float) -> None:
    """時間切れの係数は STTRequest.device で選ぶ。Apple Silicon は区分が gpu_* でも CPU で走る（§9）。"""
    # Arrange: 区分は gpu_medium。30 秒の Chunk（係数は CPU 60・GPU 10）
    await _seed(client, 1)
    ctx.models.tier = "gpu_medium"
    ctx.models.stt = SttCandidate("small", "int8", 0, device)
    seen: list[tuple[str, float]] = []
    original = ctx.stt.transcribe

    async def record(req: STTRequest, timeout_s: float) -> Any:
        seen.append((req.device, timeout_s))
        return await original(req, timeout_s)

    monkeypatch.setattr(ctx.stt, "transcribe", record)
    # Act
    await JobRunner(ctx, handlers.HANDLERS).run_until_idle()
    # Assert
    assert seen == [(device, expected_s)]


async def test_oom_downgrades_model_per_meeting(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    await _seed(client, 2)
    stt_provider.fail_first = OOMError("CUDA out of memory")
    runner = JobRunner(ctx, {**__import__("minutes_local.jobs.handlers", fromlist=["HANDLERS"]).HANDLERS})
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        jobs = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert m.stt_model_used == "base"                         # small → base（会議単位）
    statuses = sorted(j.status for j in jobs)
    assert "retrying" in statuses                              # OOM した方は backoff 待ち
    assert all(j.model_name == "base" for j in jobs if j.status in ("pending", "retrying"))
    # backoff を待たずに再実行
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE meeting_id = 'm-1'")
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    assert all(c.model_name == "base" for c in stt_provider.calls[1:])


_TRANSITIONS: dict[str, tuple[str, Callable[[Any, Job], object]]] = {
    "lease": ("pending", lambda c, j: repo.lease_job(c, "w", ["transcribe_chunk"], now_ms())),
    "heartbeat": ("processing", lambda c, j: repo.heartbeat_job(c, j.id, "w", now_ms())),
    "mark_processing": ("leased", lambda c, j: repo.mark_processing(c, j.id, "w", None)),
    "finish": ("processing", lambda c, j: repo.finish_job(c, j.id, "w", 1, "completed")),
    "committed": ("processing", lambda c, j: repo.mark_job_committed(c, j.id, "w", 1)),
    "unreadable": ("processing", lambda c, j: repo.mark_job_unreadable(c, j.id, "w", 1, "missing")),
    "requeue": ("processing", lambda c, j: repo.requeue_job(c, j.id, "w", 1)),
    "sweep": ("processing", lambda c, j: repo.sweep_expired(c, now_ms())),
    "exhausted": ("processing", lambda c, j: repo.fail_exhausted_expired(c, now_ms())),
    "retry": ("failed", lambda c, j: repo.retry_job(c, j.id)),
    "rerun": ("completed", lambda c, j: repo.reset_job_for_rerun(c, "m", "transcribe_chunk")),
    "exclude": ("failed", lambda c, j: pipeline.exclude_failed(c, "m")),
    "smaller_model": ("failed", lambda c, j: pipeline.retry_on_smaller_model(c, j, "small", 0)),
}


@pytest.mark.parametrize("name", list(_TRANSITIONS))
async def test_every_job_transition_advances_updated_at_when_the_clock_goes_back(ctx: AppContext, name: str) -> None:
    """時計が戻っても、ジョブの updated_at は遷移のたびに進む。戻ると、画面が後の状態を古い行とみなして捨て、前の状態のまま止まる。"""
    # Arrange: 前の遷移は、時計が 1 時間進んでいたときに書かれた
    status, transition = _TRANSITIONS[name]
    before = now_ms() + 3_600_000
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                     "VALUES ('m','t','transcribing',0,16000,1,'base',1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,attempts,max_attempts,lease_owner,lease_until,created_at,updated_at) "
                     "VALUES ('j','m','transcribe_chunk',?,1,1,'w',1,1,?)", (status, before))
        # Act
        transition(conn, repo.get_job(conn, "j"))
        # Assert
        assert repo.get_job(conn, "j").updated_at == before + 1


async def test_allowed_types_excludes_summary_while_stt_running(ctx: AppContext) -> None:
    runner = JobRunner(ctx, {})
    ctx.models.allow_concurrent_stt_and_llm = False
    assert "synthesize_minutes" in runner.allowed_types()
    async with ctx.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','transcribing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('j','m','transcribe_chunk','processing',100,?,?)", (t, t))
    assert "synthesize_minutes" not in runner.allowed_types()


@pytest.mark.parametrize("status", ["leased", "processing"])
async def test_allowed_types_excludes_stt_while_summary_running(ctx: AppContext, status: str) -> None:
    """重ねない設定では、要約の実行中に STT も始めない。片方向だけだと、要約の途中で始まった STT が同じ GPU に載る。"""
    # Arrange
    runner = JobRunner(ctx, {})
    ctx.models.allow_concurrent_stt_and_llm = False
    assert "transcribe_chunk" in runner.allowed_types()
    # Act
    async with ctx.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','summarizing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('j','m','synthesize_minutes',?,300,?,?)", (status, t, t))
    # Assert: 録音中の会議の vad と、GPU を使わない merge は止めない。重ねてよい設定なら従来どおり
    types = runner.allowed_types()
    assert "transcribe_chunk" not in types and {"vad_chunk", "merge_transcript"} <= set(types)
    ctx.models.allow_concurrent_stt_and_llm = True
    assert "transcribe_chunk" in runner.allowed_types()


@pytest.mark.parametrize("fails", [False, True], ids=["completes", "fails"])
@pytest.mark.parametrize("vanished_by", ["rerun", "delete", "lease-expired"])
@pytest.mark.parametrize(("running", "blocked"), [("synthesize_minutes", "transcribe_chunk"), ("transcribe_chunk", "synthesize_minutes")])
async def test_exclusion_holds_until_the_handler_ends_even_if_its_row_vanishes(client: httpx.AsyncClient, ctx: AppContext, running: JobType, blocked: str,
                                                                              vanished_by: str, fails: bool) -> None:
    """実行中のジョブの行が消えても（STT の再実行・会議の削除・lease 切れの回収）、推論は止まらない。ハンドラが抜けるまで STT と要約を重ねない。"""
    # Arrange: 重ねない設定で、片方のハンドラが推論の途中
    ctx.models.allow_concurrent_stt_and_llm = False
    await create_meeting(client)
    async with ctx.db.write() as conn:
        repo.set_meeting_status(conn, "m-1", "transcribed")
        repo.insert_job(conn, "m-1", running)
    started, release = asyncio.Event(), asyncio.Event()

    async def infer(_ctx: AppContext, _job: Job) -> str | None:
        started.set()
        await release.wait()
        if fails:
            raise JobError("inference failed")
        return None
    other = JobRunner(ctx, {}, 1)
    task = asyncio.create_task(JobRunner(ctx, {running: infer}, 0).run_once())
    try:
        await asyncio.wait_for(started.wait(), 10)
        # Act
        if vanished_by == "rerun":
            assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
        elif vanished_by == "delete":
            assert (await delete_meeting(client, "m-1")).status_code == 204
        else:
            async with ctx.db.write() as conn:
                conn.execute("UPDATE processing_jobs SET lease_until = 0")
            assert await sweep_once(ctx.db, ctx.events) == 1
        # Assert: 行からは走っていないように見えても、もう片方は始めない
        with ctx.db.read() as conn:
            assert repo.count_jobs(conn, None, running, ["leased", "processing"]) == 0
        assert blocked not in other.allowed_types()
    finally:
        release.set()
        await asyncio.wait_for(task, 10)
    # Assert: ハンドラが抜ければ始められる
    assert blocked in other.allowed_types()


@pytest.mark.parametrize("with_model", [True, False], ids=["server-vad", "browser-vad"])
async def test_vad_publishes_the_transcribe_job_it_creates(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                           with_model: bool) -> None:
    """VAD が作った transcribe ジョブは、コミットの後に pending で流す。流さないと、lease されるまで画面のジョブ一覧に出ない。"""
    # Arrange: vad ジョブだけを実行する。流した時点の行は、コミットした内容だけが見える読み取りの接続で読む
    await _seed(client, 1)
    if not with_model:
        ctx.vad = None
    runner = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    pending: list[str] = []

    def record(_meeting_id: str, event: dict[str, Any]) -> None:
        if event["type"] == "job" and event["job"]["job_type"] == "transcribe_chunk" and event["job"]["status"] == "pending":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]) is not None
            pending.append(event["job"]["id"])
    monkeypatch.setattr(ctx.events, "publish", record)
    # Act
    assert await runner.run_once()
    # Assert
    with ctx.db.read() as conn:
        created = [j.id for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert len(created) == 1 and pending == created


async def test_schema_failure_is_regenerated_only_once(client: httpx.AsyncClient, ctx: AppContext, llm_provider: FakeSummaryProvider) -> None:
    """スキーマ不一致の再生成は 1 回だけ（基本設計 §9.4）。要約の合成が作り直した後に、ジョブの再試行がもう一度 2 回生成しない。"""
    # Arrange
    await _seed(client, 1)
    llm_provider._responses = ["{broken"] * 10
    runner = JobRunner(ctx, handlers.HANDLERS)
    # Act: backoff を待たずに再実行の機会も与える
    for _ in range(3):
        await runner.run_until_idle()
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    # Assert
    assert len(llm_provider.requests) == 2
    with ctx.db.read() as conn:
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]
        assert (job.status, job.error_class) == ("failed", "SCHEMA_VALIDATION")
        assert repo.get_meeting(conn, "m-1").status == "failed"


async def test_runner_loop_survives_failed_iteration(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """1 回の失敗（DB のロック・ディスク満杯）で常駐ループが終わらない。終わると、以後のジョブが 1 件も動かない。"""
    # Arrange: 1 回目の run_once だけ失敗させる
    runner = JobRunner(ctx, {})
    calls = 0

    async def flaky() -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database or disk is full")
        runner.stop()
        return False

    monkeypatch.setattr(runner, "run_once", flaky)
    # Act
    await asyncio.wait_for(runner.run_forever(idle_sleep_s=0.01), timeout=5)
    # Assert: 失敗の後も次の周回が回った
    assert calls == 2


async def test_heartbeat_keeps_renewing_after_a_failed_renewal(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """lease の延長が 1 回失敗しても（DB のロック・ディスク満杯）次の周で延長する。終わると、走っているジョブの lease が切れて二重に実行される。"""
    # Arrange: 1 回目の延長だけ失敗させる
    monkeypatch.setattr("minutes_local.jobs.runner.HEARTBEAT_INTERVAL_S", 0.01)
    renewed = asyncio.Event()
    calls = 0

    def flaky(*_args: object) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database is locked")
        renewed.set()
        return True

    monkeypatch.setattr(repo, "heartbeat_job", flaky)
    # Act
    beating = asyncio.create_task(JobRunner(ctx, {})._heartbeat("j"))
    await asyncio.wait_for(renewed.wait(), timeout=2)
    # Assert: 失敗の後も延長した。取り消しは握りつぶさず、取り消されたタスクとして終わる
    beating.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(beating, timeout=2)
    assert calls >= 2 and beating.cancelled()


async def test_sweeper_loop_survives_failed_iteration(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """回収ループも 1 回の失敗で終わらない。終わると、落ちたワーカーの lease が期限切れのまま回収されない。"""
    # Arrange
    stop = asyncio.Event()
    calls = 0

    async def flaky(_db: object, _events: object) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database is locked")
        stop.set()
        return 0

    monkeypatch.setattr(sweeper, "sweep_once", flaky)
    # Act
    await asyncio.wait_for(sweeper.run_forever(ctx.db, ctx.events, stop, interval_s=0.01), timeout=5)
    # Assert
    assert calls == 2


async def test_sweeper_fails_job_whose_lease_keeps_expiring(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """実行するたびにワーカーごと落ちるジョブは、試行回数を使い切ったら failed にする（再起動のたびに永久に実行しない）。"""
    # Arrange: VAD まで進め、transcribe ジョブを待機にする
    await _seed(client, 1)
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once() is True
    # Act: lease しては結果を報告せずに落ちる、を max_attempts 回くり返す
    job_id = ""
    for attempt in range(1, 6):
        async with ctx.db.write() as conn:
            job = repo.lease_job(conn, "w-dead", ["transcribe_chunk"], now_ms())
            assert job is not None and job.attempts == attempt and job.max_attempts == 5
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
            job_id = job.id
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 6 回目は lease できず、Chunk は failed（利用者が再試行か除外を選ぶ。§12）
    async with ctx.db.write() as conn:
        assert repo.lease_job(conn, "w-new", ["transcribe_chunk"], now_ms()) is None
        failed = repo.get_job(conn, job_id)
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert failed is not None and (failed.status, failed.error_class) == ("failed", "INTERNAL")
    assert chunk is not None and chunk.stt_status == "failed"


async def _run_until_job(ctx: AppContext, runner: JobRunner, job_type: str) -> None:
    """job_type のジョブが作られるまで 1 件ずつ実行する（そのジョブ自体は実行しない）。"""
    while True:
        with ctx.db.read() as conn:
            if any(j.job_type == job_type for j in repo.list_jobs(conn, "m-1")):
                return
        assert await runner.run_once() is True


async def _expire_exhausted(ctx: AppContext, job_type: str) -> Job:
    """job_type を旧ワーカーとして lease し、試行回数を使い切った状態で lease を切らす。戻り値は旧ワーカーが持つ Job。"""
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-dead", [job_type], now_ms())
        assert job is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts, lease_until = 0 WHERE id = ?", (job.id,))
        # 保存した attempts（fencing token）を持たせる。lease 時点の Job のままだと、attempts の不一致だけで弾かれる
        stored = repo.get_job(conn, job.id)
    assert stored is not None
    return stored


async def test_summary_from_expired_lease_does_not_complete_failed_meeting(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner) -> None:
    """lease を失った旧ワーカーの要約は書かない。書くと failed のジョブと completed の会議の組になる（基本設計 §9.3）。"""
    # Arrange: 要約ジョブを抱えたワーカーが落ち、回数切れで回収されて会議は failed になる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    stale = await _expire_exhausted(ctx, "synthesize_minutes")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの要約が後から終わる
    await handlers.handle_summary(ctx, stale)
    # Assert: 要約は書かれず、会議は failed のまま
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        job = repo.get_job(conn, stale.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert meeting is not None and meeting.status == "failed"
    assert job is not None and job.status == "failed"
    assert n == 0


async def test_summary_is_not_saved_when_merge_advances_transcript_during_synthesis(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """合成の間に merge が transcript の版を進めたら、古い版の要約を保存せず、会議も completed にしない（§12.7）。

    merge の on_merge_completed が作ろうとする要約ジョブは、実行中のこの行が一意制約で先にあるので作られない。
    同じ行を pending に戻し（試行回数は戻す）、新しい版で合成し直させる。Runner の finish_job はこの試行を completed にしない。
    """
    # Arrange: 合成が終わった直後に、撮り直しの merge が版を進める
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    real = handlers.synthesize

    async def advancing(*args: Any, **kwargs: Any) -> Any:
        out = await real(*args, **kwargs)
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, "m-1")
            assert m is not None
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        return out
    monkeypatch.setattr(handlers, "synthesize", advancing)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    # Assert: 要約は無く、会議は completed でなく、同じ行が pending に戻っている
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        job = repo.get_job(conn, before.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert n == 0
    assert meeting is not None and meeting.status != "completed"
    assert job is not None and (job.status, job.lease_owner, job.attempts) == ("pending", None, before.attempts)


async def test_summary_failure_after_merge_advances_transcript_requeues_instead_of_failing(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """合成の間に merge が版を進めた後に合成が失敗したら、failed にせず同じ行を pending に戻す（試行回数は戻す。§12.7）。

    失敗は古い版に対するもの。failed にすると会議も failed になり、新しい版の要約ジョブは一意制約で作られない。
    版が進んでいなければ従来どおり失敗として記録する。
    """
    # Arrange: 合成の途中で merge が版を進め、その後に再試行しない失敗が起きる
    from minutes_local.jobs.retry import BusinessValidationError
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    advance = True

    async def failing(*_args: Any, **_kwargs: Any) -> Any:
        if advance:
            async with ctx.db.write() as conn:
                m = repo.get_meeting(conn, "m-1")
                assert m is not None
                repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        raise BusinessValidationError("empty summary")
    monkeypatch.setattr(handlers, "synthesize", failing)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        requeued = repo.get_job(conn, before.id)
        meeting = repo.get_meeting(conn, "m-1")
    # 版が進まなかった次の試行の失敗は、従来どおり failed になる
    advance = False
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        failed = repo.get_job(conn, before.id)
    # Assert
    assert requeued is not None and (requeued.status, requeued.lease_owner, requeued.attempts) == ("pending", None, before.attempts)
    assert meeting is not None and meeting.status != "failed"
    assert failed is not None and failed.status == "failed"


async def test_summary_failure_requeues_when_merge_advances_after_handler_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """ハンドラが失敗を投げた後・Runner が失敗を記録する前に merge が版を進めても、failed にせず pending に戻す（§12.7）。

    版の比較と失敗の記録が別のトランザクションだと、その間の merge を見落として failed になる。
    """
    # Arrange: 合成は版を進めずに失敗し、Runner の _on_failure に入る直前に merge が版を進める
    from minutes_local.jobs.retry import BusinessValidationError, JobError
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")

    async def failing(*_args: Any, **_kwargs: Any) -> Any:
        raise BusinessValidationError("empty summary")
    monkeypatch.setattr(handlers, "synthesize", failing)
    original = runner._on_failure

    async def advance_then_fail(job: Job, err: JobError, duration_ms: int) -> None:
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, "m-1")
            assert m is not None
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        await original(job, err, duration_ms)
    monkeypatch.setattr(runner, "_on_failure", advance_then_fail)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    # Assert
    with ctx.db.read() as conn:
        job = repo.get_job(conn, before.id)
        meeting = repo.get_meeting(conn, "m-1")
    assert job is not None and (job.status, job.lease_owner, job.attempts) == ("pending", None, before.attempts)
    assert meeting is not None and meeting.status != "failed"


@pytest.mark.parametrize("advanced", [True, False])
async def test_sweep_requeues_expired_summary_only_when_transcript_advanced(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch, advanced: bool) -> None:
    """要約を抱えたワーカーが合成の途中で落ち、その間に merge が版を進めていたら、Sweeper は回数切れでも failed にせず同じ行を
    pending に戻す（試行回数は戻す。§12.7）。版が同じなら従来どおり回数切れで failed にする。

    落ちたワーカーは失敗を報告しないので、合成に使った版は handle_summary が合成の前にジョブの行へ控える。
    """
    # Arrange: 回数を使い切った最後の試行が合成の途中で止まる（落ちたワーカー）。その間に merge が版を進め、lease が切れる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    started, never = asyncio.Event(), asyncio.Event()

    async def stuck(*_args: Any, **_kwargs: Any) -> Any:
        started.set()
        await never.wait()
    monkeypatch.setattr(handlers, "synthesize", stuck)
    async with ctx.db.write() as conn:
        leased = repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms())
        assert leased is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (leased.id,))
        job = repo.get_job(conn, leased.id)
    assert job is not None
    task = asyncio.create_task(handlers.handle_summary(ctx, job))
    await started.wait()
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None
        if advanced:
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    # Act
    try:
        swept = await sweep_once(ctx.db, ctx.events)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
    # Assert
    assert swept == 1
    assert after is not None and meeting is not None
    if not advanced:
        assert (after.status, after.error_class) == ("failed", "INTERNAL")
        assert meeting.status == "failed"
        return
    assert (after.status, after.lease_owner, after.attempts) == ("pending", None, job.attempts - 1)
    assert meeting.status != "failed"
    # 次の試行が版を控える前に落ちたら、前の試行が控えた古い版で比べない（lease で消す）。回数切れで failed になる
    again = await _expire_exhausted(ctx, "synthesize_minutes")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        last = repo.get_job(conn, again.id)
    assert last is not None and last.status == "failed"



async def test_committed_summary_is_not_requeued_when_transcript_advanced_before_lease_expired(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """要約をコミットした後、Runner の finish_job の前にワーカーが落ち、その後に transcript の版が進んでも、Sweeper は
    古い版に対する試行として戻さない（§14・§12.7。戻すと利用者の操作に限る「進んだ後の再生成」が自動で走る）。
    要約と同じトランザクションでジョブを completed にしている（repo.mark_job_committed）。版が同じときは
    test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired。
    """
    # Arrange: 回数を使い切った最後の試行が要約をコミットし、finish_job の前に落ちる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    async with ctx.db.write() as conn:
        leased = repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms())
        assert leased is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (leased.id,))
        job = repo.get_job(conn, leased.id)
        assert job is not None and repo.mark_processing(conn, job.id, "w-dead", job.model_name)
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None
        repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    # Act
    swept = await sweep_once(ctx.db, ctx.events)
    # Assert: 回収せず、ジョブは completed・会議は completed のまま。要約は 1 版だけ
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert swept == 0
    assert after is not None and after.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert n == 1


async def test_committed_summary_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """要約のコミット後に Runner の完了の記録が失敗しても、job（completed）と meeting_status を流す（§13）。行は completed なので
    Sweeper も拾わず、ここで流さないと画面は summarizing のまま止まる。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act: 失敗は隠さない（run_forever が記録して続ける）
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["type"], e["job"]["status"] if e["type"] == "job" else e.get("status")) for e in published]
    assert events[-3:] == [("summary_version", None), ("job", "completed"), ("meeting_status", "completed")]


async def test_committed_transcribe_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の結果のコミット後に Runner の完了の記録が失敗しても、job（completed）を流す（要約と同じ。Sweeper も拾わない行）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"]) for e in published if e["type"] == "job"]
    assert events[-1] == ("transcribe_chunk", "completed")


async def test_committed_merge_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """merge のコミット後に Runner の完了の記録が失敗しても、job（completed）と meeting_status を流す（STT・要約と同じ。Sweeper も拾わない行）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"]) if e["type"] == "job" else (e["type"], e.get("status")) for e in published]
    assert events[-2:] == [("merge_transcript", "completed"), ("meeting_status", "transcribed")]


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_unreadable_job_publishes_its_failure_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """録音を読めなかった失敗は、ハンドラが先にコミットする。Runner の記録が失敗しても、job（failed）を流す（Sweeper も拾わない行なので、
    ここで流さないと画面が processing のまま止まる）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"], e["job"]["error_class"]) for e in published if e["type"] == "job"]
    assert events[-1] == (job_type, "failed", "INVALID_AUDIO")


@pytest.mark.parametrize(("job_type", "created_type"), [
    ("vad_chunk", "transcribe_chunk"), ("transcribe_chunk", "merge_transcript"), ("merge_transcript", "synthesize_minutes")])
async def test_created_job_is_published_without_reading_after_the_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                         monkeypatch: pytest.MonkeyPatch, job_type: str, created_type: str) -> None:
    """ハンドラが作ったジョブのイベントは、作ったトランザクションの中で確定する。コミットの後に読み直すと、その読み取りの失敗で
    pending のイベントが流れず、画面は lease されるまで待ちのジョブを知らない（§13）。"""
    # Arrange: 作ったジョブが見えるようになった（コミットした）後の読み取りは、すべて失敗する
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    real_read = ctx.db.read

    @contextmanager
    def failing_after_commit() -> Iterator[sqlite3.Connection]:
        with real_read() as conn:
            if any(j.job_type == created_type for j in repo.list_jobs(conn, "m-1")):
                raise sqlite3.OperationalError("database is locked")
            yield conn
    monkeypatch.setattr(ctx.db, "read", failing_after_commit)
    # Act
    assert await runner.run_once() is True
    # Assert: 作ったジョブと、そのときの会議の状態が流れる
    at = [i for i, e in enumerate(published) if e["type"] == "job" and (e["job"]["job_type"], e["job"]["status"]) == (created_type, "pending")]
    assert len(at) == 1 and published[at[0] + 1]["type"] == "meeting_status"


@pytest.mark.parametrize(("job_type", "failing"), [
    ("vad_chunk", "transcribe_chunk"), ("transcribe_chunk", "merge_transcript"),       # 作ったジョブのイベント
    ("merge_transcript", "transcript_version"), ("synthesize_minutes", "summary_version")])
async def test_failed_notification_does_not_rerun_a_committed_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
                                                                  job_type: str, failing: str) -> None:
    """コミットの後の配信の失敗を Runner へ伝えない。伝えると、completed にした行が retrying に戻り（lease は Runner が外すまで残っている）、
    終わった merge・要約をもう一度行って版だけが進む。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    published: list[str] = []

    def publish(_meeting_id: str, event: dict[str, Any]) -> None:
        if failing in (event["type"], event.get("job", {}).get("job_type")):
            raise RuntimeError("publish failed")
        published.append(event["type"])
    monkeypatch.setattr(ctx.events, "publish", publish)
    # Act
    with caplog.at_level(logging.ERROR):
        assert await runner.run_once() is True
    # Assert: ジョブは完了のまま。失敗は記録し、ほかのイベントは流す
    with ctx.db.read() as conn:
        [job] = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == job_type]
    assert (job.status, job.error_class) == ("completed", None)
    assert any(r.exc_info is not None and "publish failed" in str(r.exc_info[1]) for r in caplog.records)
    assert "job" in published


@pytest.mark.parametrize("job_type", ["vad_chunk", "merge_transcript"])
async def test_vad_or_merge_failure_keeps_meeting_transcribing_until_retry(client: httpx.AsyncClient, ctx: AppContext,
                                                                          runner: JobRunner, job_type: str) -> None:
    """vad / merge の失敗では会議を failed にしない（failed は merge 済みを意味する。§21.1 MERGED_STATUSES）。再試行で進む（§14）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    failed = await _expire_exhausted(ctx, job_type)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 会議は transcribing。vad の失敗では Chunk も pending のまま残り、merge を作らない
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert meeting is not None and meeting.status == "transcribing"
    if job_type == "vad_chunk":
        assert chunk is not None and chunk.stt_status == "pending"
        assert "merge_transcript" not in types
    # 除外の対象ではなく、失敗したジョブの再試行で完了まで進む
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 0
    assert (await client.post(f"/v1/jobs/{failed.id}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_sweeper_publishes_recovered_jobs_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """回収したジョブと会議の状態を SSE に流す（流さないと画面が processing のまま止まる）。流すのはコミットの後。"""
    # Arrange: vad ジョブ 2 件を旧ワーカーが抱えたまま落ちる。1 件は回数が残り、1 件は使い切っている
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        requeued = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms())
        exhausted = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms())
        assert requeued is not None and exhausted is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE meeting_id = 'm-1'")
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (exhausted.id,))
    # 配信した時点で、別の接続から読めた（コミット済みの）状態も記録する
    seen: list[tuple[dict[str, Any], str | None]] = []

    def spy(meeting_id: str, event: dict[str, Any]) -> None:
        with ctx.db.read() as conn:
            if event["type"] == "job":
                job = repo.get_job(conn, event["job"]["id"])
                seen.append((event, job.status if job else None))
            else:
                meeting = repo.get_meeting(conn, meeting_id)
                seen.append((event, meeting.status if meeting else None))

    monkeypatch.setattr(ctx.events, "publish", spy)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 2
    # Assert: pending に戻したジョブと failed にしたジョブの両方を、コミット済みの状態で流す。会議の状態は 1 回
    jobs = {e["job"]["id"]: (e["job"]["status"], committed) for e, committed in seen if e["type"] == "job"}
    assert jobs == {requeued.id: ("pending", "pending"), exhausted.id: ("failed", "failed")}
    assert [(e["status"], committed) for e, committed in seen if e["type"] == "meeting_status"] == [("transcribing", "transcribing")]


async def test_sweeper_publishes_recovered_jobs_without_reading_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """コミット後の読み直しが失敗しても回収したジョブを流す。次の周は回収済みのジョブを選ばないので、ここで落とすと二度と流れない。"""
    # Arrange: vad ジョブを旧ワーカーが抱えたまま落ち、コミット後の読み取りは失敗する
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms(), lease_ms=1)
        assert job is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: events.append(event))

    def broken_read() -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ctx.db, "read", broken_read)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    assert [(e["type"], e.get("job", {}).get("status", e.get("status"))) for e in events] == [
        ("job", "pending"), ("meeting_status", "transcribing")]


@pytest.mark.parametrize("outcome", ["completed", "retrying"])
async def test_runner_publishes_job_events_without_reading_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                                       runner: JobRunner, monkeypatch: pytest.MonkeyPatch,
                                                                       outcome: str) -> None:
    """Runner は流す job と meeting_status を書き込みトランザクションの中で確定し、コミット後に読み直さない（§13。Sweeper と同じ）。
    開始の後の読み直しが失敗するとハンドラが走らずに lease 切れまで止まり、完了・失敗の後の読み直しが失敗するとイベントが二度と流れない。"""
    # Arrange: vad ジョブだけを lease させ（allowed_types は DB を読むので固定する）、ハンドラは DB を読まない Fake にする。
    # lease の後の読み取りはすべて失敗する
    await _seed(client, 1)
    ran: list[str] = []

    async def fake_handler(_ctx: AppContext, job: Job) -> str | None:
        ran.append(job.id)
        if outcome == "retrying":
            raise RuntimeError("handler failed")   # INTERNAL の再試行可能な失敗。1 回目なので retrying
        return None

    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    monkeypatch.setitem(runner.handlers, "vad_chunk", fake_handler)
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: events.append(event))
    committed_read = ctx.db.read

    def broken_read() -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ctx.db, "read", broken_read)
    # Act
    assert await runner.run_once()
    # Assert: ハンドラは走り、開始と終わりの job と meeting_status を、コミット済みの状態で流す
    assert len(ran) == 1
    with committed_read() as conn:
        job = repo.get_job(conn, ran[0])
        meeting = repo.get_meeting(conn, "m-1")
    assert job is not None and job.status == outcome and meeting is not None
    assert [(e["type"], e["job"]["status"] if e["type"] == "job" else e["status"]) for e in events] == [
        ("job", "processing"), ("meeting_status", meeting.status), ("job", outcome), ("meeting_status", meeting.status)]


async def test_committed_transcribe_is_not_recovered_and_does_not_block_the_merge(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  runner: JobRunner) -> None:
    """結果をコミットした後・finish_job の前にワーカーが落ち、最後の試行の lease が切れても、Sweeper はジョブを failed にしない。
    failed にすると、Chunk は completed なのに、利用者が再試行か除外をするまで merge が作られない（§14 repo.mark_job_committed）。"""
    # Arrange: 2 件のうち 1 件目の STT が、結果のコミットの直後に落ちた（最後の試行）。もう 1 件はまだ終わっていない
    await _seed(client, 2)
    for _ in range(2):
        assert await runner.run_once() is True       # vad
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 0
    await runner.run_until_idle()
    # Assert: 利用者の操作なしに、残りの STT の後で merge と要約まで進む
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
        chunk_ids = {s.chunk_id for s in repo.list_segments(conn, "m-1")}
    assert after is not None and after.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert len(chunk_ids) == 2


@pytest.mark.parametrize("exhausted", [False, True], ids=["attempts-left", "last-attempt"])
async def test_committed_merge_is_not_recovered_and_does_not_reopen_the_meeting(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                exhausted: bool) -> None:
    """merge が書き込みをコミットした後・finish_job の前にワーカーが落ちて lease が切れても、Sweeper は merge を戻さず、failed にもしない。
    戻すと、同じ内容で版だけが進み、要約まで終えた会議が transcribed に戻る（要約ジョブは一意制約で作り直されない）。"""
    # Arrange: merge のコミットの直後にワーカーが落ち、lease が切れる前に要約まで終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    async with ctx.db.write() as conn:
        merge = repo.lease_job(conn, "w-dead", ["merge_transcript"], now_ms())
        assert merge is not None and repo.mark_processing(conn, merge.id, "w-dead", None)
    await handlers.handle_merge(ctx, merge)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (merge.id,))
        if exhausted:
            conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (merge.id,))
    # Act
    swept = await sweep_once(ctx.db, ctx.events)
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, merge.id)
        meeting = repo.get_meeting(conn, "m-1")
    assert swept == 0
    assert after is not None and after.status == "completed"
    assert meeting is not None and (meeting.status, meeting.transcript_version) == ("completed", 1)


async def _expire_as_uncommitted(ctx: AppContext, job: Job) -> None:
    """結果をコミットした試行を、最後の試行の lease 切れにする。handle_transcribe は結果と同じトランザクションでジョブも completed にする
    （repo.mark_job_committed）ので、その印を外して、「Chunk は completed、ジョブは failed」の組（完了済みの Chunk の再試行）を作る。"""
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'processing', lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))


async def test_sweeper_keeps_chunk_completed_by_worker_before_lease_expired(client: httpx.AsyncClient, ctx: AppContext,
                                                                            runner: JobRunner) -> None:
    """結果をコミットした transcribe のジョブが failed で確定しても、Chunk を failed に戻さない（今は mark_job_committed で起きない。念のため）。"""
    # Arrange: transcribe の結果は書けたが、完了報告の前に lease が切れて回数も使い切った
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: ジョブは failed だが、書き込み済みの結果は残る（再試行・除外のどちらでも gap にならない。§14）
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        swept = repo.get_job(conn, job.id)
    assert swept is not None and swept.status == "failed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_transcribe_retry_after_committed_result_keeps_chunk_completed(client: httpx.AsyncClient, ctx: AppContext,
                                                                             runner: JobRunner) -> None:
    """結果のコミット後に回収された transcribe ジョブを再試行しても Chunk を queued に戻さない。再試行が失敗しても completed のまま（§14）。"""
    # Arrange: transcribe の結果は書けたが、完了報告の前に lease が切れて回数切れで回収された
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 再試行し、その再試行もワーカーが落ちて回数切れで回収される（ハンドラの実装に依らず失敗させる）
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    with ctx.db.read() as conn:
        after_retry = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    await _expire_exhausted(ctx, "transcribe_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 再試行の受付でも失敗の後でも Chunk は completed。書き込み済みの segments は gap にならない
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        retried = repo.get_job(conn, job.id)
    assert after_retry is not None and after_retry.stt_status == "completed"
    assert retried is not None and retried.status == "failed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_transcribe_retry_replaces_segments_and_remerges(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                               stt_provider: FakeSTTProvider) -> None:
    """結果のコミット後に回収された transcribe の再試行は、Chunk の segments を置き換え、終わっていた merge を作り直す（§14）。"""
    # Arrange: 1 回目の結果（3 件）を書いた後、完了報告の前に lease が切れて回数切れで回収される。
    # 1 回目のコミットで作られた merge と要約は、回収とは関係なく先に終わる
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05), STTSegment(10.0, 15.0, "旧い二", -0.2, 0.05),
                STTSegment(20.0, 25.0, "旧い三", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05), STTSegment(12.0, 18.0, "新しい二", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        merged = repo.get_meeting(conn, "m-1")
    assert merged is not None and merged.transcript_version == 1
    # Act: 1 回目と件数・区切りの違う結果を返す再試行
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    await runner.run_until_idle()
    # Assert: Chunk には新しい結果だけが残り、merge が作り直されて版が上がり、transcript にも新しい結果だけが載る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        retried = repo.get_job(conn, job.id)
    assert all_texts == ["新しい一", "新しい二"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一", "新しい二"]
    assert retried is not None and retried.status == "completed"
    # 要約は自動では作り直さない（手動 STT と同じ。transcribed に戻る）
    assert meeting.status == "transcribed"


async def test_transcribe_retry_keeps_published_transcript_until_remerge_commits(client: httpx.AsyncClient, ctx: AppContext,
                                                                                runner: JobRunner, stt_provider: FakeSTTProvider,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """撮り直した結果は、作り直す merge のコミットまで公開中の版を変えない。merge が失敗しても公開中の版は残る（§12 handle_transcribe）。"""
    # Arrange: 1 回目の結果で merge まで終え（版 1）、結果のコミット後に回収された transcribe を撮り直す
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05), STTSegment(10.0, 15.0, "旧い二", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    while True:
        with ctx.db.read() as conn:
            retried = repo.get_job(conn, job.id)
        if retried is not None and retried.status == "completed":
            break
        assert await runner.run_once() is True
    # Assert 1: 撮り直しをコミットしても、merge の前は版 1 がそのまま読める
    with ctx.db.read() as conn:
        before = [s.text for s in repo.list_segments(conn, "m-1", merged_version=1)]
    assert before == ["旧い一", "旧い二"]

    # Act 2: 作り直す merge が、入れ替えと版の更新を書いた後で失敗する
    real_run_merge = handlers.run_merge

    def crashing_merge(conn: sqlite3.Connection, meeting_id: str, th: Any) -> Any:
        real_run_merge(conn, meeting_id, th)
        raise RuntimeError("merge crashed")

    monkeypatch.setattr(handlers, "run_merge", crashing_merge)
    async with ctx.db.write() as conn:
        merge_job = repo.lease_job(conn, "w-merge", ["merge_transcript"], now_ms())
        assert merge_job is not None
    with pytest.raises(RuntimeError):
        await handlers.handle_merge(ctx, merge_job)
    # Assert 2: 入れ替えごと巻き戻り、版 1 が残る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        after_crash = [s.text for s in repo.list_segments(conn, "m-1", merged_version=1)]
    assert meeting is not None and meeting.transcript_version == 1
    assert after_crash == ["旧い一", "旧い二"]

    # Act 3: merge をやり直す
    monkeypatch.undo()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (merge_job.id,))
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    # Assert 3: 版 2 は新しい結果だけになり、置き場は空になる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        staged = conn.execute("SELECT COUNT(*) AS n FROM staged_segments").fetchone()["n"]
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and all_texts == ["新しい一"]
    assert staged == 0 and marks == 0


async def test_transcribe_retry_during_merge_schedules_followup_merge(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                       stt_provider: FakeSTTProvider,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """merge の書き込みの後・完了の記録の前にコミットした撮り直しは、その merge の完了後に作り直す merge が入れ替える（§14）。"""
    # Arrange: 1 回目の結果のコミット後に transcribe が回収され、その結果で merge が作られている
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # merge のハンドラが入れ替えと版 1 をコミットした後（ジョブはまだ processing）に、撮り直しをコミットする
    real_merge = runner.handlers["merge_transcript"]
    retried_during_merge = False

    async def merge_then_retry(c: AppContext, merge_job: Job) -> str | None:
        nonlocal retried_during_merge
        result = await real_merge(c, merge_job)
        if not retried_during_merge:
            retried_during_merge = True
            stt_provider.script = second
            assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
            async with c.db.write() as conn:
                again = repo.lease_job(conn, "w-retry", ["transcribe_chunk"], now_ms())
                assert again is not None
            await handlers.handle_transcribe(c, again)
            async with c.db.write() as conn:
                assert repo.finish_job(conn, again.id, "w-retry", again.attempts, "completed")
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_retry)   # HANDLERS は共有なのでテスト後に戻す
    published: list[dict] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner.run_until_idle()
    # Assert: 消した最初の merge の完了と、作り直した merge（pending）のイベントが流れる
    merges = [e["job"] for e in published if e.get("type") == "job" and e["job"]["job_type"] == "merge_transcript"]
    completed = [j["id"] for j in merges if j["status"] == "completed"]
    assert len(set(completed)) == 2
    assert completed[-1] in {j["id"] for j in merges if j["status"] == "pending"}
    # Assert: 作り直した merge が撮り直しを入れ替え、版 2 は新しい結果だけになる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        pending = repo.has_replacements(conn, "m-1")
    assert retried_during_merge
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and pending is False


async def _stage_retry_while_merge_runs(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                        stt_provider: FakeSTTProvider, commit_merge: bool) -> Job:
    """merge を旧ワーカーとして lease し（commit_merge なら書き込みまでコミットし）、その間に撮り直しを staged に置く。

    その後、merge の lease を回数切れの状態で切らす。戻り値は旧ワーカーが持つ merge の Job
    """
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    # 1 回目の結果のコミット後に transcribe が回収され（再試行できる failed）、その結果で merge が作られている
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        merge = repo.lease_job(conn, "w-merge", ["merge_transcript"], now_ms())
        assert merge is not None and repo.mark_processing(conn, merge.id, "w-merge", None)
    if commit_merge:
        await handlers.handle_merge(ctx, merge)   # 入れ替えと版 1 をコミットする（finish_job はまだ）
    # merge が processing の間に撮り直しをコミットする（handle_transcribe は staged に置き、merge の行を消さない）
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        again = repo.lease_job(conn, "w-retry", ["transcribe_chunk"], now_ms())
        assert again is not None
    await handlers.handle_transcribe(ctx, again)
    async with ctx.db.write() as conn:
        assert repo.finish_job(conn, again.id, "w-retry", again.attempts, "completed")
        assert repo.has_replacements(conn, "m-1")
        # merge の行と撮り直しを同じミリ秒にする（時刻の大小では前後が分からない。前後は撮り直しが記録した merge の id で決める）
        conn.execute("UPDATE processing_jobs SET created_at = (SELECT created_at FROM segment_replacements WHERE meeting_id = 'm-1') "
                     "WHERE id = ?", (merge.id,))
        # merge のワーカーが finish_job の前に落ち、回数を使い切っている
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (merge.id,))
    return merge


async def test_committed_merge_expiring_after_staged_retry_schedules_followup_merge(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """merge が書き込みをコミットした後・finish_job の前にワーカーが落ちても、その間に置いた撮り直しは、作り直した merge が入れ替える（§14）。
    コミットした merge は completed なので、撮り直しの完了がその行を消して merge を作り直す（Sweeper の回収を待たない）。"""
    # Arrange
    await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=True)
    # Act: Sweeper が回収するものは無い。作り直した merge を実行する
    assert await sweep_once(ctx.db, ctx.events) == 0
    with ctx.db.read() as conn:
        merges = [j.status for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
    await runner.run_until_idle()
    # Assert: merge は作り直されて pending。版 2 は新しい結果だけになる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        pending = repo.has_replacements(conn, "m-1")
    assert merges == ["pending"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and pending is False


async def test_merge_failing_without_commit_is_not_recreated_endlessly(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """書き込みの前に落ちて回数切れになった merge も 1 度は作り直すが、作り直した merge も落ちて回数切れになれば、それ以上作らない
    （撮り直しはその行より前に置かれている。落ち続ける merge を際限なく作り直さない。§8 fail_exhausted_expired）。"""
    # Arrange: 書き込みをコミットしない merge の間に撮り直しを置く。回収で 1 度だけ作り直される
    await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # 作り直した merge も、書き込みの前に落ちて回数を使い切る
    async with ctx.db.write() as conn:
        rerun = repo.lease_job(conn, "w-dead", ["merge_transcript"], now_ms())
        assert rerun is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts, lease_until = 0 WHERE id = ?", (rerun.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: merge は作り直した行が failed で残るだけで、新しい行を作らない。撮り直しは利用者の再試行を待つ
    with ctx.db.read() as conn:
        merges = [(j.id, j.status) for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
        pending = repo.has_replacements(conn, "m-1")
    assert merges == [(rerun.id, "failed")] and pending is True
    assert (await client.post(f"/v1/jobs/{rerun.id}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.has_replacements(conn, "m-1") is False


async def test_failed_merge_replaced_for_staged_retry_still_publishes_its_failure(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """ハンドラの失敗で merge が failed になり、入れ替え待ちの撮り直しのために後続処理がその行を消して作り直しても、
    失敗のイベントを流す（§12 rerun_merge_for_staged。消した後は行を引けないので、消す前に控えた行を流す）。"""
    # Arrange: merge の間に撮り直しを置き、merge のワーカー（Runner）が回数を使い切った最後の試行で、書き込みの前に失敗する
    leased = await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    with ctx.db.read() as conn:
        merge = repo.get_job(conn, leased.id)   # 回数を使い切った max_attempts を持たせる（lease 時点の Job は前の上限のまま）
    assert merge is not None
    runner.owner = "w-merge"
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner._on_failure(merge, JobError("merge crashed"), 0)
    # Assert: failed の行は消えて作り直した merge が pending で残り、イベントは failed → 作り直した merge の順に流れる
    with ctx.db.read() as conn:
        merges = [(j.id, j.status) for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
    assert len(merges) == 1 and merges[0][0] != merge.id and merges[0][1] == "pending"
    jobs = [(e["job"]["id"], e["job"]["status"]) for e in published if e["type"] == "job"]
    assert jobs == [(merge.id, "failed"), merges[0]]
    assert any(e["type"] == "meeting_status" for e in published)


async def test_vad_from_expired_lease_does_not_advance_chunk(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """lease を失った旧ワーカーの VAD 結果は書かない。書くと failed の vad ジョブを残したまま Chunk が進む（基本設計 §9.3）。"""
    # Arrange: vad ジョブを抱えたワーカーが落ち、回数切れで回収される
    await _seed(client, 1)
    stale = await _expire_exhausted(ctx, "vad_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの VAD が後から終わる
    await handlers.handle_vad(ctx, stale)
    # Assert: Chunk は pending のまま、transcribe ジョブも作らない
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert chunk is not None and chunk.stt_status == "pending"
    assert "transcribe_chunk" not in types


async def test_vad_from_expired_lease_does_not_mark_chunk_missing(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """lease を失った旧ワーカーが音声を読めなくても、Chunk を missing にしない。例外は投げる（基本設計 §9.3）。"""
    # Arrange: vad ジョブを抱えたワーカーが落ちて回収された後、その Chunk のファイルが読めなくなる
    await _seed(client, 1)
    stale = await _expire_exhausted(ctx, "vad_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        before = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert before is not None
    (ctx.settings.data_dir / before.local_path).write_bytes(b"corrupted")
    # Act / Assert: 失敗は Runner の失敗処理へ渡す（旧ワーカーの報告は finish_job が無視する）
    with pytest.raises(InvalidAudioError):
        await handlers.handle_vad(ctx, stale)
    with ctx.db.read() as conn:
        after = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert after is not None and after.save_status == before.save_status


async def test_vad_does_not_mark_chunk_missing_after_repair(client: httpx.AsyncClient, ctx: AppContext,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """VAD が音声を読めなかった後、missing を書く前に再 PUT の修復がファイルを書き戻していれば、missing にせず VAD を続ける。"""
    # Arrange: VAD が読む時点ではファイルが壊れていて、VAD が書き込みロックを取る直前に修復が書き戻す
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    path = ctx.settings.data_dir / chunk.local_path
    original = path.read_bytes()
    path.write_bytes(b"corrupted")
    real_write = ctx.db.write

    def write_after_repair():  # type: ignore[no-untyped-def]
        path.write_bytes(original)     # 修復は書き込みロックの下で書き戻す。VAD のトランザクションより先にコミットした
        return real_write()
    monkeypatch.setattr(ctx.db, "write", write_after_repair)
    # Act
    await handlers.handle_vad(ctx, vad)
    # Assert: Chunk は missing にならず、VAD の結果で次へ進む
    monkeypatch.undo()
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"
    assert after.stt_status != "pending"


async def _fail_on_missing_audio(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """1 Chunk の会議を job_type の直前まで進め、録音を消して INVALID_AUDIO で失敗させる。戻り値は failed のジョブ。"""
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        job = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == job_type)
        missing = repo.get_chunk(conn, chunk.id)
    assert (job.status, job.error_class) == ("failed", "INVALID_AUDIO")
    assert missing is not None and missing.save_status == "missing"
    return job


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_restarts_the_job_that_failed_on_missing_audio(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """録音が無くて failed になった VAD・STT は、同じ内容の再 PUT が録音を書き戻したら待機に戻る。戻さないと、録音は直ったのに、
    利用者がジョブを再試行するまで会議が止まる（確定の再送は、確定済みの会議にジョブを作らない）。"""
    # Arrange
    job = await _fail_on_missing_audio(client, ctx, runner, job_type)
    published: list[dict[str, Any]] = []
    real_publish = ctx.events.publish
    monkeypatch.setattr(ctx.events, "publish", lambda meeting_id, event: (published.append(event), real_publish(meeting_id, event)))
    # Act
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    # Assert: 待機に戻ったことを流し、完了まで進む
    assert [(e["job"]["id"], e["job"]["status"]) for e in published if e["type"] == "job"] == [(job.id, "pending")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert meeting is not None and meeting.status == "completed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_repair_does_not_restart_an_excluded_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """利用者が除外した STT は、録音を書き戻しても再開しない（除外は利用者の判断。gap のまま merge が進んでいる）。"""
    # Arrange
    job = await _fail_on_missing_audio(client, ctx, runner, "transcribe_chunk")
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    # Act
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
    assert after is not None and after.status == "cancelled"


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_between_the_missing_mark_and_the_failure_record_restarts_the_job(client: httpx.AsyncClient, ctx: AppContext,
                                                                                       runner: JobRunner, job_type: str) -> None:
    """ハンドラが missing と一緒に failed を記録した後・Runner が失敗を記録する前に、修復の再 PUT が入る（確かめ直しの間ロックを待った PUT は、
    必ずこの間に入る）。PUT が待機に戻したジョブを、後から来た Runner の記録が failed に戻さない。"""
    # Arrange: ハンドラが missing を書いて失敗した直後に、修復の PUT が終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    repairs = 0

    async def fail_then_repair(c: AppContext, job: Job) -> str | None:
        nonlocal repairs
        try:
            return await handlers.HANDLERS[job_type](c, job)
        except InvalidAudioError:
            repairs += 1
            assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
            raise
    racing = JobRunner(ctx, {**handlers.HANDLERS, job_type: fail_then_repair})
    # Act
    await racing.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
    assert repairs == 1
    assert meeting is not None and meeting.status == "completed"


async def test_vad_repair_recheck_is_bounded_and_does_not_mark_missing_on_timeout(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """読めなかった後の修復の確かめ直し（書き込みロックの下）が上限を超えたら、missing にせず、ロックを手放して TIMEOUT で再試行に回す。"""
    # Arrange: VAD はファイルを読めず、確かめ直しの読み取りは止まったままになる（取り外し中の記憶装置など）
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).write_bytes(b"corrupted")
    release = threading.Event()

    def hanging(*_args: object, **_kwargs: object) -> bytes | None:
        release.wait(10)
        return None
    monkeypatch.setattr(handlers, "_read_stored_pcm", hanging)
    monkeypatch.setattr(handlers, "VAD_RECHECK_TIMEOUT_S", 0.05, raising=False)
    try:
        # Act
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handlers.handle_vad(ctx, vad), 2)
        # Assert: 書き込みロックは手放している（すぐに取れる）
        async with asyncio.timeout(1):
            async with ctx.db.write() as conn:
                after = repo.get_chunk(conn, chunk.id)
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる（残すと pytest の終了を待たせる）
    assert after is not None and after.save_status != "missing"


async def test_vad_repair_recheck_keeps_capacity_while_timed_out_reads_run(client: httpx.AsyncClient, ctx: AppContext,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """打ち切った確かめ直しの読み取りは、スレッドが終わるまで専用の枠を占める。枠が無ければ読み取りを始めずに TIMEOUT にする。

    共有の executor（asyncio.to_thread）で読むと、止まった読み取りが積み重なって VAD・STT などの to_thread まで止める。
    読み取りのスレッドはデーモンで、止まったままでもサーバーの終了を止めない（ThreadPoolExecutor のワーカーは終了時に join される）。
    """
    # Arrange: 専用の枠をこのテスト用に作り直す（他のテストと共有しない）。読み取りは止まったままになる
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).write_bytes(b"corrupted")
    release = threading.Event()
    started: list[bool] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes | None:
        started.append(threading.current_thread().daemon)
        release.wait(10)
        return None
    monkeypatch.setattr(handlers, "_recheck_slots", threading.BoundedSemaphore(handlers.VAD_RECHECK_MAX_WORKERS))
    monkeypatch.setattr(handlers, "_read_stored_pcm", hanging)
    monkeypatch.setattr(handlers, "VAD_RECHECK_TIMEOUT_S", 0.05)
    errors: list[str] = []
    try:
        # Act: 枠の数より 1 回多く VAD を走らせる（どれも打ち切られ、読み取りのスレッドは止まったまま）
        for _ in range(handlers.VAD_RECHECK_MAX_WORKERS + 1):
            with pytest.raises(JobTimeoutError) as info:
                await asyncio.wait_for(handlers.handle_vad(ctx, vad), 2)
            errors.append(str(info.value))
        # Assert: 読み取りを始めたのは枠の数だけ。最後の 1 回は始めずに TIMEOUT になり、共有の executor は使わない
        assert started == [True] * handlers.VAD_RECHECK_MAX_WORKERS   # 止まったままでも終了を止めないデーモンのスレッド
        assert "busy" in errors[-1]
        assert await asyncio.wait_for(asyncio.to_thread(lambda: "free"), 1) == "free"
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"


async def test_transcribe_from_expired_lease_does_not_mark_chunk_missing(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner) -> None:
    """lease を失った旧ワーカーの STT が音声を読めなくても、Chunk を missing にしない。例外は投げる（基本設計 §9.3・handle_vad と同じ）。"""
    # Arrange: transcribe ジョブを抱えたワーカーが落ちて回収された後、その Chunk のファイルが読めなくなる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stale = await _expire_exhausted(ctx, "transcribe_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        before = repo.get_chunk(conn, stale.chunk_id or "")
    assert before is not None
    (ctx.settings.data_dir / before.local_path).write_bytes(b"corrupted")
    # Act / Assert: 失敗は Runner の失敗処理へ渡す（旧ワーカーの報告は finish_job が無視する）
    with pytest.raises(InvalidAudioError):
        await handlers.handle_transcribe(ctx, stale)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, before.id)
    assert after is not None and after.save_status == before.save_status


async def test_transcribe_does_not_mark_chunk_missing_after_repair(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """STT が音声を読めなかった後、missing を書く前に再 PUT の修復がファイルを書き戻していれば、missing にせず STT を続ける。"""
    # Arrange: STT が読む時点ではファイルが壊れていて、STT が書き込みロックを取る直前に修復が書き戻す
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms())
        assert job is not None
        chunk = repo.get_chunk(conn, job.chunk_id or "")
    assert chunk is not None
    path = ctx.settings.data_dir / chunk.local_path
    original = path.read_bytes()
    path.write_bytes(b"corrupted")
    real_write = ctx.db.write

    def write_after_repair():  # type: ignore[no-untyped-def]
        path.write_bytes(original)     # 修復は書き込みロックの下で書き戻す。STT のトランザクションより先にコミットした
        return real_write()
    monkeypatch.setattr(ctx.db, "write", write_after_repair)
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: Chunk は missing にならず、STT の結果で完了する
    monkeypatch.undo()
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"
    assert after.stt_status == "completed"


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
@pytest.mark.parametrize("repaired", [True, False])
async def test_os_error_while_reading_audio_goes_through_the_repair_recheck(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                           monkeypatch: pytest.MonkeyPatch, job_type: str, repaired: bool) -> None:
    """音声の読み取りの OSError（権限・I/O エラー）も、欠損・破損と同じ扱いにする。確かめ直して読めれば続け、読めなければ missing にする。
    そのまま上げると INTERNAL として回数切れまで再試行し、Chunk は無事と記録されたまま（ブラウザの再送で直せることが分からない）。"""
    # Arrange: 最初の読み取りが OSError になる。repaired なら確かめ直しでは読める
    await _seed(client, 1)
    job = await _lease_reader_job(ctx, runner, job_type)
    real_read, reads = handlers.read_pcm, 0

    def failing_read(*args: Any) -> bytes:
        nonlocal reads
        reads += 1
        if reads == 1 or not repaired:
            raise PermissionError(13, "Permission denied")
        return real_read(*args)
    monkeypatch.setattr(handlers, "read_pcm", failing_read)
    # Act
    if repaired:
        await handlers.HANDLERS[job_type](ctx, job)
    else:
        with pytest.raises(InvalidAudioError):
            await handlers.HANDLERS[job_type](ctx, job)
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, job.chunk_id or "")
    assert after is not None and (after.save_status == "missing") is not repaired and reads == 2


async def test_transcribe_with_unreadable_previous_chunk_runs_without_overlap(client: httpx.AsyncClient, ctx: AppContext,
                                                                              stt_provider: FakeSTTProvider) -> None:
    """Overlap に使う前の Chunk が読めなくても、今の Chunk は missing にせず Overlap なしで STT する。前の Chunk もここでは missing にしない。"""
    # Arrange: 2 Chunk の VAD を済ませ、seq 1 の transcribe ジョブを lease する。その後 seq 0 のファイルが壊れる
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        vads = [repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms()) for _ in range(2)]
    for vad in vads:
        assert vad is not None
        await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        leased = [repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms()) for _ in range(2)]
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
    assert first is not None and second is not None
    job = next(j for j in leased if j is not None and j.chunk_id == second.id)
    (ctx.settings.data_dir / first.local_path).write_bytes(b"corrupted")
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: seq 1 は完了し、STT への入力は seq 1 の音声だけ（前の Chunk の末尾を付けていない）
    with ctx.db.read() as conn:
        prev_after = repo.get_chunk(conn, first.id)
        after = repo.get_chunk(conn, second.id)
    assert after is not None and after.save_status != "missing" and after.stt_status == "completed"
    assert prev_after is not None and prev_after.save_status == first.save_status
    assert len(stt_provider.calls[-1].pcm) == len(sine_pcm(30))


@pytest.mark.parametrize(("start_ms", "prefix_ms"), [(30_000, 3_000), (45_000, 0), (29_000, 0)], ids=["contiguous", "gap", "overlapping"])
async def test_transcribe_overlaps_only_with_audio_that_ends_where_the_chunk_starts(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider, start_ms: int, prefix_ms: int) -> None:
    """前の Chunk の末尾を付けるのは、その終わりが今の Chunk の始まりと一致するときだけ。離れた音声をつなぐと、またいだセグメントの
    時刻が録音の無い区間に入り、離れた発話が 1 つの文になる。"""
    # Arrange: seq 1 の開始だけを変える（seq 0 は 0〜30 秒）
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    meta = {"meetingId": "m-1", "source": "mic", "sequenceNo": 1, "sampleCount": 480_000, "startOffsetMs": start_ms,
            "endOffsetMs": start_ms + 30_000, "vadScore": 0.5, "hasVoice": True}
    encoded = base64.urlsafe_b64encode(json.dumps(meta).encode()).decode().rstrip("=")
    assert (await put_chunk(client, "m-1", 1, sine_pcm(30), meta=encoded)).status_code == 201
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    stt_provider.script = lambda _req: [STTSegment(0.0, 5.0, "冒頭", -0.2, 0.05)]
    # Act
    await runner.run_until_idle()
    # Assert: 入力の長さと、セグメントの時刻のずらしがそろう
    with ctx.db.read() as conn:
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
        starts = [s.start_ms for s in repo.list_segments(conn, "m-1") if second is not None and s.chunk_id == second.id]
    assert sorted(len(c.pcm) for c in stt_provider.calls) == sorted([30_000 * 32, (30_000 + prefix_ms) * 32])
    assert starts == [start_ms - prefix_ms]


async def test_transcribe_runs_without_overlap_when_no_read_slot_for_previous_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    stt_provider: FakeSTTProvider,
                                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """Overlap に使う前の Chunk の読み取りの枠が無ければ（ReadSlotBusyError）、待たずに Overlap なしで STT する（5 分後の再試行にしない）。"""
    # Arrange: 2 Chunk の VAD を済ませ、seq 1 の transcribe ジョブを lease する。前の Chunk の読み取りだけ枠が無い
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        vads = [repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms()) for _ in range(2)]
    for vad in vads:
        assert vad is not None
        await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        leased = [repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms()) for _ in range(2)]
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
    assert first is not None and second is not None
    job = next(j for j in leased if j is not None and j.chunk_id == second.id)
    prev_id = first.id
    real_read = handlers._read_off_loop

    async def busy_for_previous(fn: Any, what: str, *args: Any) -> bytes:
        if what == prev_id:
            raise ReadSlotBusyError(f"chunk read skipped: all read workers are busy ({what})")
        return await real_read(fn, what, *args)
    monkeypatch.setattr(handlers, "_read_off_loop", busy_for_previous)
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: seq 1 は完了し、STT への入力は seq 1 の音声だけ
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, second.id)
    assert after is not None and after.stt_status == "completed"
    assert len(stt_provider.calls[-1].pcm) == len(sine_pcm(30))


async def _lease_reader_job(ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """音声を読むジョブ（vad_chunk / transcribe_chunk）を 1 件 lease する。transcribe は VAD を済ませてから。"""
    if job_type == "transcribe_chunk":
        await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-1", [job_type], now_ms())
    assert job is not None
    return job


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_chunk_read_runs_off_event_loop_and_times_out(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """VAD・STT の音声の読み取りはイベントループではなくデーモンのスレッドで行い、CHUNK_READ_TIMEOUT_S で打ち切って TIMEOUT にする。

    ループで読むと、止まった記憶装置の読み取りが API・SSE・heartbeat まで止める。打ち切った読み取りは無事か分からないので missing にしない
    """
    # Arrange: 読み取りが止まる（取り外し中の記憶装置など）。読んだスレッドを控える
    await _seed(client, 1)
    job = await _lease_reader_job(ctx, runner, job_type)
    release = threading.Event()
    readers: list[threading.Thread] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        readers.append(threading.current_thread())
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers, "read_pcm", hanging)
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(4), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    handler = handlers.handle_vad if job_type == "vad_chunk" else handlers.handle_transcribe
    try:
        # Act
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handler(ctx, job), 5)
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる
    # Assert: 読み取りはメインスレッド（イベントループ）ではなく、終了を止めないデーモンのスレッドで動いた。Chunk は missing にしない
    assert readers and all(t is not threading.main_thread() and t.daemon for t in readers)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, job.chunk_id or "")
    assert after is not None and after.save_status != "missing"


async def test_chunk_read_fails_fast_when_read_workers_are_busy(client: httpx.AsyncClient, ctx: AppContext,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """打ち切った読み取りはスレッドが終わるまで枠を占める。枠が無ければ読み取りを始めずに TIMEOUT にする（待たない）。"""
    # Arrange: 枠を 1 つにし、読み取りは止まったままになる
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
    assert vad is not None
    release = threading.Event()
    started: list[bool] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        started.append(True)
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers, "read_pcm", hanging)
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    errors: list[str] = []
    try:
        # Act: 1 回目は打ち切られ、読み取りのスレッドは枠を持ったまま止まっている。2 回目を走らせる
        for _ in range(2):
            with pytest.raises(JobTimeoutError) as info:
                await asyncio.wait_for(handlers.handle_vad(ctx, vad), 5)
            errors.append(str(info.value))
    finally:
        release.set()
    # Assert: 読み取りを始めたのは 1 回だけで、2 回目は枠が無いことを理由に TIMEOUT
    assert started == [True]
    assert "busy" in errors[-1]


async def test_busy_read_slots_retry_without_using_attempts(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """枠が無く読み取りを始めなかった試行は回数（attempts）を使わない。止まった読み取りが枠を占める間に、無事なファイルのジョブを回数切れの failed にしない。"""
    # Arrange: 枠を 1 つにし、止まった読み取りがそれを持ったままにする
    await _seed(client, 1)
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(handlers, "_read_slots", slots, raising=False)
    assert slots.acquire(blocking=False)
    # Act: VAD ジョブを max_attempts（5）回、待ち時間を飛ばして実行する
    for _ in range(5):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE job_type = 'vad_chunk'")
        assert await runner.run_once() is True
    with ctx.db.read() as conn:
        waiting = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "vad_chunk")
    # Assert: 回数を使わずに retrying のまま（TIMEOUT。理由は枠が無いこと）
    assert (waiting.status, waiting.attempts, waiting.error_class) == ("retrying", 0, "TIMEOUT")
    assert "busy" in (waiting.last_error or "")
    # Act: 止まった読み取りが終わって枠が空いた後に実行する
    slots.release()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE job_type = 'vad_chunk'")
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        done = repo.get_job(conn, waiting.id)
    # Assert: 無事なファイルを読んで完了する
    assert done is not None and done.status == "completed"


@pytest.mark.parametrize("stored", [0, -1, MAX_CONCURRENT_STT_LIMIT + 1, 16])
def test_out_of_range_max_concurrent_stt_override_is_ignored(stored: int) -> None:
    """settings テーブルの max_concurrent_stt が 1〜上限の外なら捨てる（Runner の本数が音声の読み取りの枠を使い切らない）。

    Runner の本数が枠（CHUNK_READ_MAX_WORKERS）以上だと、止まった読み取りが無くても正常な読み取りが枠不足で TIMEOUT になる
    """
    # Arrange
    base = Settings(data_dir=Path("/tmp/minutes-test"))
    # Act
    s = base.with_overrides({"max_concurrent_stt": stored})
    # Assert: 既定の選定（None）のまま
    assert s.max_concurrent_stt is None


@pytest.mark.parametrize("stored", [True, False])
def test_boolean_max_concurrent_stt_override_is_ignored(stored: bool) -> None:
    """settings テーブルの max_concurrent_stt が真偽値なら捨てる（bool は int の派生型で、True を 1 本として受け付けない）。"""
    # Arrange
    base = Settings(data_dir=Path("/tmp/minutes-test"))
    # Act
    s = base.with_overrides({"max_concurrent_stt": stored})
    # Assert: 既定の選定（None）のまま
    assert s.max_concurrent_stt is None


def test_max_concurrent_stt_limit_leaves_read_slots_for_stalled_reads() -> None:
    """Runner の本数の上限は読み取りの枠より小さい。全 Runner が読んでも、止まった読み取りの分の枠が残る。"""
    # Arrange / Act
    s = Settings(data_dir=Path("/tmp/minutes-test")).with_overrides({"max_concurrent_stt": MAX_CONCURRENT_STT_LIMIT})
    # Assert
    assert s.max_concurrent_stt == MAX_CONCURRENT_STT_LIMIT
    assert MAX_CONCURRENT_STT_LIMIT < handlers.CHUNK_READ_MAX_WORKERS


@pytest.mark.parametrize("outcome", ["success", "os_timeout", "os_error"])
async def test_chunk_read_unfinished_at_deadline_is_job_timeout(monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    """上限の時点で終わっていない読み取りは、その直後に何で終わっても打ち切り（JobTimeoutError）にする。

    上限の後に失敗で終わった読み取りの OSError（TimeoutError を含む）を投げ直すと、呼び出し側の except OSError が
    打ち切りを読めないファイルとして確かめ直しへ進め、正常な Chunk を missing にしうる
    """
    # Arrange: 読み取りは上限まで止まり、上限を報告した後・呼び出し側が状態を確かめる前に終わる
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    release = threading.Event()

    def stalled_read() -> bytes:
        release.wait(5)
        if outcome == "os_timeout":
            raise TimeoutError("ETIMEDOUT")
        if outcome == "os_error":
            raise OSError("read failed")
        return b"pcm"

    real_wait = asyncio.wait

    async def wait_then_finish(fs: set[asyncio.Future[bytes]], *, timeout: float | None = None
                               ) -> tuple[set[asyncio.Future[bytes]], set[asyncio.Future[bytes]]]:
        result = await real_wait(fs, timeout=timeout)
        assert result[1] == fs                         # 上限の時点では終わっていない
        release.set()
        settled, _ = await real_wait(fs, timeout=5)    # 読み取りのスレッドが終わり、結果がループへ届くまで待つ
        assert settled == fs
        return result                                  # 呼び出し側には、上限の時点の結果をそのまま返す
    monkeypatch.setattr(handlers.asyncio, "wait", wait_then_finish)
    try:
        # Act / Assert
        with pytest.raises(JobTimeoutError):
            await handlers._read_off_loop(stalled_read, "c-1")
    finally:
        release.set()


async def test_chunk_read_failing_before_deadline_raises_read_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """上限の前に失敗で終わった読み取りは、その例外（ETIMEDOUT の TimeoutError も）をそのまま投げる（打ち切りにしない）。"""
    # Arrange
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)

    def failing_read() -> bytes:
        raise TimeoutError("ETIMEDOUT")
    # Act / Assert
    with pytest.raises(TimeoutError) as info:
        await handlers._read_off_loop(failing_read, "c-1")
    assert not isinstance(info.value, JobTimeoutError)


async def test_merge_from_expired_lease_does_not_write_transcript(client: httpx.AsyncClient, ctx: AppContext,
                                                                  runner: JobRunner) -> None:
    """lease を失った旧ワーカーの merge は書かない。書くと failed の merge ジョブを残したまま transcript が進み、要約ジョブまで作る（基本設計 §9.3）。"""
    # Arrange: merge ジョブを抱えたワーカーが落ち、回数切れで回収される
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    stale = await _expire_exhausted(ctx, "merge_transcript")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの merge が後から終わる
    await handlers.handle_merge(ctx, stale)
    # Assert: transcript の版は進まず、会議は transcribing のまま、要約ジョブも作らない
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert meeting is not None and (meeting.status, meeting.transcript_version) == ("transcribing", 0)
    assert "synthesize_minutes" not in types


async def test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired(client: httpx.AsyncClient, ctx: AppContext,
                                                                              runner: JobRunner) -> None:
    """要約をコミットした後、finish_job の前に lease が切れて回数も使い切っていても、回収せず会議を failed に戻さない（§14）。
    要約と同じトランザクションでジョブを completed にしている（repo.mark_job_committed）。"""
    # Arrange: 要約と会議の completed は書けたが、完了報告の前に lease が切れて回数も使い切った
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["synthesize_minutes"], now_ms())
        assert job is not None
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 0
    # Assert: ジョブは completed のままで、書き込み済みの要約と会議の completed も残る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        swept = repo.get_job(conn, job.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert swept is not None and swept.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert n == 1


async def test_vad_retry_after_committed_result_does_not_requeue_completed_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 runner: JobRunner) -> None:
    """VAD の結果をコミットした後に lease が切れて回数切れで回収され、その vad ジョブを再試行しても、完了済みの Chunk を queued に戻さない（§14）。"""
    # Arrange: VAD の結果は書けたが完了報告の前に止まり、その間に transcribe が完了した
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-slow", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers.handle_vad(ctx, vad)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (vad.id,))
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 利用者が failed の vad ジョブを再試行する
    assert (await client.post(f"/v1/jobs/{vad.id}/retry")).status_code == 200
    await runner.run_until_idle()
    # Assert: Chunk は completed のまま、会議は要約まで進む
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        meeting = repo.get_meeting(conn, "m-1")
    assert chunk is not None and chunk.stt_status == "completed"
    assert meeting is not None and meeting.status == "completed"


async def test_vad_expiring_after_its_committed_result_still_schedules_the_merge(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """最後の Chunk を無音と記録した後・完了の記録の前に、最後の試行の lease が切れても、merge を作って会議を進める。
    作らないと、後に終わる Chunk が無い会議は、利用者が vad を再試行するまで transcribing のまま止まる。"""
    # Arrange: VAD の結果（無音）はコミットしたが、完了報告の前に止まった
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    await finalize(client, "m-1", mic=1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-slow", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (vad.id,))
    published: list[dict[str, Any]] = []
    with monkeypatch.context() as m:
        m.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event["job"]) if event["type"] == "job" else None)
        # Act
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 作った merge もイベントで流し、会議は要約まで進む
    assert [(j["job_type"], j["status"]) for j in published] == [("vad_chunk", "failed"), ("merge_transcript", "pending")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def _interrupted_after_missing(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """録音が無くて job_type の最後の試行が missing を記録し、Runner が失敗を記録する前に落ちた状態を作る。"""
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    async with ctx.db.write() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        job = repo.lease_job(conn, "w-dead", [job_type], now_ms())
        assert chunk is not None and job is not None
        conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (job.id,))
    (ctx.settings.data_dir / chunk.local_path).unlink()
    with pytest.raises(InvalidAudioError):
        await handlers.HANDLERS[job_type](ctx, job)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status == "missing"
    return job


async def _expire(ctx: AppContext, job: Job) -> None:
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    await sweep_once(ctx.db, ctx.events)


@pytest.mark.parametrize("repair_first", [True, False], ids=["repair-then-sweep", "sweep-then-repair"])
@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_resumes_the_meeting_when_the_failing_worker_was_interrupted(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                  job_type: str, repair_first: bool) -> None:
    """missing を記録した最後の試行が、失敗の記録の前に落ちても、録音の修復で会議が進む。missing と失敗を別々に記録すると、修復の PUT は戻すジョブを
    見つけられず、後で lease 切れ（INTERNAL）として failed になったジョブは、もう一度の PUT でも戻らない。"""
    # Arrange
    job = await _interrupted_after_missing(client, ctx, runner, job_type)
    # Act
    if not repair_first:
        await _expire(ctx, job)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    if repair_first:
        await _expire(ctx, job)
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert meeting is not None and meeting.status == "completed"
    assert chunk is not None and (chunk.save_status, chunk.stt_status) == ("registered", "completed")


async def test_unreadable_chunk_can_be_excluded_when_the_failing_worker_was_interrupted(client: httpx.AsyncClient, ctx: AppContext,
                                                                                        runner: JobRunner) -> None:
    """録音を直せないときは、落ちた試行の STT も除外して先へ進める。Chunk が queued のまま残ると、除外しても merge が作られない。"""
    # Arrange
    await _interrupted_after_missing(client, ctx, runner, "transcribe_chunk")
    # Act
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
    assert meeting is not None and meeting.status == "completed"


async def test_exclusion_before_the_failure_record_is_kept(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """読めなかった STT を利用者が除外した後に、Runner が失敗を記録しても、除外したジョブを failed に戻さない（戻すと、後の merge がまた止まる）。"""
    # Arrange: ハンドラが失敗した直後に、除外が終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()

    async def fail_then_exclude(c: AppContext, job: Job) -> str | None:
        try:
            return await handlers.handle_transcribe(c, job)
        except InvalidAudioError:
            assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
            raise
    racing = JobRunner(ctx, {**handlers.HANDLERS, "transcribe_chunk": fail_then_exclude})
    # Act
    await racing.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        statuses = {j.job_type: j.status for j in repo.list_jobs(conn, "m-1")}
        meeting = repo.get_meeting(conn, "m-1")
    assert statuses["transcribe_chunk"] == "cancelled"
    assert meeting is not None and meeting.status == "completed"


@pytest.mark.parametrize(("started", "expected"), [(True, "transcribed"), (False, "completed")])
async def test_expired_summary_returns_the_meeting_to_a_readable_status(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        monkeypatch: pytest.MonkeyPatch, started: bool, expected: str) -> None:
    """要約の途中でワーカーが落ちて待機に戻ったら、会議も transcribed に戻す（Runner の後回しと同じ）。summarizing のままだと、走っていない要約を
    実行中と見せる。始める前（lease しただけ）に落ちた再生成では、会議の状態は変わっていないので触らない。"""
    # Arrange: 要約まで終えた会議の再生成
    await _seed(client, 1)
    await runner.run_until_idle()
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202

    async def lost(_ctx: AppContext, _job: Job) -> str | None:
        raise asyncio.CancelledError
    if started:
        losing = JobRunner(ctx, {"synthesize_minutes": lost})
        with pytest.raises(asyncio.CancelledError):
            await losing.run_once()
    async with ctx.db.write() as conn:
        if not started:
            assert repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms()) is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE job_type = 'synthesize_minutes'")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == expected
    assert [e["status"] for e in published if e["type"] == "meeting_status"] == [expected]


async def _two_silent_chunks(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """2 つの Chunk が無音と判定され、版 1 の transcript と要約まで終えた会議。手動 STT を受け付けられる。"""
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await _seed(client, 2)
    await runner.run_until_idle()


async def _transcribe_silent(client: httpx.AsyncClient, seq: int) -> str:
    r = await client.post(f"/v1/meetings/m-1/chunks/mic/{seq}/transcribe")
    assert r.status_code == 202
    return str(r.json()["jobId"])


def _merges(ctx: AppContext) -> list[Job]:
    with ctx.db.read() as conn:
        return [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]


@pytest.mark.parametrize("stt_ends", ["retrying", "failed"])
async def test_waiting_merge_does_not_start_while_a_chunk_is_unfinished(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch, stt_ends: str) -> None:
    """待機中の merge は、後から受け付けた手動 STT が終わるまで始めない。始めると、その Chunk を欠いた版を公開する。"""
    # Arrange: 1 つ目の手動 STT で merge が待機に入った後、2 つ目の手動 STT を受け付け、その STT が失敗する
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    only_stt = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(only_stt, "allowed_types", lambda: ["transcribe_chunk"])
    assert await only_stt.run_once()
    second = await _transcribe_silent(client, 1)
    assert [j.status for j in _merges(ctx)] == ["pending"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = ? WHERE id = ?", (5 if stt_ends == "retrying" else 1, second))
    stt_provider.fail_first = JobError("stt failed")
    # Act: 待つ間、merge を取っては戻すことも繰り返さない
    ran = await runner.run_until_idle(max_jobs=20)
    # Assert
    with ctx.db.read() as conn:
        assert ran == 1
        assert repo.get_job(conn, second).status == stt_ends
        assert repo.get_meeting(conn, "m-1").transcript_version == 1
    # Act / Assert: STT が終われば、両方の Chunk を載せて 1 回だけ版を上げる
    if stt_ends == "failed":
        assert (await client.post(f"/v1/jobs/{second}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert transcript["transcriptVersion"] == 2
    assert {s["chunkSequenceNo"] for s in transcript["segments"]} == {0, 1}


async def test_excluding_the_unfinished_chunk_lets_the_waiting_merge_start(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                           stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """待っていた merge は、失敗した Chunk を利用者が除外すれば進む（除外は merge を作り直さない。待機の行が既にある）。"""
    # Arrange
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    only_stt = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(only_stt, "allowed_types", lambda: ["transcribe_chunk"])
    assert await only_stt.run_once()
    second = await _transcribe_silent(client, 1)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE id = ?", (second,))
    stt_provider.fail_first = JobError("stt failed")
    await runner.run_until_idle()
    # Act
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert transcript["transcriptVersion"] == 2
    assert {s["chunkSequenceNo"] for s in transcript["segments"]} == {0}


async def test_leased_merge_waits_for_a_chunk_requested_before_it_writes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """lease した後・書き込む前に手動 STT を受け付けた merge は、その Chunk を欠いた版を書かずに待機へ戻る。"""
    # Arrange
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    real_merge = handlers.HANDLERS["merge_transcript"]
    requested = False

    async def request_then_merge(c: AppContext, job: Job) -> str | None:
        nonlocal requested
        if not requested:
            requested = True
            await _transcribe_silent(client, 1)
        return await real_merge(c, job)
    racing = JobRunner(ctx, {**handlers.HANDLERS, "merge_transcript": request_then_merge})
    # Act
    await racing.run_until_idle()
    # Assert: 版は 1 回だけ上がり、両方の Chunk が載る。試行回数も使わない
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert requested
    assert transcript["transcriptVersion"] == 2
    assert {s["chunkSequenceNo"] for s in transcript["segments"]} == {0, 1}
    assert [(j.status, j.attempts) for j in _merges(ctx)] == [("completed", 1)]


async def test_removing_the_merge_without_a_replacement_publishes_the_whole_list(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の完了が終わった merge の行を消し、ほかの Chunk を待つので作り直せないときは、今の全件を流す。流さないと、消えた merge が画面に残る。"""
    # Arrange: merge の実行中に 2 つの手動 STT を受け付け（実行中の merge は消せない）、その merge が終わる
    await _two_silent_chunks(client, ctx, runner)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'processing' WHERE job_type = 'merge_transcript'")
    for seq in range(2):
        await _transcribe_silent(client, seq)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'completed' WHERE job_type = 'merge_transcript'")
    [merge] = _merges(ctx)
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act: 1 つ目の STT だけが終わる
    monkeypatch.setattr(runner, "allowed_types", lambda: ["transcribe_chunk"])
    assert await runner.run_once()
    # Assert
    assert _merges(ctx) == []
    lists = [[j["id"] for j in e["jobs"]] for e in published if e["type"] == "jobs"]
    assert len(lists) == 1
    assert merge.id not in lists[0]
    assert len(lists[0]) == 5          # vad 2 件・STT 2 件・要約


@pytest.mark.parametrize("ended_by", ["failure", "lease-expired"])
async def test_failed_merge_removed_without_a_replacement_publishes_the_whole_list(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                  stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch,
                                                                                  ended_by: str) -> None:
    """failed になった merge の行を入れ替え待ちの撮り直しのために消しても、ほかの Chunk を待つので作り直せないことがある。失敗を流した後に
    今の全件も流す。流さないと、もう無い merge が失敗のまま画面に残り、再試行もできない。"""
    # Arrange: merge の間に撮り直しが置かれ、別の Chunk の STT がまだ残っている
    leased = await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    async with ctx.db.write() as conn:
        [chunk] = repo.list_chunks(conn, "m-1")
        repo.upsert_chunk(conn, chunk.model_copy(update={"id": "c-waiting", "sequence_no": 1, "stt_status": "queued"}))
        merge = repo.get_job(conn, leased.id)
    assert merge is not None
    runner.owner = "w-merge"
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    if ended_by == "failure":
        await runner._on_failure(merge, JobError("merge crashed"), 0)
    else:
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 失敗 → 全件の順
    assert _merges(ctx) == []
    seen = [(e["type"], [j["id"] for j in e["jobs"]] if e["type"] == "jobs" else e["job"]["id"]) for e in published if e["type"] in ("job", "jobs")]
    with ctx.db.read() as conn:
        assert seen == [("job", merge.id), ("jobs", [j.id for j in repo.list_jobs(conn, "m-1")])]


async def test_downgrade_advances_updated_at_of_the_waiting_jobs_it_changes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """モデルを落としたときの一括更新も updated_at を進める。進めないと、落とす前に読んだ一覧と区別できず、後から届いた古い応答が画面の新しいモデルを戻す。"""
    # Arrange: 2 件目は待機中
    await _seed(client, 2)
    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        running = repo.lease_job(conn, runner.owner, ["transcribe_chunk"], now_ms())
        assert running is not None
        conn.execute("UPDATE processing_jobs SET updated_at = ? WHERE status = 'pending'", (now_ms() + 3_600_000,))
        [before] = [j for j in repo.list_jobs(conn, "m-1") if j.status == "pending"]
    # Act
    await runner._on_failure(running, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, before.id)
    assert (before.model_name, after.model_name) == ("small", "base")
    assert after.updated_at == before.updated_at + 1
