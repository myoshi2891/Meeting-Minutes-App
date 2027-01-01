# minutes_local/jobs/handlers.py
"""vad_chunk / transcribe_chunk / merge_transcript / synthesize_minutes。"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import suppress
from typing import TypeVar

import anyio

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job, Segment, SummaryVersion
from ..llm.caveats import caveats_for
from ..llm.map_reduce import synthesize
from ..llm.prompts import PROMPT_VERSION
from ..llm.schema import MeetingSummary, SummaryValidationReport
from ..llm.validate import SegmentIndex, validate
from ..merge.merger import format_for_llm, render_lines, run_merge
from ..merge.normalize import normalize
from ..stt.confidence import confidence
from ..stt.overlap import build_input, to_absolute
from ..stt.provider import STTRequest
from ..storage.files import InvalidWavError, read_pcm, sha256_hex
from . import pipeline
from .context import AppContext
from .events import jobs_event
from .retry import InvalidAudioError, JobTimeoutError, ModelMissingError, ProviderUnreachableError, ReadSlotBusyError, normalize_exception
from .runner import JobEvent, JobRunner
from .selection import may_overlap, refresh_llm, refresh_stt

log = logging.getLogger(__name__)

DEFAULT_LLM_CTX_TOKENS = 8192
# VAD・STT が音声を読めなかった後、書き込みロックの下で保存済みファイルを確かめ直す読み取りの上限（秒）。超えたら missing にせず TIMEOUT にする。
# 名前は VAD のままだが、確かめ直し（_recover_unreadable_chunk）と枠（_recheck_slots）は VAD と STT で共有する
VAD_RECHECK_TIMEOUT_S = 10.0
# 確かめ直しの読み取りは既定の executor（asyncio.to_thread。VAD・STT なども使う）ではなく、専用の上限付きのスレッドで行う。
# 打ち切った読み取りのスレッドは止められないので、終わるまで枠を占めたままにする。枠が無ければ読み取りを始めずに打ち切り扱いにする
# （取り外し中の記憶装置で止まった読み取りが積み重なり、共有の executor を使い切って他のジョブまで止めないため）
VAD_RECHECK_MAX_WORKERS = 2
# 読み取りのスレッドはデーモンにする（ThreadPoolExecutor は使わない）。ThreadPoolExecutor のワーカーは終了時に join されるので、
# 打ち切った後も止まったままの読み取りがあると、サーバーの終了（インタープリタの終了）がその読み取りを待って止まる。
# デーモンのスレッドは読むだけで何も書かないので、終了時に置き去りにしてよい。同時に動く数は _recheck_slots が抑える
_recheck_slots = threading.BoundedSemaphore(VAD_RECHECK_MAX_WORKERS)
# ジョブ（VAD・STT・圧縮）の最初の音声の読み取りの上限（秒）と枠。普段は 1 秒未満。読み取りはイベントループの外のデーモンのスレッドで行う（_read_off_loop）。
# 確かめ直し（VAD_RECHECK_* / _recheck_slots）とは枠を分ける。共有すると、普段の読み取りが確かめ直しの枠を埋める。
# 普段同時に読むのは Runner の数（max_concurrent_stt）まで（ハンドラは 1 つずつ読む）。Runner の本数は config.MAX_CONCURRENT_STT_LIMIT（4）までに
# 抑えてあり（settings テーブルの範囲外の値は with_overrides が捨てる）、この枠より小さい。枠が尽きるのは止まった読み取りが溜まったときだけ
# （そのときのジョブは読み取りを始めずに ReadSlotBusyError で、回数を使わずに待つ。STT が Overlap に使う前の Chunk の読み取りは待たずに Overlap なしで続ける）
CHUNK_READ_TIMEOUT_S = 30.0
CHUNK_READ_MAX_WORKERS = 8
_read_slots = threading.BoundedSemaphore(CHUNK_READ_MAX_WORKERS)
_T = TypeVar("_T")


def _sampled_for_stt(chunk: AudioChunk, ratio: float) -> bool:
    """無音と判定した Chunk を、判定の誤りを測るために STT に回すか（設定 vad_sampling_ratio。基本設計 §13.2）。0 なら回さず、1 ならすべて回す。
    乱数ではなく Chunk の ID で決める（VAD をやり直しても同じ結果になる）。"""
    return int(sha256_hex(chunk.id.encode())[:8], 16) < ratio * 2**32


async def handle_vad(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
    if ctx.vad is None:
        # モデル未配置：ブラウザ側の has_voice をそのまま採用し、vad_source は browser_rms のまま。
        # 例外を投げずに戻るので runner は processing_jobs.status を completed にし、§9.5 の
        # transcribe_chunk 生成へ進む。skipped は audio_chunks.stt_status 専用の値であり、
        # processing_jobs.status には存在しない（基本設計 §13.1）。
        # モデル配置を待って再試行する設定では、ここで ModelMissingError を投げて retrying にする。
        async with ctx.db.write() as conn:
            # lease が失効していれば書かない（基本設計 §9.3）。検査と書き込みは同じトランザクションで行う
            if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
                return None
            to_stt = chunk.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
            _, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn))
            events = _created_job_events(conn, created)
        _publish_committed(ctx, events)
        return None
    try:
        pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256), chunk.id)
    except (InvalidWavError, OSError) as e:   # 権限・I/O エラーも欠損・破損と同じ扱い。打ち切り・枠が無いとき（JobTimeoutError）は OSError ではないので通す
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    result = await asyncio.to_thread(ctx.vad.detect, pcm)
    async with ctx.db.write() as conn:
        # 失効した旧ワーカーが書くと、failed の vad ジョブを残したまま Chunk が進む。再試行の VAD は
        # 完了済みの Chunk を queued に戻し、transcribe ジョブは既存なので作り直されず止まる
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        # 既に適用済み（再試行で queued / completed の Chunk に来た）なら、VAD の値も書き換えない。
        # サンプリングで STT に回す無音の Chunk も、has_voice には VAD の判定（無音）を残す
        to_stt = result.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
        applied, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn))
        if applied:
            repo.update_chunk(conn, chunk.id, has_voice=result.has_voice, server_vad_score=result.voiced_ratio,
                              vad_source="server_silero")
        events = _created_job_events(conn, created)
    # 作った transcribe はコミットの後に流す（handle_transcribe の merge と同じ。流さないと lease されるまでイベントに出ない）
    _publish_committed(ctx, events)
    return None


async def _recover_unreadable_chunk(ctx: AppContext, job: Job, chunk: AudioChunk, error: Exception) -> bytes:
    """ジョブ（VAD・STT）が Chunk の音声を読めなかった後の扱い。修復済みならその PCM を返し、そうでなければ例外を投げる。

    読めなければ（lease が現行なら）missing にして InvalidAudioError、確かめ直しを打ち切ったら missing にせず JobTimeoutError。
    missing と一緒にジョブも failed にする（repo.mark_job_unreadable）。Runner は、投げた例外から残りの記録（所要時間・計測値）を行う。
    lease が失効していれば何も書かずに InvalidAudioError（旧ワーカーの報告は finish_job の fencing が無視する）
    """
    repaired: bytes | None = None
    recheck_failure: str | None = None
    async with ctx.db.write() as conn:
        # 成功時と同じく、失効した旧ワーカーは Chunk を書かない（基本設計 §9.3）。例外はそのまま投げる。
        # 確かめずに missing にすると、失効した旧ワーカーが、修復済みで再試行中の Chunk を missing にしうる
        if repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            # 読めなかった後・このロックを取る前に再 PUT の修復（書き込みロックの下で書き戻す。§21.2）が入っていれば、
            # ファイルは無事。同じトランザクションで行を読み直して照合し、無事なら missing にせずジョブを続ける。
            # 確かめずに missing にすると、修復した Chunk を欠損と記録し、再試行しない INVALID_AUDIO でジョブが止まる
            current = repo.get_chunk(conn, chunk.id)
            # 読み取りは書き込みロックを持ったまま行う。修復も同じロックの下で書き戻すので、確かめてから missing を書くまでに
            # 割り込まない（行だけを読み直すのでは足りない。修復は同じパス・同じ sha256 で書き戻すことがある）。
            # 読み取りが止まる（取り外し中の記憶装置など）と、ロックを待つ書き込み（PUT・他のジョブ）がすべて止まるので、
            # VAD_RECHECK_TIMEOUT_S で打ち切る。打ち切ったら、無事かは分からないので missing にせず、ロックを手放してから
            # JobTimeoutError（TIMEOUT。Runner が再試行する）にする。読み取りのスレッドは止められないが、読むだけで何も書かない。
            # 止まったスレッドが共有の executor を埋めないよう、専用の上限付きのスレッドで読む（_recheck_stored_pcm）
            if current is not None:
                try:
                    repaired = await _recheck_stored_pcm(ctx, current)
                except TimeoutError as te:
                    recheck_failure = str(te) or f"stored audio recheck exceeded {VAD_RECHECK_TIMEOUT_S:.0f}s"
            if repaired is None and recheck_failure is None:
                repo.update_chunk(conn, chunk.id, save_status="missing")
                repo.mark_job_unreadable(conn, job.id, job.lease_owner or "", job.attempts, str(error))
                if job.job_type == "transcribe_chunk":
                    # この後に落ちると Runner の後続処理（on_job_failed）は走らない。Chunk が queued のままだと、除外しても merge が作られない
                    pipeline.on_transcribe_failed(conn, chunk)
    if recheck_failure is not None:
        raise JobTimeoutError(recheck_failure) from error
    if repaired is None:
        raise InvalidAudioError(str(error)) from error
    return repaired


def _read_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """保存済みの WAV を読み、sha256 まで照合する。読めなければ None（pipeline.chunk_file_intact と同じ規則：欠損・破損・OSError）。"""
    try:
        return read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256)
    except (InvalidWavError, OSError):
        return None


def _start_daemon_read(fn: Callable[[], _T], name: str) -> Future[_T]:
    """fn（音声の読み取り。_write_off_loop は書き込み）をデーモンのスレッドで始め、その結果を Future で返す。

    asyncio.wait_for の打ち切りで Future が取り消されたら（まだ始まっていなければ）読まずに終わる。
    fn の例外は Future に入れ、呼び出し側の await で投げ直す（握りつぶさない）。
    既定の executor（asyncio.to_thread）は使わない。止まった読み取りのスレッドが VAD・STT の to_thread を埋め、終了時の join でサーバーの停止も止める
    """
    future: Future[_T] = Future()

    def run() -> None:
        if not future.set_running_or_notify_cancel():
            return
        try:
            result = fn()
        except BaseException as exc:
            future.set_exception(exc)
            return
        future.set_result(result)

    threading.Thread(target=run, name=name, daemon=True).start()
    return future


async def _read_off_loop(fn: Callable[[], _T], what: str, slots: threading.BoundedSemaphore | None = None,
                         timeout_s: float | None = None) -> _T:
    """ジョブの音声の読み取り（sha256 の照合・復号を含む）を、イベントループの外のデーモンのスレッドで行う。

    ループで読むと、止まった記憶装置（取り外し中など）の読み取りが API・SSE・heartbeat まで止める。
    timeout_s（省略すれば CHUNK_READ_TIMEOUT_S）で打ち切って JobTimeoutError（TIMEOUT。Runner が再試行する）にする。無事か分からないので missing にしない。
    枠（slots。省略すればジョブの _read_slots、起動時の照合は sweeper._resume_read_slots、PUT・確定の確かめ直しと同期は routes_phase1._put_recheck_slots ほか）は読み取りのスレッドが実際に終わったときに返す。
    枠が無ければ読み取りを始めずに ReadSlotBusyError にする
    （枠が空くのを待たない。待つと、止まった読み取りが枠を占める間、待つ Runner も止まる）。ReadSlotBusyError は TIMEOUT として記録し、
    回数（max_attempts）を使わずに 5 分ごとに再試行する（ジョブのファイルを読んでいないので、無事なファイルのジョブを回数切れにしない）。
    確かめ直しの _recheck_stored_pcm の枠が無いときは回数を使う（そのジョブのファイルは最初の読み取りで読めなかった）。
    ただし handle_transcribe が Overlap に使う前の Chunk の読み取りは、打ち切りと同じく呼び出し側が捕まえて Overlap なしで続ける（再試行しない）。
    fn の例外（InvalidWavError・OSError）はそのまま投げ直す
    """
    slots = _read_slots if slots is None else slots   # 返す先を取った時点のものに固定する
    limit_s = CHUNK_READ_TIMEOUT_S if timeout_s is None else timeout_s
    if not slots.acquire(blocking=False):
        raise ReadSlotBusyError(f"chunk read skipped: all read workers are busy ({what})")
    try:
        future = _start_daemon_read(fn, "chunk-read")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    read = asyncio.wrap_future(future)
    try:
        done, _pending = await asyncio.wait({read}, timeout=limit_s)
    except BaseException:
        read.cancel()   # 呼び出し側の取り消し。読み取りのスレッドは止められないので、結果を捨てる
        raise
    if not done:
        # 上限の時点で終わっていなければ、その後に何で終わっても打ち切り（JobTimeoutError）にする。
        # 上限の後に Future の状態を見ると、直後に失敗で終わった読み取りの OSError（TimeoutError を含む）を投げ直し、
        # 呼び出し側の except OSError が打ち切りを読めないファイルとして確かめ直しへ進めてしまう
        read.cancel()   # 後から終わった結果・例外は捨てる（取り出されない例外の警告を出さない）
        raise JobTimeoutError(f"chunk read exceeded {limit_s:.0f}s: {what}")
    # 上限の前に終わった。読み取り自体の例外（InvalidWavError・OSError。ETIMEDOUT の TimeoutError も）はそのまま投げ直す
    return read.result()


async def _write_off_loop(fn: Callable[[], _T]) -> _T:
    """録音・控えの書き込みを、イベントループの外のデーモンのスレッドで行い、終わるまで待つ。書き込みロックの中で呼ぶ。

    ループで書くと、止まった記憶装置（取り外し中など）が、読み取りの API・SSE まで止める。読み取り（_read_off_loop）と違って上限を付けず、
    呼び出し側が取り消されても、終わるまで抜けない。書き込みのスレッドは止められないので、先に抜けてロックを手放すと、その間に削除・作り直しされた
    会議の場所へ、後からの rename が前の録音を置く。取り消しは、終わった後に伝える
    """
    work = asyncio.wrap_future(_start_daemon_read(fn, "storage-write"))
    try:
        await asyncio.wait({work})
    except asyncio.CancelledError:
        # 取り消しは、この要求が終わるまで何度でも届く。最初の 1 つを下で伝えるので、残りは捨てて待ち直す。anyio はイベントループの 1 周ごとに
        # 送り直すので、シールドで止める（止めないと、書き込みが終わるまでループが空回りする）。シールドは Task.cancel() を止めないので、待ち直しも要る
        with anyio.CancelScope(shield=True):
            while not work.done():
                with suppress(asyncio.CancelledError):
                    await asyncio.wait({work})
        if work.exception() is not None:      # 取り出さない例外の警告を出さず、記録に残す
            log.error("a write failed after its request was cancelled: %s", work.exception())
        raise
    return work.result()


async def _recheck_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """_read_stored_pcm を専用のスレッドで行い、VAD_RECHECK_TIMEOUT_S で打ち切る（TimeoutError）。

    枠（VAD_RECHECK_MAX_WORKERS）は読み取りのスレッドが実際に終わったときに返す。打ち切った後もスレッドが止まっている間は返さない。
    枠が無ければ読み取りを始めずに TimeoutError にする（呼び出し側は打ち切りと同じく missing にせず再試行に回す）。
    枠が空くのを待たない。枠が無いときも打ち切りと同じ JobTimeoutError（TIMEOUT）で、回数（max_attempts）を 1 回使う。
    回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返す
    （_read_off_loop の枠が無いとき（ReadSlotBusyError。回数を使わない）と違い、このジョブのファイルは最初の読み取りで読めなかった）
    """
    slots = _recheck_slots   # 返す先を取った時点のものに固定する
    if not slots.acquire(blocking=False):
        raise TimeoutError("stored audio recheck skipped: all recheck workers are busy")
    try:
        future = _start_daemon_read(lambda: _read_stored_pcm(ctx, chunk), "vad-recheck")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    return await asyncio.wait_for(asyncio.wrap_future(future), VAD_RECHECK_TIMEOUT_S)


def _stt_model_for(ctx: AppContext, meeting_id: str, conn) -> str | None:  # type: ignore[no-untyped-def]
    m = repo.get_meeting(conn, meeting_id)
    if m is not None and m.stt_model_used:
        return m.stt_model_used
    return ctx.models.stt.name if ctx.models.stt else None


def _created_job_events(conn: sqlite3.Connection, job_id: str | None) -> list[JobEvent]:
    """ハンドラのトランザクションで作ったジョブのイベント（作っていなければ空）。Runner と同じく、書き込みトランザクションの中で読んで確定し、
    コミットの後に _publish_committed で流す（§13）。コミットの後に読み直すと、その失敗で pending のイベントが流れない"""
    return [] if job_id is None else JobRunner._job_events(conn, job_id)


def _publish_committed(ctx: AppContext, events: list[JobEvent]) -> None:
    """ハンドラが書き込みをコミットした後のイベントを流す。DB は読まない。

    配信の失敗を Runner へ伝えると、終わった試行が失敗として記録され再試行される（completed にした行も、lease が残っている間は retrying に戻る）。
    記録だけして続ける（購読側は再接続時の補完で追いつく。§13）。Exception だけを捕まえ、CancelledError は止めない
    """
    for meeting_id, event in events:
        try:
            ctx.events.publish(meeting_id, event)
        except Exception:
            log.exception("failed to publish a %s event after commit", event["type"])


async def handle_transcribe(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
        meeting = repo.get_meeting(conn, job.meeting_id)
        prev = repo.get_chunk_by_key(conn, chunk.meeting_id, chunk.source, chunk.sequence_no - 1)
    if meeting is None:
        raise InvalidAudioError("meeting missing")
    if ctx.models.stt is None:
        refresh_stt(ctx)   # 起動後に配置・取得したモデルを拾う。起動時の選定のままだと、再起動するまで待ち続ける
    model_name = job.model_name or meeting.stt_model_used or (ctx.models.stt.name if ctx.models.stt else None)
    if model_name is None:
        raise ModelMissingError("no STT model available")
    async with ctx.db.write() as conn:
        # lease の判定（Runner.allowed_types）の後に、使うモデル（上の refresh_stt）や LLM の選定が変わっていれば、実行中の要約と一緒に載るとは限らない。
        # 載らなければ始めずに待機へ戻す（試行回数も戻す）。要約が終わるまで lease されないので、取り直しは繰り返さない
        summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + ctx.summary_in_flight
        if summary_running > 0 and not may_overlap(ctx, [model_name]):
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        if job.model_name is None:
            # この後ワーカーごと落ちると失敗は報告されず、使ったモデルは行からも読めない。Sweeper が回数切れのときに見る（§14 _fail_exhausted）
            repo.record_attempt_stt_model(conn, job.id, job.lease_owner or "", job.attempts, model_name)
    compute = ctx.models.stt.compute_type if ctx.models.stt else "int8"
    device = ctx.models.stt.device if ctx.models.stt else "cpu"

    try:
        pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256), chunk.id)
    except (InvalidWavError, OSError) as e:
        # VAD と同じく、lease の確認と修復の確かめ直しを通してから missing にする（_recover_unreadable_chunk）
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    prev_pcm: bytes | None = None
    # Overlap は、前の Chunk の終わりが今の Chunk の始まりと一致するときだけ付ける（クライアントはどちらも同じフレームから同じ丸めで出すので、
    # 続いた音声なら一致する）。離れた音声をつなぐと、またいだセグメントの時刻が録音の無い区間に入り、離れた発話が 1 つの文になる
    if prev is not None and prev.end_offset_ms == chunk.start_offset_ms:
        # 前の Chunk は Overlap に使うだけ。読めなければ Overlap なしで続ける。前の Chunk の欠損はその Chunk のジョブが扱うので、
        # ここでは missing にしない（今の Chunk を missing にすると、読める音声の STT まで止まる）
        prev_chunk = prev   # lambda に渡す（mypy は外側の絞り込みを lambda の中へ持ち込まない）
        try:
            prev_pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, prev_chunk.local_path, prev_chunk.sha256),
                                            prev_chunk.id)
        except (InvalidWavError, OSError, JobTimeoutError) as e:   # 打ち切り・枠が無いとき（ReadSlotBusyError）も Overlap なしで続ける（待たない）
            log.warning("overlap skipped: previous chunk %s unreadable: %s", prev.id, e)

    th = ctx.settings.thresholds
    stt_input, prefix_ms = build_input(prev_pcm, pcm, th.overlap_ms)
    language = None if ctx.settings.language == "auto" else ctx.settings.language
    # 係数は実行デバイス（STTRequest.device）で選ぶ。区分で選ぶと、gpu_* でも CPU で走る Apple Silicon を GPU の上限で切る
    factor = th.stt_timeout_factor_cpu if device == "cpu" else th.stt_timeout_factor_gpu
    timeout_s = max(30.0, chunk.duration_ms / 1000 * factor)
    req = STTRequest(pcm=stt_input, model_name=model_name, compute_type=compute, device=device, models_dir=str(ctx.settings.models_dir),
                     language=language, beam_size=1 if ctx.models.tier == "cpu_only" else 5)
    try:
        result = await ctx.stt.transcribe(req, timeout_s)
    except asyncio.TimeoutError as e:
        timed_out = JobTimeoutError(f"stt timeout after {timeout_s:.0f}s")
        timed_out.stt_model = model_name       # 回数切れなら、Runner がこれより小さいモデルで続けられるかを決める（下と同じく、行からは読めない）
        raise timed_out from e
    except Exception as exc:
        # 推論に使ったモデルを失敗に付けて投げる。手動 STT のジョブは model_name が無く、Runner はどのモデルの失敗かを行から読めない
        # （OOM で落とすのはモデル 1 つにつき 1 段。_downgrade_stt）
        err = normalize_exception(exc)
        err.stt_model = model_name
        if err is exc:
            raise
        raise err from exc

    absolute = to_absolute(result.segments, chunk.start_offset_ms, prefix_ms)
    t = now_ms()
    segments = [
        Segment(id=repo.new_id(), meeting_id=chunk.meeting_id, chunk_id=chunk.id, source=chunk.source, segment_index=i,
                start_ms=a.start_ms, end_ms=a.end_ms, text=a.text, normalized_text=normalize(a.text),
                language=result.language, confidence=confidence(a.avg_logprob, a.no_speech_prob),
                no_speech_prob=a.no_speech_prob, created_at=t)
        for i, a in enumerate(absolute)
    ]
    async with ctx.db.write() as conn:
        # lease が失効していれば書かず、以降の集計と完了処理も行わない（基本設計 §9.3）。
        # 書いた件数では判定しない。無音で segments が空だと失効していても 0 件になり、旧ワーカーが Chunk を完了にしてしまう
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return model_name
        # この Chunk の結果を置き換える。撮り直し（STT の再実行など）では前の結果の segments が残っている。
        # INSERT OR IGNORE だけでは、件数や区切りが変わった新しい結果と古い行が混ざる（§14）
        current = repo.get_chunk(conn, chunk.id)
        # STT の再実行（§12 request_rerun_stt）は Chunk を pending に戻すが、前の行は消さない。merge を通った行があれば撮り直しと同じ扱い
        replaced = current is not None and (current.stt_status == "completed" or repo.has_merged_segments(conn, chunk.id))
        # まだ書き込んでいない実行中（leased / processing）の merge があれば、初めての完了（手動 STT。§21 transcribe_silent_chunk）でも staged に
        # 置く。その merge が版を上げるのと同じトランザクションで入れ替え、失敗して failed になっても、入れ替え待ちを見て作り直せる
        # （pipeline.rerun_merge_for_staged）。書き込みをコミットした merge は completed なのでここでは数えず、下の delete_finished_job で消して作り直す
        merge_running = repo.count_jobs(conn, chunk.meeting_id, "merge_transcript", ["leased", "processing"]) > 0
        if replaced or merge_running:
            # 前の結果は公開中の版（merged_version）に載っていることがある。ここで消すと、作り直す merge がコミットするまで
            # transcript からその区間が抜け、merge が失敗し続ければ抜けたままになる。新しい結果は staged_segments に置き、
            # 次の merge が版を上げるのと同じトランザクションで入れ替える（repo.promote_replacements）
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts, staged=True)
        else:
            # merge を通っていない行はどの版にも載っていない（merge は全 Chunk の完了後）ので、その場で置き換える
            repo.delete_segments_of_chunk(conn, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts)
        # 前の結果で merge が終わっていれば、新しい結果は作り直す merge まで入れ替わらない。完了済みの merge ジョブを消し、
        # 下の on_transcribe_completed → ensure_merge_job で作り直して版を上げる（手動 STT と同じ。要約は自動では作り直さない）。
        # 初めての完了でも消す：手動 STT を受け付けた時点で実行中だった merge（transcribe_silent_chunk は消せない）が先に終わっていると、
        # 残した完了済みの行が一意制約で作り直しを止め、この Chunk は transcript に入らない
        merge_removed = repo.delete_finished_job(conn, chunk.meeting_id, "merge_transcript")
        # 会議のモデルが未記録のときだけ記録する。STT の前に読んだ meeting では決めない（その間に別のジョブの OOM で落としたモデルを
        # 元に戻し、残りの Chunk がまた OOM になる。Runner の _downgrade_stt）
        latest = repo.get_meeting(conn, chunk.meeting_id)
        if latest is not None and latest.stt_model_used is None:
            repo.update_meeting(conn, chunk.meeting_id, stt_model_used=model_name)
        repo.record_metric(conn, "stt_seconds", chunk.duration_ms / 1000, model_name=model_name, meeting_id=chunk.meeting_id)
        if result.model_load_ms:
            repo.record_metric(conn, "stt_model_load_ms", result.model_load_ms, model_name=model_name)
        if segments and current is not None and not current.has_voice:
            # 無音と判定した Chunk（サンプリングで STT に回したもの）に発話があった（基本設計 §13.2）
            repo.record_metric(conn, "vad_false_negative", 1, meeting_id=chunk.meeting_id)
        created = pipeline.on_transcribe_completed(conn, chunk)
        # ジョブも同じトランザクションで completed にする（要約と同じ。lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちて
        # 最後の試行の lease が切れると、Sweeper がコミット済みのジョブを failed にし、利用者が再試行か除外をするまで merge が作られない
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events = _created_job_events(conn, created)
        if merge_removed and created is None:
            # ほかの Chunk を待つので merge を作り直していない。今の全件を流し、消した merge を画面からも消す
            events.append((chunk.meeting_id, jobs_event(conn, chunk.meeting_id)))
    # 作った merge はコミットの後に流す。Runner の完了処理の ensure_merge_job は既存（一意制約）で None を返すので、
    # ここで流さないと lease されるまで pending の行がイベントに出ない
    _publish_committed(ctx, events)
    return model_name


async def handle_merge(ctx: AppContext, job: Job) -> str | None:
    async with ctx.db.write() as conn:
        # lease が失効していれば transcript も会議の状態も書かず、要約ジョブも作らない（基本設計 §9.3）。
        # 書くと failed の merge ジョブを残したまま transcript の版が進み、要約まで走る
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if repo.merge_is_blocked(conn, job.id):
            # lease の後に手動 STT を受け付けた。その Chunk を欠いた版を書かず、待機へ戻す（試行回数も戻す）。Chunk が終わるまで lease されない（repo.lease_job）
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        report = run_merge(conn, job.meeting_id, ctx.settings.thresholds)
        created = pipeline.on_merge_completed(conn, job.meeting_id)
        # ジョブも同じトランザクションで completed にする（STT・要約と同じ。lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちて
        # Sweeper が merge を戻すと、同じ内容で版だけが進み、要約まで終えた会議が transcribed に戻る（要約ジョブは一意制約で作り直されない）
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events: list[JobEvent] = [(job.meeting_id, {"type": "transcript_version", "transcriptVersion": report.transcript_version})]
        # 完了にした行もここで流す。この後・Runner の完了の記録の前に終わった撮り直し・手動 STT は、completed のこの行を消して merge を作り直す
        # （repo.delete_finished_job）。消えた行の完了は Runner からは流れず、画面の merge が processing のまま残る
        committed = repo.get_job(conn, job.id)
        if committed is not None:
            events.append((job.meeting_id, {"type": "job", "job": committed.model_dump()}))
        # 作った要約も流す（handle_transcribe の merge と同じ。流さないと lease されるまでイベントに出ない）
        events += _created_job_events(conn, created)
    _publish_committed(ctx, events)
    return None


def _make_room_for_summary(ctx: AppContext, conn: sqlite3.Connection) -> bool:
    """選び直した LLM（ctx.llm_in_flight）で要約を始めてよいか。実行中の STT と一緒に載らなければ False。書き込みロックの中で呼ぶ。

    lease の判定（Runner.allowed_types）は選び直す前の LLM で行っている。載らず、STT も走っていなければ、待機中のワーカーが抱えるモデルを手放す
    （Runner._release_idle_stt_models と同じ。選び直す前の LLM なら重ねられたときは、まだ手放していない）
    """
    if may_overlap(ctx, repo.active_stt_models(conn, now_ms())):
        return True
    if repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + ctx.stt_in_flight > 0:
        return False
    ctx.stt.release_models()
    return True


async def handle_summary(ctx: AppContext, job: Job) -> str | None:
    await refresh_llm(ctx)   # サーバーより後に起動した Ollama・後から pull したモデルを拾う（/api/tags を 1 回、期限 2 秒）
    llm_model = ctx.models.llm
    if llm_model is None:
        if not ctx.models.ollama_reachable:
            raise ProviderUnreachableError("ollama not reachable")
        if ctx.models.available_llm and ctx.settings.llm_model is None:
            # モデルはあるが、どれも目安が予算を超えるので自動では選ばない（§9 select_llm）。利用者が設定で指定すれば使う
            raise ModelMissingError("no installed LLM model fits the memory budget; select one in settings to use it anyway")
        raise ModelMissingError("no LLM model available")
    ctx.llm_in_flight.append(llm_model)      # 推論の間に選定が変わっても、STT と重ねてよいかをこの LLM でも決める（may_overlap）
    try:
        return await _summarize(ctx, job, llm_model)
    finally:
        ctx.llm_in_flight.remove(llm_model)


async def _summarize(ctx: AppContext, job: Job, llm_model: str) -> str | None:
    async with ctx.db.write() as conn:
        # LLM の選び直しを待つ間に lease を失っていれば、LLM を呼ばない。会議 ID だけで読むと、会議が削除されて同じ ID で作り直されたとき、
        # 前のジョブが別の録音の transcript を送る。検査・読み取り・版の控えは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if not _make_room_for_summary(ctx, conn):
            # 実行中の STT が終わるまで待機に戻す（試行回数も戻す）。STT が走っている間は lease されないので、取り直しは繰り返さない
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            pipeline.on_summary_deferred(conn, job.meeting_id)
            return None
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None:
            raise InvalidAudioError("meeting missing")
        lines, gaps = render_lines(conn, job.meeting_id, meeting.transcript_version)
        seg_texts = {ln.segment_id: ln.text for ln in lines}
        # 合成に使う版をジョブの行へ控える。合成の途中でワーカーが落ちて lease が切れたとき、Sweeper が
        # この版と今の版を比べ、進んでいれば古い版に対する試行として回数に数えずに同じ行を戻す（§14 sweeper.sweep_once。§12.7）。
        # ハンドラの失敗は JobError.input_transcript_version で同じ比較をする（Runner._on_failure）
        repo.record_input_transcript_version(conn, job.id, job.lease_owner or "", job.attempts, meeting.transcript_version)
    text = format_for_llm(lines, gaps)
    th = ctx.settings.thresholds
    try:
        synth = await synthesize(ctx.llm, llm_model, ctx.settings.language, text, DEFAULT_LLM_CTX_TOKENS, th.llm_ctx_fill_ratio)
        index = SegmentIndex(seg_texts)
        accepted, rejected, unresolved = validate(synth.draft, index)
    except Exception as exc:
        # 合成・検証の失敗に、合成に使った transcript の版を付けて投げる。Runner の _on_failure が、失敗を記録する書き込み
        # トランザクションの中で今の版と比べ、進んでいれば failed にせず同じ行を pending に戻す（古い版に対する失敗。failed に
        # すると会議も failed になり、新しい版の要約ジョブは実行中のこの行が一意制約で先にあるので作られていない）。
        # 比較をここで別のトランザクションで行うと、比較の後・失敗の記録の前に merge が版を進めたとき failed になる。
        # CancelledError は捕まえない
        err = normalize_exception(exc)
        err.input_transcript_version = meeting.transcript_version
        if err is exc:
            raise
        raise err from exc
    total = len(synth.draft.topics) + len(synth.draft.decisions) + len(synth.draft.actionItems)
    t = now_ms()
    summary = MeetingSummary(
        **accepted.model_dump(), rejected=rejected, modelName=llm_model, promptVersion=PROMPT_VERSION,
        transcriptVersion=meeting.transcript_version, generatedAt=t,
        modelCaveats=caveats_for(meeting.stt_model_used, llm_model),
    )
    report = SummaryValidationReport(schemaValid=True, schemaRetries=synth.schema_retries, mapWindows=synth.map_windows,
                                     totalItems=total, rejectedItems=len(rejected), unresolvedSegmentIds=unresolved)
    async with ctx.db.write() as conn:
        # lease が失効していれば要約も会議の completed も書かない（基本設計 §9.3）。Sweeper が回数切れで failed にした後に
        # 書くと、failed のジョブと completed の会議が組になる。検査と書き込みは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return llm_model
        # 合成の間に merge（撮り直しの入れ替え・手動 STT の後）が transcript の版を進めていれば、古い版の要約を保存せず、
        # 会議も completed にしない（merge が transcribed にした状態のまま）。merge の on_merge_completed が作ろうとする要約ジョブは、
        # 実行中のこの行が一意制約（uq_summary_job）で先にあるので作られない。この試行を取り消して同じ行を pending に戻し、
        # 新しい版で合成し直す（まだ要約を保存していないので、§12.7 の「進んだ後の再生成」ではなく元の要求の続き）
        current = repo.get_meeting(conn, job.meeting_id)
        if current is not None and current.transcript_version != meeting.transcript_version:
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return llm_model
        version = repo.next_summary_version(conn, job.meeting_id)
        repo.insert_summary(conn, SummaryVersion(
            id=repo.new_id(), meeting_id=job.meeting_id, version=version, transcript_version=meeting.transcript_version,
            model_name=llm_model, prompt_version=PROMPT_VERSION, result_json=summary.model_dump_json(),
            raw_response_json=synth.raw, validation_json=report.model_dump_json(), generated_at=t,
        ))
        repo.update_meeting(conn, job.meeting_id, llm_model_used=llm_model)
        repo.record_metric(conn, "llm_schema_fail", synth.schema_retries, model_name=llm_model, meeting_id=job.meeting_id)
        pipeline.on_summary_completed(conn, job.meeting_id)
        # ジョブも同じトランザクションで completed にする（lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちても、
        # Sweeper はコミット済みの試行を回収しない。回収すると要約を作り直し（版が進んでいれば §12.7 の自動の再生成になる）、
        # 回数切れなら failed にする
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
    _publish_committed(ctx, [(job.meeting_id, {"type": "summary_version", "version": version})])
    return llm_model


HANDLERS = {
    "vad_chunk": handle_vad,
    "transcribe_chunk": handle_transcribe,
    "merge_transcript": handle_merge,
    "synthesize_minutes": handle_summary,
}
