# minutes_local/jobs/runner.py
"""lease 取得 → ハンドラ実行 → 完了/retry/failed の記録。基本設計 §9.1〜§9.4。"""
from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ..db import repo
from ..db.connection import now_ms
from ..db.models import Job
from ..hw.tiers import STT_DOWNGRADE_ORDER, downgrade_stt, is_smaller_stt
from . import pipeline
from .context import AppContext
from .events import jobs_event
from .retry import JobError, backoff_ms, decide, normalize_exception
from .selection import may_overlap

log = logging.getLogger(__name__)

Handler = Callable[[AppContext, Job], Awaitable[str | None]]
"""ハンドラは成功時に None（または使用モデル名）を返し、失敗時に JobError を送出する。"""

JobEvent = tuple[str, dict[str, Any]]
"""流すイベント（会議 ID, イベント）。書き込みトランザクションの中で組み立て、コミットの後に流す（JobRunner._job_events）。"""

HEARTBEAT_INTERVAL_S = 60.0
LEASE_MS = 300_000
STT_JOB_TYPES = ("transcribe_chunk",)


class JobRunner:
    def __init__(self, ctx: AppContext, handlers: dict[str, Handler], worker_index: int = 0) -> None:
        self.ctx = ctx
        self.handlers = handlers
        self.owner = f"{os.getpid()}:{worker_index}"
        self._stop = asyncio.Event()

    # ---- 排他規則（基本設計 §5.2） ----

    def allowed_types(self) -> list[str]:
        """重ねない設定では、STT と要約を双方向に排他にする。要約の側だけを止めると、要約の途中で始まった STT が同じ GPU に載る。
        重ねてよいかは、実行中・これから lease するジョブが実際に読む STT モデルで決める（selection.may_overlap）。
        run_once が lease と同じ書き込みロックの中で呼ぶので、判定と lease の間に別の Runner の lease は入らない。
        実行中かは、行に加えて実行中のハンドラ（ctx.stt_in_flight・ctx.summary_in_flight）でも見る。行が消えた・待機に戻った試行も、抜けるまで GPU を使う。"""
        types = ["vad_chunk", "merge_transcript"]
        with self.ctx.db.read() as conn:
            stt_running = repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + self.ctx.stt_in_flight
            summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + self.ctx.summary_in_flight
            overlap = may_overlap(self.ctx, repo.active_stt_models(conn, now_ms()))
        if summary_running == 0 or overlap:
            types.append("transcribe_chunk")
        if stt_running == 0 or overlap:
            types.append("synthesize_minutes")
        return types

    def _release_idle_stt_models(self, conn: sqlite3.Connection) -> None:
        """重ねない要約を始める前に、待機中の STT のワーカーが抱えるモデルを手放す。ワーカーはジョブが終わってもモデルを抱えたままなので、
        STT が終わるのを待つだけでは LLM の分のメモリが空かない。run_once が lease と同じ書き込みロックの中で呼ぶので、STT は割り込まない。
        走っている STT があれば何もしない（重ねてよいと判定して lease した要約。判定の後に再試行の時刻が来た STT で、判定が変わることがある）。
        行が消えた試行（ctx.stt_in_flight）も数える（止めると推論を巻き込む）"""
        if repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + self.ctx.stt_in_flight > 0:
            return
        if not may_overlap(self.ctx, repo.active_stt_models(conn, now_ms())):
            self.ctx.stt.release_models()

    # ---- 1 件実行 ----

    async def run_once(self) -> bool:
        """1 件 lease して実行する。実行したら True、対象なしなら False。"""
        now = now_ms()
        async with self.ctx.db.write() as conn:
            job = repo.lease_job(conn, self.owner, self.allowed_types(), now, LEASE_MS)
            if job is not None:
                job = self._follow_downgrade(conn, job)
                if job.job_type == "synthesize_minutes":
                    self._release_idle_stt_models(conn)
        if job is None:
            return False
        await self._execute(job)
        return True

    async def run_until_idle(self, max_jobs: int = 10_000) -> int:
        """テストと finalize 直後の同期実行用。対象がなくなるまで回す。"""
        n = 0
        while n < max_jobs and await self.run_once():
            n += 1
        return n

    async def run_forever(self, idle_sleep_s: float = 1.0) -> None:
        while not self._stop.is_set():
            try:
                ran = await self.run_once()
            except Exception:  # noqa: BLE001
                # ハンドラの例外は _execute が JobError にして記録する。ここへ来るのは lease や結果の記録そのものの失敗
                # （DB のロック・ディスク満杯）。ループを終わらせると、サーバーは Chunk を受け取り続けるのに以後のジョブが
                # 1 件も動かない。lease したままのジョブは Sweeper が期限切れで回収する
                log.exception("job runner iteration failed; retrying")
                ran = False
            if not ran:
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=idle_sleep_s)
                except asyncio.TimeoutError:
                    pass

    def stop(self) -> None:
        self._stop.set()

    # ---- 内部 ----

    async def _execute(self, job: Job) -> None:
        handler = self.handlers.get(job.job_type)
        if handler is None:
            async with self.ctx.db.write() as conn:
                repo.finish_job(conn, job.id, self.owner, job.attempts, "failed", error_class="INTERNAL",
                                last_error=f"no handler for {job.job_type}")
            return

        async with self.ctx.db.write() as conn:
            if not repo.mark_processing(conn, job.id, self.owner, job.model_name):
                return  # Sweeper に回収済み
            if job.job_type == "synthesize_minutes":
                pipeline.on_summary_started(conn, job.meeting_id)
            # 流す行はこのトランザクションの中で読んで確定する（_job_events）。コミットの後に読み直すと、その読み取りの失敗で
            # ハンドラもハートビートも始まらず、ジョブは lease 切れまで止まって試行を 1 回失う
            processing_events = self._job_events(conn, job.id)
        self._publish(processing_events)

        hb = asyncio.create_task(self._heartbeat(job.id))
        started = time.monotonic()
        try:
            model_used = await self._run_handler(handler, job)
        except BaseException as exc:  # noqa: BLE001 - JobError に正規化して記録する
            hb.cancel()
            if isinstance(exc, asyncio.CancelledError):
                raise
            err = normalize_exception(exc)
            try:
                await self._on_failure(job, err, int((time.monotonic() - started) * 1000))
            except Exception:
                # 録音を読めなかった失敗は、ハンドラが failed をコミット済み（repo.mark_job_unreadable）。下の完了の記録の失敗と同じく、ここで流す
                if err.error_class == "INVALID_AUDIO":
                    self._publish_job(job.id)
                raise
            return
        hb.cancel()
        duration = int((time.monotonic() - started) * 1000)
        removed: Job | None = None   # 下で消した完了済みの行の控え（消した後は読み直せない）
        followup: str | None = None  # この完了処理で作った・作り直したジョブの id
        try:
            async with self.ctx.db.write() as conn:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, "completed", duration_ms=duration)
                if ok and model_used is not None:
                    conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (model_used, job.id))
                if ok and job.job_type in ("vad_chunk", "transcribe_chunk"):
                    # 自分自身が processing のままではハンドラ内の ensure_merge_job が成立しないため、完了確定後に再判定する。
                    # 作った merge は下で流す（流さないと lease されるまで pending の行がイベントに出ない）
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id)
                if ok and job.job_type == "merge_transcript" and repo.has_replacements(conn, job.meeting_id):
                    # merge の書き込みのコミット後に置いた撮り直しは、この merge では入れ替わっていない。handle_merge が結果と一緒に
                    # completed にする（repo.mark_job_committed）ので、撮り直しの完了がこの行を消して merge を作り直し、ok は False になる。
                    # ここには来ないはずだが、入れ替え待ちを残したまま終えないよう、念のため作り直す。
                    # 消す前に完了を記録した行を控える。消した後は行を引けず、完了のイベントが流れない
                    removed = repo.get_job(conn, job.id)
                    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id)
                # 流す行は、後続のジョブを作った後（会議の状態が決まった後）にこのトランザクションの中で読んで確定する
                events = self._settled_events(conn, job, removed, followup)
        except Exception:
            # STT・merge・要約は、ハンドラが結果と一緒に completed をコミット済み（repo.mark_job_committed）。この記録が失敗しても行は
            # Sweeper の対象にならず、ここで流さないと完了のイベントがどこからも流れない（画面が processing・summarizing のまま止まる）。
            # このトランザクションはロールバックしたので、中で読んだ行は使えず、読み直した行を流す（_publish_job）。
            # 失敗は隠さず、そのまま送出する
            if job.job_type in ("transcribe_chunk", "merge_transcript", "synthesize_minutes"):
                self._publish_job(job.id)
            raise
        # どちらもコミットの後に流す（コミット前に流すと、購読側が読み直したときに行がまだない・ロールバックで消える）
        self._publish(events)

    async def _run_handler(self, handler: Handler, job: Job) -> str | None:
        """ハンドラを実行する。STT と要約は、抜けるまで ctx.stt_in_flight・ctx.summary_in_flight に数える（allowed_types がもう片方を lease しない）。"""
        stt, summary = int(job.job_type in STT_JOB_TYPES), int(job.job_type == "synthesize_minutes")
        self.ctx.stt_in_flight += stt
        self.ctx.summary_in_flight += summary
        try:
            return await handler(self.ctx, job)
        finally:
            self.ctx.stt_in_flight -= stt
            self.ctx.summary_in_flight -= summary

    async def _on_failure(self, job: Job, err: JobError, duration_ms: int) -> None:
        now = now_ms()
        d = decide(err, job.attempts, job.max_attempts, now)
        followup: str | None = None  # 失敗の後続処理で作ったジョブの id（入れ替え待ちの撮り直しを公開する merge）
        removed: Job | None = None   # 後続処理が消した failed の行の控え（消した後は読み直せない）
        async with self.ctx.db.write() as conn:
            # 要約の失敗は、合成に使った版（handle_summary が付ける）と今の版を、この記録と同じトランザクションで比べる。
            # 進んでいれば古い版に対する失敗なので記録せず、同じ行を pending に戻す（requeue_job。試行回数は戻す。§12.7）。
            # lease を失っていれば requeue_job も finish_job も 0 行で、何も書かない
            requeued = self._input_advanced(conn, job, err) and repo.requeue_job(conn, job.id, self.owner, job.attempts)
            if not requeued:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, d.next_status, error_class=err.error_class,
                                     last_error=err.message[:2000], next_run_at=d.next_run_at, duration_ms=duration_ms)
                if not ok:
                    return  # 旧ワーカーの報告は無視（基本設計 §9.3）
                if not d.consume_attempt:
                    conn.execute("UPDATE processing_jobs SET attempts = attempts - 1 WHERE id = ?", (job.id,))
                ran_with = err.stt_model or job.model_name
                if err.error_class == "OOM" and job.job_type == "transcribe_chunk":
                    self._downgrade_stt(conn, job, ran_with)
                if d.next_status == "failed":
                    followup, removed = self._settle_failed(conn, job, err, ran_with, now)
                elif job.job_type == "synthesize_minutes":
                    # Ollama 未起動等で待機に戻る：transcript は閲覧可能な transcribed に戻す（基本設計 §26.4）
                    pipeline.on_summary_deferred(conn, job.meeting_id)
                repo.record_metric(conn, f"job_error_{err.error_class.lower()}", 1, meeting_id=job.meeting_id)
            # 完了時と同じく、流す行は後続処理の後にこのトランザクションの中で読んで確定する
            events = self._settled_events(conn, job, removed, followup)
        # 完了時と同じく、どちらもコミットの後に流す
        self._publish(events)

    @staticmethod
    def _settle_failed(conn, job: Job, err: JobError, ran_with: str | None, now: int) -> tuple[str | None, Job | None]:  # type: ignore[no-untyped-def]
        """failed と記録したジョブの後続処理。_on_failure の書き込みトランザクションの中で、モデルを落とした後（_downgrade_stt）に呼ぶ。

        戻り値は（後続処理で作ったジョブの id, 後続処理が消した failed の行の控え）。流すのは呼び出し側がコミットの後に行う。
        再試行できる失敗の回数切れで、会議のモデルが使ったモデル（ran_with）より小さければ、failed にせずにそのモデルで続ける。
        """
        if err.retryable and pipeline.retry_on_smaller_model(conn, job, ran_with, now + backoff_ms(job.attempts)) is not None:
            return None, None
        # merge の失敗では、後続処理が failed の行を消して作り直すことがある（rerun_merge_for_staged）。消す前に控え、
        # 消えていれば控えを流す。消した後は行を引けず、失敗のイベントが流れない（完了時と同じ）
        failed_row = repo.get_job(conn, job.id)
        followup = pipeline.on_job_failed(conn, job)
        return followup, failed_row if repo.get_job(conn, job.id) is None else None

    @staticmethod
    def _input_advanced(conn, job: Job, err: JobError) -> bool:  # type: ignore[no-untyped-def]
        """ハンドラが失敗に付けた入力の transcript の版（handle_summary）が、今の会議の版と違うか。付いていなければ False。"""
        if err.input_transcript_version is None:
            return False
        current = repo.get_meeting(conn, job.meeting_id)
        return current is not None and current.transcript_version != err.input_transcript_version

    def _downgrade_stt(self, conn, job: Job, ran_with: str | None) -> None:  # type: ignore[no-untyped-def]
        """会議単位でモデルを 1 段落とす（基本設計 §7.3）。ran_with は失敗したジョブが使ったモデル（ハンドラが失敗に付けた
        stt_model。無ければ lease 時点の model_name。手動 STT のジョブは model_name が無い）。

        落とすのは「モデル 1 つにつき 1 段」。同じモデルで並行して走っていた 2 件がどちらも OOM になっても、
        2 件目は既に落とした後なので会議のモデルを変えない（失敗 1 件につき 1 段にすると small → tiny まで落ちる）。
        ただし 2 件目のジョブの行には前のモデルが残っている（1 件目の一括更新のときは実行中だった）ので、落とした後のモデルに合わせる。
        会議のモデルが未記録なら ran_with から落とす。今の設定で選んだモデルは、ジョブを作った後に変わっていることがある。
        落とす先は配置済みのモデルに限る（未配置の段を選ぶと MODEL_MISSING で待ち続ける）。
        """
        meeting_id = job.meeting_id
        m = repo.get_meeting(conn, meeting_id)
        current = (m.stt_model_used if m else None) or ran_with or (self.ctx.models.stt.name if self.ctx.models.stt else None)
        if current is None:
            return
        if ran_with is not None and ran_with != current:
            if is_smaller_stt(current, ran_with):       # 会議のモデルの方が大きければ合わせない（もう一度 OOM になる）
                conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ? AND status IN ('pending','retrying')", (current, job.id))
            return
        nxt = downgrade_stt(current)
        while nxt is not None and nxt not in self.ctx.models.installed_stt:
            nxt = downgrade_stt(nxt)
        if nxt is None:
            return
        repo.update_meeting(conn, meeting_id, stt_model_used=nxt)
        # 落とした後のモデルより小さいモデルで待っているジョブ（設定を変えた後に作ったもの）は、大きい方へ変えない
        larger = STT_DOWNGRADE_ORDER[:STT_DOWNGRADE_ORDER.index(nxt)]
        # updated_at も進める。画面は updated_at の古い行だけを捨てるので、同じ値だと、更新の前に読んだ応答の後着が新しいモデルを前に戻す
        conn.execute(
            f"""UPDATE processing_jobs SET model_name = ?, updated_at = MAX(updated_at + 1, ?)
                WHERE meeting_id = ? AND job_type = 'transcribe_chunk' AND status IN ('pending','retrying')
                AND (model_name IS NULL OR model_name IN ({','.join('?' for _ in larger)}))""",
            (nxt, now_ms(), meeting_id, *larger),
        )
        repo.record_metric(conn, "stt_downgrade", 1, model_name=nxt, meeting_id=meeting_id)

    @staticmethod
    def _follow_downgrade(conn, job: Job) -> Job:  # type: ignore[no-untyped-def]
        """会議のモデルが落とされていれば、lease した STT のジョブもそのモデルに合わせる（基本設計 §7.3）。run_once が lease と同じトランザクションで呼ぶ。

        落としたときの一括更新（_downgrade_stt）は待機中の行だけを変える。そのとき実行中・failed だったジョブは、lease 切れの回収（Sweeper）・
        OOM 以外の失敗・利用者の再試行で、前のモデルのまま待機に戻る。戻す側で合わせると経路ごとに漏れるので、次に使うここで合わせる。
        会議のモデルの方が大きければ合わせない（_downgrade_stt と同じ）。model_name の無いジョブ（手動 STT）は、ハンドラが会議のモデルで走らせる
        """
        if job.job_type not in STT_JOB_TYPES or job.model_name is None:
            return job
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, job.model_name):
            return job
        conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (meeting.stt_model_used, job.id))
        return job.model_copy(update={"model_name": meeting.stt_model_used})

    async def _heartbeat(self, job_id: str) -> None:
        """lease を延長し続ける。終わらせるのは取り消し（_execute）だけで、CancelledError は捕まえずにそのまま通す。"""
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
            try:
                async with self.ctx.db.write() as conn:
                    repo.heartbeat_job(conn, job_id, self.owner, now_ms(), LEASE_MS)
            except sqlite3.Error:
                # DB のロック・ディスク満杯。1 回の失敗でやめると、走っているジョブの lease が切れて Sweeper が戻し、二重に実行される。
                # lease は延長の間隔より長い（LEASE_MS）ので、次の周の延長で間に合う
                log.exception("lease renewal for job %s failed; retrying", job_id)

    @staticmethod
    def _job_events(conn, job_id: str, *, removed: Job | None = None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """流す job と meeting_status を、書き込みトランザクションの接続で読んで組み立てる（流すのはコミットの後に _publish で）。

        コミットの後に別の接続で読み直さない（§14 の Sweeper と同じ）。読み直しが失敗すると、開始ではハンドラもハートビートも
        始まらずに lease 切れまで止まり（試行を 1 回失う）、完了・失敗ではイベントが二度と流れない（画面は processing のまま）。
        removed はこのトランザクションで消した行の控え（消した行は読み直せないので控えを流す）。
        """
        job = removed if removed is not None else repo.get_job(conn, job_id)
        if job is None:
            return []
        events: list[JobEvent] = [(job.meeting_id, {"type": "job", "job": job.model_dump()})]
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is not None:
            events.append((job.meeting_id, {"type": "meeting_status", "status": meeting.status}))
        return events

    def _settled_events(self, conn, job: Job, removed: Job | None, followup: str | None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """完了・失敗を記録したジョブと、後続処理で作ったジョブ（followup）のイベント。removed は後続処理が消した行の控え。

        行を消したのに同じ種別の行を作り直さなかったとき（ほかの Chunk を待つ merge）は、今の全件も流す。画面が前の行を入れ替えるのは、同じ種別の
        新しい行が届いたときだけなので、消えた行の控えだけを流すと、もう無い merge が残る
        """
        events = self._job_events(conn, job.id, removed=removed)
        created = repo.get_job(conn, followup) if followup is not None else None
        if created is not None:
            events += self._job_events(conn, created.id)
        if removed is not None and (created is None or created.job_type != removed.job_type):
            events.append((job.meeting_id, jobs_event(conn, job.meeting_id)))
        return events

    def _publish(self, events: list[JobEvent]) -> None:
        """_job_events で確定したイベントを流す。DB を読まない。"""
        for meeting_id, event in events:
            self.ctx.events.publish(meeting_id, event)

    def _publish_job(self, job_id: str) -> None:
        """コミットの後に読み直して流す。ハンドラが結果（STT・merge・要約の完了、録音を読めなかった失敗）をコミットした後に、Runner の記録が失敗した
        経路（_execute）だけが使う。その記録のトランザクションはロールバックしたので、中で読んだ行は使えない。"""
        try:
            with self.ctx.db.read() as conn:
                events = self._job_events(conn, job_id)
            self._publish(events)
        except Exception:  # noqa: BLE001  元の失敗（呼び出し側が送出する）を配信の失敗で置き換えない
            log.exception("publishing the committed job failed")
