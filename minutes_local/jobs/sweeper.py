# minutes_local/jobs/sweeper.py
"""lease 期限切れジョブの回収。起動時と 30 秒ごと。基本設計 §9.3。起動時には確定済みで止まった会議も回収する。"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path

from ..db import repo
from ..db.connection import Database, now_ms
from ..db.models import AudioChunk, Job, Meeting
from . import pipeline
from .events import EventBroker, jobs_event
from .handlers import _read_off_loop
from .retry import JobTimeoutError

log = logging.getLogger(__name__)

SWEEP_INTERVAL_S = 30.0

FailureHandler = Callable[[sqlite3.Connection, Job], str | None]
"""failed で確定したジョブの後続処理。既定は pipeline.on_job_failed。Phase 3 は、話者分離が有効かを渡すために差し替える。"""

# 起動時の照合（resume_finalized）の読み取りの枠。ジョブの枠（handlers._read_slots）と分け、止まった照合が VAD・STT の読み取りの枠を埋めないようにする。
# 普段同時に読むのは 1 件だけ。2 にして、読み取りの止まるファイルが 1 つあっても、残りの会議を確かめられるようにする。
# 記憶装置ごと止まっていれば、枠が尽きた後は読み始めない（起動が待つのは handlers.CHUNK_READ_TIMEOUT_S × この数まで）
RESUME_READ_MAX_WORKERS = 2
_resume_read_slots = threading.BoundedSemaphore(RESUME_READ_MAX_WORKERS)


async def resume_finalized(db: Database, data_dir: Path) -> int:
    """status が finalized のまま止まった会議に vad_chunk を作り、パイプラインを始める。起動時に 1 回呼ぶ。戻り値は始めた会議数。

    Phase 2 の finalize は finalized への遷移と on_finalized（transcribing への遷移）を 1 トランザクションで行うので、
    finalized が残るのは Phase 1 のサーバーで確定した会議（移行した DB）と、Phase 3 の doctor --rebuild が復元した会議だけ。
    finalize の再送は確定済みの会議にジョブを作らない（冪等）ので、ここで拾わないと処理されないまま残る。
    on_finalized は transcribing に進めるので 2 回目の起動では拾わない。insert_job は既存ジョブを作り直さない（冪等）。
    始める前に finalize と同じ規則（source ごとの連番の連続、pipeline.chunk_file_intact）で登録済みファイルを照合する。
    欠損・破損があれば始めず finalized のまま残す（失敗する vad ジョブで止めない。ファイルを直せば次の起動で拾う）。
    sha256 の計算は書き込みロックの外で行い、ロック下では状態だけ確かめ直す。
    読み取りはイベントループの外で行い、止まれば打ち切る（_chunks_intact）。打ち切った会議も finalized のまま残し、次の起動で拾う。
    """
    with db.read() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM meetings WHERE status = 'finalized' ORDER BY id").fetchall()]
        chunks_of = {meeting_id: repo.list_chunks(conn, meeting_id) for meeting_id in ids}
    intact = [meeting_id for meeting_id in ids if await _chunks_intact(data_dir, chunks_of[meeting_id])]
    resumed = 0
    async with db.write() as conn:
        for meeting_id in intact:
            current = repo.get_meeting(conn, meeting_id)
            if current is None or current.status != "finalized":
                continue
            pipeline.on_finalized(conn, meeting_id)
            resumed += 1
        if len(intact) < len(ids):
            repo.record_metric(conn, "resume_finalized_skipped", len(ids) - len(intact))
    return resumed


async def _chunks_intact(data_dir: Path, chunks: list[AudioChunk]) -> bool:
    """会議の登録済みファイルがそろっていて無事か。最初の欠損・破損・打ち切りで終える。

    ファイルは、ジョブと同じくイベントループの外のデーモンのスレッドで読む（handlers._read_off_loop）。ループで読むと、止まった記憶装置
    （取り外し中など）でサーバーがいつまでも起動しない。打ち切り・枠が無いとき（JobTimeoutError）は、無事か分からないので始めない（欠損とも記録しない）
    """
    for source in ("mic", "system"):
        seqs = sorted(c.sequence_no for c in chunks if c.source == source)
        if seqs != list(range(len(seqs))):
            return False
    for c in chunks:
        try:
            if not await _read_off_loop(partial(pipeline.chunk_file_intact, data_dir, c), c.id, _resume_read_slots):
                return False
        except JobTimeoutError as e:
            log.warning("meeting %s stays finalized until the next start: %s", c.meeting_id, e)
            return False
    return True


def _fail_exhausted(conn: sqlite3.Connection, now: int) -> tuple[list[Job], list[Job]]:
    """lease が切れ、試行回数も使い切ったジョブを failed にする。戻り値は（failed にしたもの, 落とした後のモデルの再試行に戻したもの）。

    戻すのは、最後の試行の間に会議のモデルが落とされた STT だけ（Runner._settle_failed と同じ規則。pipeline.retry_on_smaller_model）。
    行に model_name の無いジョブ（手動 STT）は、試行が控えたモデル（repo.record_attempt_stt_model）で比べる
    """
    failed: list[Job] = []
    resumed: list[Job] = []
    for job in repo.fail_exhausted_expired(conn, now):
        waiting = pipeline.retry_on_smaller_model(conn, job, job.model_name or repo.attempt_stt_model(conn, job.id), now)
        if waiting is None:
            failed.append(job)
        else:
            resumed.append(waiting)
    return failed, resumed


async def sweep_once(db: Database, events: EventBroker, on_failed: FailureHandler | None = None) -> int:
    """lease が切れたジョブを回収する。戻り値は回収した件数（待機に戻した数 + 回数切れで failed にした数）。"""
    async with db.write() as conn:
        now = now_ms()
        # 要約は、合成に使った版（handle_summary が控える）から transcript が進んでいれば古い版に対する試行なので、回数切れでも
        # failed にせず、同じ行を pending に戻す（requeue_job。試行回数は戻す。§12.7。Runner._on_failure の版の比較と同じ）。
        # failed にすると会議も failed になり、新しい版の要約は利用者が再試行するまで作られない。lease を外す前（下の 2 つより先）に
        # 戻す（requeue_job は lease の所有者と attempts で行を選ぶ）。版が同じなら下の規則どおり回数を数える
        stale: list[Job] = []
        for job in repo.list_expired_stale_summaries(conn, now):
            if repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts):
                requeued_job = repo.get_job(conn, job.id)
                if requeued_job is not None:
                    stale.append(requeued_job)
        # 回数を使い切ったものは pending に戻さず failed にする（落ち続けるジョブを永久に実行しない。§8 fail_exhausted_expired）
        exhausted, downgraded = _fail_exhausted(conn, now)
        followups: list[Job] = []   # on_job_failed が作ったジョブ（merge など）。行はトランザクションの中で読む
        shrunk: set[str] = set()    # on_job_failed が failed の行を消し、同じ種別の行を作り直さなかった会議（ほかの Chunk を待つ merge）
        for job in exhausted:
            followup_id = (on_failed or pipeline.on_job_failed)(conn, job)
            followup = repo.get_job(conn, followup_id) if followup_id is not None else None
            if followup is not None:
                followups.append(followup)
            if repo.get_job(conn, job.id) is None and (followup is None or followup.job_type != job.job_type):
                shrunk.add(job.meeting_id)
        expired = repo.sweep_expired(conn, now)
        for job in expired:
            if job.job_type == "synthesize_minutes":
                _defer_summary(conn, job.meeting_id)
        requeued = stale + downgraded + expired
        if requeued or exhausted:
            repo.record_metric(conn, "lease_expired", len(requeued) + len(exhausted))
        if exhausted:
            repo.record_metric(conn, "lease_expired_exhausted", len(exhausted))
        # 流す内容はトランザクションの中で確定させる。コミット後に読み直すと、読み取りの失敗でイベントが失われ、
        # 次の周は回収済みのジョブを選ばないので二度と流れない。ジョブは更新した後の行（on_job_failed は回収したジョブの行を変えない）と、
        # on_job_failed が作ったジョブ（流さないと lease されるまで pending の行がイベントに出ない）
        jobs = exhausted + requeued + followups
        meetings = {j.meeting_id: repo.get_meeting(conn, j.meeting_id) for j in jobs}
        lists = {meeting_id: jobs_event(conn, meeting_id) for meeting_id in shrunk}
    # 配信はコミットの後。トランザクションの中で流すと、受け取ったブラウザの GET /jobs が回収前の状態を読む
    _publish(events, jobs, meetings)
    for meeting_id, event in lists.items():
        events.publish(meeting_id, event)      # 消えた行の失敗（上の job）の後に流し、画面のジョブを今の全件に置き換えさせる
    return len(requeued) + len(exhausted)


def _defer_summary(conn: sqlite3.Connection, meeting_id: str) -> None:
    """待機に戻した要約の会議を、Runner の後回しと同じく transcribed に戻す。summarizing のままだと、走っていない要約を実行中と見せる。

    summarizing でなければ触らない：lease しただけで始まっていない試行（再生成なら completed などのまま）と、途中で merge が進めた会議
    """
    meeting = repo.get_meeting(conn, meeting_id)
    if meeting is not None and meeting.status == "summarizing":
        pipeline.on_summary_deferred(conn, meeting_id)


def _publish(events: EventBroker, jobs: list[Job], meetings: dict[str, Meeting | None]) -> None:
    """回収したジョブと会議の状態を、Runner._job_events と同じ形で流す。会議の状態は会議ごとに 1 回。"""
    for job in jobs:
        events.publish(job.meeting_id, {"type": "job", "job": job.model_dump()})
    for meeting_id, meeting in meetings.items():
        if meeting is not None:
            events.publish(meeting_id, {"type": "meeting_status", "status": meeting.status})


async def run_forever(db: Database, events: EventBroker, stop: asyncio.Event, interval_s: float = SWEEP_INTERVAL_S,
                      on_failed: FailureHandler | None = None) -> None:
    sweep = sweep_once if on_failed is None else partial(sweep_once, on_failed=on_failed)
    while not stop.is_set():
        try:
            await sweep(db, events)
        except Exception:  # noqa: BLE001
            # 1 回の失敗（DB のロックなど）でループを終わらせない。終わると、落ちたワーカーの lease が回収されなくなる
            log.exception("sweeper iteration failed; retrying")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
        except asyncio.TimeoutError:
            pass
