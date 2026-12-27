# minutes_local/db/repo.py
"""テーブルごとのクエリ関数。すべて conn を引数に取り、トランザクション管理は呼び出し側（Database.write/read）が行う。"""
from __future__ import annotations

import json
import math
import sqlite3
import uuid
from typing import Any

from .connection import now_ms
from .models import (
    JOB_PRIORITY, AudioChunk, Job, JobStatus, JobType, Meeting, MeetingStatus, Notes, Segment, Source,
    SummaryVersion,
)


def new_id() -> str:
    return str(uuid.uuid4())


def _row(model: type, row: sqlite3.Row | None) -> Any:
    if row is None:
        return None
    d = dict(row)
    if "has_voice" in d:
        d["has_voice"] = bool(d["has_voice"])
    return model.model_validate(d)


# ---- meetings ----

def insert_meeting(conn: sqlite3.Connection, m: Meeting) -> bool:
    """既存なら False（冪等）。

    世代（generation）は行を作るたびにここで振り、渡された値は使わない。同じ ID で作り直した会議は、控えた行をそのまま入れ直しても
    別の世代になる。作成時刻では見分けられない（同じミリ秒の作り直し・時計の巻き戻しで同じ値になる）
    """
    cur = conn.execute(
        """INSERT OR IGNORE INTO meetings
           (id, local_user_id, title, status, session_start_epoch_ms, native_sample_rate,
            consent_confirmed_at, ended_at, total_audio_frames, stop_reason, stop_detected_at, transcript_version,
            stt_model_used, llm_model_used, created_at, updated_at, generation)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (m.id, m.local_user_id, m.title, m.status, m.session_start_epoch_ms, m.native_sample_rate,
         m.consent_confirmed_at, m.ended_at, m.total_audio_frames, m.stop_reason, m.stop_detected_at, m.transcript_version,
         m.stt_model_used, m.llm_model_used, m.created_at, m.updated_at, new_id()),
    )
    return cur.rowcount == 1


def get_meeting(conn: sqlite3.Connection, meeting_id: str) -> Meeting | None:
    return _row(Meeting, conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone())


def get_meeting_by_generation(conn: sqlite3.Connection, generation: str) -> Meeting | None:
    return _row(Meeting, conn.execute("SELECT * FROM meetings WHERE generation = ?", (generation,)).fetchone())


def list_meetings(conn: sqlite3.Connection) -> list[Meeting]:
    rows = conn.execute("SELECT * FROM meetings ORDER BY created_at DESC").fetchall()
    return [_row(Meeting, r) for r in rows]


def set_meeting_status(conn: sqlite3.Connection, meeting_id: str, status: MeetingStatus) -> None:
    conn.execute("UPDATE meetings SET status = ?, updated_at = ? WHERE id = ?", (status, now_ms(), meeting_id))


def update_meeting(conn: sqlite3.Connection, meeting_id: str, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE meetings SET {cols}, updated_at = ? WHERE id = ?", (*fields.values(), now_ms(), meeting_id))


def list_case_variants(conn: sqlite3.Connection, meeting_id: str) -> list[Meeting]:
    """大文字小文字だけが違う ID の会議（ID は ASCII だけ。SAFE_ID）。区別しないファイルシステムでは録音のディレクトリが同じになる。"""
    rows = conn.execute("SELECT * FROM meetings WHERE id = ? COLLATE NOCASE AND id != ?", (meeting_id, meeting_id)).fetchall()
    return [_row(Meeting, r) for r in rows]


def delete_meeting(conn: sqlite3.Connection, meeting_id: str) -> None:
    """会議の行を消す。同じ ID で作り直した会議のノートの最初の revision だけは控える（notes_revision）。

    控えるのは、消す会議の画面が If-Match に使いうるどの番号よりも大きい番号。ノートを一度も保存していなくても控える
    （控えないと、消した会議で待っていた最初の保存（If-Match: 0）が、作り直した会議のまだ空のノートに入る）
    """
    conn.execute(
        """INSERT INTO retired_note_revisions (meeting_id, revision) VALUES (?,?)
           ON CONFLICT(meeting_id) DO UPDATE SET revision = excluded.revision""",
        (meeting_id, notes_revision(conn, meeting_id) + 1),
    )
    conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))


# ---- audio_chunks ----

def upsert_chunk(conn: sqlite3.Connection, c: AudioChunk) -> AudioChunk:
    """同一 (meeting, source, seq) が既にあればその行を返す（冪等 PUT、基本設計 §11）。"""
    existing = get_chunk_by_key(conn, c.meeting_id, c.source, c.sequence_no)
    if existing is not None:
        return existing
    conn.execute(
        """INSERT INTO audio_chunks
           (id, meeting_id, source, sequence_no, start_offset_ms, end_offset_ms, duration_ms, sample_count,
            local_path, size_bytes, sha256, vad_score, has_voice, vad_source, server_vad_score,
            save_status, stt_status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (c.id, c.meeting_id, c.source, c.sequence_no, c.start_offset_ms, c.end_offset_ms, c.duration_ms,
         c.sample_count, c.local_path, c.size_bytes, c.sha256, c.vad_score, int(c.has_voice), c.vad_source,
         c.server_vad_score, c.save_status, c.stt_status, c.created_at),
    )
    return c


def get_chunk(conn: sqlite3.Connection, chunk_id: str) -> AudioChunk | None:
    return _row(AudioChunk, conn.execute("SELECT * FROM audio_chunks WHERE id = ?", (chunk_id,)).fetchone())


def get_chunk_by_key(conn: sqlite3.Connection, meeting_id: str, source: str, seq: int) -> AudioChunk | None:
    row = conn.execute(
        "SELECT * FROM audio_chunks WHERE meeting_id = ? AND source = ? AND sequence_no = ?",
        (meeting_id, source, seq),
    ).fetchone()
    return _row(AudioChunk, row)


def list_chunks(conn: sqlite3.Connection, meeting_id: str, source: Source | None = None) -> list[AudioChunk]:
    if source is None:
        rows = conn.execute(
            "SELECT * FROM audio_chunks WHERE meeting_id = ? ORDER BY source, sequence_no", (meeting_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audio_chunks WHERE meeting_id = ? AND source = ? ORDER BY sequence_no",
            (meeting_id, source),
        ).fetchall()
    return [_row(AudioChunk, r) for r in rows]


def update_chunk(conn: sqlite3.Connection, chunk_id: str, **fields: Any) -> None:
    if not fields:
        return
    if "has_voice" in fields:
        fields["has_voice"] = int(bool(fields["has_voice"]))
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE audio_chunks SET {cols} WHERE id = ?", (*fields.values(), chunk_id))


def count_chunks_by_stt(conn: sqlite3.Connection, meeting_id: str) -> dict[str, int]:
    rows = conn.execute(
        "SELECT stt_status, COUNT(*) AS n FROM audio_chunks WHERE meeting_id = ? GROUP BY stt_status", (meeting_id,)
    ).fetchall()
    counts = dict.fromkeys(("pending", "queued", "processing", "completed", "skipped", "failed"), 0)
    for r in rows:
        counts[r["stt_status"]] = int(r["n"])
    return counts


# ---- processing_jobs ----

# 状態を変える UPDATE と heartbeat は、updated_at を MAX(updated_at + 1, 今) にして必ず進める。画面は、同じジョブの updatedAt の古い行を捨てる
# （client §11）。今の時刻をそのまま書くと、時計が戻った後の遷移が古い行とみなされ、画面が前の状態のまま止まる

def insert_job(conn: sqlite3.Connection, meeting_id: str, job_type: JobType, chunk_id: str | None = None,
               model_name: str | None = None, max_attempts: int = 5) -> str | None:
    """部分一意インデックスにより既存なら None（冪等）。"""
    jid = new_id()
    t = now_ms()
    cur = conn.execute(
        """INSERT OR IGNORE INTO processing_jobs
           (id, meeting_id, chunk_id, job_type, status, priority, attempts, max_attempts, next_run_at,
            model_name, created_at, updated_at)
           VALUES (?,?,?,?,'pending',?,0,?,0,?,?,?)""",
        (jid, meeting_id, chunk_id, job_type, JOB_PRIORITY[job_type], max_attempts, model_name, t, t),
    )
    return jid if cur.rowcount == 1 else None


def get_job(conn: sqlite3.Connection, job_id: str) -> Job | None:
    return _row(Job, conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())


def list_jobs(conn: sqlite3.Connection, meeting_id: str) -> list[Job]:
    rows = conn.execute(
        "SELECT * FROM processing_jobs WHERE meeting_id = ? ORDER BY priority, created_at", (meeting_id,)
    ).fetchall()
    return [_row(Job, r) for r in rows]


def merge_blocked_sql(job: str) -> str:
    """ジョブ（表名か別名 job の行）の会議に、まだ終わっていない Chunk があるかの条件：STT 待ち・実行中か、STT が failed で除外もされていない。

    pipeline.ensure_merge_job が merge を作る前に見る条件のうち、作った後に変わりうるもの。待機中の merge は、手動 STT（transcribe_silent_chunk）が
    後から Chunk を queued に戻しても残る
    """
    return f"""EXISTS (SELECT 1 FROM audio_chunks c WHERE c.meeting_id = {job}.meeting_id
        AND (c.stt_status IN ('pending','queued','processing')
             OR (c.stt_status = 'failed' AND EXISTS (SELECT 1 FROM processing_jobs t
                 WHERE t.chunk_id = c.id AND t.job_type = 'transcribe_chunk' AND t.status = 'failed'))))"""


def merge_is_blocked(conn: sqlite3.Connection, job_id: str) -> bool:
    """merge のジョブの会議に、まだ終わっていない Chunk があるか（merge_blocked_sql）。lease の後に受け付けた手動 STT を、書き込みの前に見る。"""
    return conn.execute(f"SELECT 1 FROM processing_jobs j WHERE j.id = ? AND {merge_blocked_sql('j')}", (job_id,)).fetchone() is not None


def lease_job(conn: sqlite3.Connection, owner: str, allowed_types: list[str], now: int,
              lease_ms: int = 300_000) -> Job | None:
    """基本設計 §9.2。RETURNING で 1 件取得。0 件なら None。

    要約は、会議が transcribing の間は取らない。その間に要約ジョブがあるのは、STT の再実行（pipeline.request_rerun_stt）の途中で再生成を
    受け付けたとき。始めると、やり直しが残っているのに会議を completed にし、終わった行が一意制約で残って、再実行の merge の後の要約も作られない。
    待たせておけば、merge が会議を transcribed にした後、新しい版の要約として 1 回だけ走る。
    merge は、終わっていない Chunk がある間は取らない（merge_blocked_sql）。取ると、その Chunk を欠いた版を公開する
    """
    if not allowed_types:
        return None
    placeholders = ",".join("?" for _ in allowed_types)
    row = conn.execute(
        f"""UPDATE processing_jobs
            SET status = 'leased', lease_until = ?, lease_owner = ?, attempts = attempts + 1, updated_at = MAX(updated_at + 1, ?),
                input_transcript_version = NULL, attempt_stt_model = NULL
            WHERE id = (
              SELECT id FROM processing_jobs
              WHERE status IN ('pending','retrying') AND next_run_at <= ? AND job_type IN ({placeholders})
                AND NOT (job_type = 'synthesize_minutes'
                         AND EXISTS (SELECT 1 FROM meetings m WHERE m.id = processing_jobs.meeting_id AND m.status = 'transcribing'))
                AND NOT (job_type = 'merge_transcript' AND {merge_blocked_sql('processing_jobs')})
              ORDER BY priority ASC, created_at ASC LIMIT 1
            )
            RETURNING *""",
        (now + lease_ms, owner, now, now, *allowed_types),
    ).fetchone()
    return _row(Job, row)


def heartbeat_job(conn: sqlite3.Connection, job_id: str, owner: str, now: int, lease_ms: int = 300_000) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET lease_until = ?, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND status IN ('leased','processing')",
        (now + lease_ms, now, job_id, owner),
    )
    return cur.rowcount == 1


def mark_processing(conn: sqlite3.Connection, job_id: str, owner: str, model_name: str | None) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'processing', model_name = COALESCE(?, model_name), updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND status = 'leased'",
        (model_name, now_ms(), job_id, owner),
    )
    return cur.rowcount == 1


def lease_is_current(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """lease_owner と attempts（fencing token）が一致するか。基本設計 §9.3。

    lease_owner だけでは不十分で、Sweeper が pending に戻し別ワーカーが lease し直すと
    attempts が進む。attempts まで見ることで、失効した旧ワーカーを確実に識別できる。
    """
    row = conn.execute(
        "SELECT 1 FROM processing_jobs WHERE id = ? AND lease_owner = ? AND attempts = ? AND status IN ('leased','processing')",
        (job_id, owner, attempts),
    ).fetchone()
    return row is not None


def finish_job(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, status: JobStatus, *,
               error_class: str | None = None, last_error: str | None = None,
               next_run_at: int | None = None, duration_ms: int | None = None) -> bool:
    """lease_owner と attempts が一致する場合だけ更新する（Sweeper で回収済みの旧ワーカー報告を無視、基本設計 §9.3）。

    除外された（cancelled）ジョブも更新しない。読めなかった STT はハンドラが先に failed にする（mark_job_unreadable）ので、Runner の記録より前に
    利用者が除外していることがある。failed に戻すと、後の merge がまた止まる
    """
    cur = conn.execute(
        """UPDATE processing_jobs
           SET status = ?, error_class = ?, last_error = ?, next_run_at = COALESCE(?, next_run_at),
               duration_ms = COALESCE(?, duration_ms), lease_until = NULL, lease_owner = NULL, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ? AND status != 'cancelled'""",
        (status, error_class, last_error, next_run_at, duration_ms, now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def fail_exhausted_expired(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れたジョブのうち、試行回数を使い切ったものを failed にして返す。sweep_expired() より先に呼ぶ。

    lease 切れは、ワーカーがジョブを抱えたまま落ちた・固まったことを意味し、Runner の失敗処理（回数の判定）を通らない。
    回数を見ずに pending へ戻すと、実行するたびにプロセスを落とすジョブ（メモリ不足で OS に止められる等）が、
    サーバーを起動し直すたびに永久に実行される。attempts は lease のたびに進む（lease_job）ので、ここで上限と比べる。
    後続の処理（Chunk を failed にする等）は呼び出し側が pipeline.on_job_failed() で行う。
    """
    rows = conn.execute(
        """UPDATE processing_jobs
           SET status = 'failed', error_class = 'INTERNAL', last_error = 'lease expired; attempts exhausted',
               lease_until = NULL, lease_owner = NULL, updated_at = MAX(updated_at + 1, ?)
           WHERE status IN ('leased','processing') AND lease_until IS NOT NULL AND lease_until < ? AND attempts >= max_attempts
           RETURNING *""",
        (now, now),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def sweep_expired(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れたジョブを pending に戻して返す。返したジョブは呼び出し側がコミット後に配信する（§14）。"""
    rows = conn.execute(
        """UPDATE processing_jobs
           SET status = 'pending', lease_until = NULL, lease_owner = NULL, last_error = 'lease expired', updated_at = MAX(updated_at + 1, ?)
           WHERE status IN ('leased','processing') AND lease_until IS NOT NULL AND lease_until < ?
           RETURNING *""",
        (now, now),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def count_jobs(conn: sqlite3.Connection, meeting_id: str | None, job_type: str, statuses: list[str]) -> int:
    ph = ",".join("?" for _ in statuses)
    if meeting_id is None:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM processing_jobs WHERE job_type = ? AND status IN ({ph})", (job_type, *statuses)
        ).fetchone()
    else:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM processing_jobs WHERE meeting_id = ? AND job_type = ? AND status IN ({ph})",
            (meeting_id, job_type, *statuses),
        ).fetchone()
    return int(row["n"])


def active_stt_models(conn: sqlite3.Connection, now: int, job_types: tuple[str, ...] = ("transcribe_chunk",)) -> set[str | None]:
    """実行中か、いま lease できる STT のジョブ（job_types）が使う STT モデル（ジョブの指定、無ければ会議に記録したモデル）。
    どちらも無いジョブは選定中のモデルで走るので None を入れる。モデルの決め方は handlers.handle_transcribe と同じ。"""
    placeholders = ",".join("?" for _ in job_types)
    rows = conn.execute(
        f"""SELECT DISTINCT COALESCE(j.model_name, m.stt_model_used) AS name
           FROM processing_jobs j JOIN meetings m ON m.id = j.meeting_id
           WHERE j.job_type IN ({placeholders})
             AND (j.status IN ('leased','processing') OR (j.status IN ('pending','retrying') AND j.next_run_at <= ?))""",
        (*job_types, now),
    ).fetchall()
    return {r["name"] for r in rows}


def retry_job(conn: sqlite3.Connection, job_id: str) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'pending', attempts = 0, error_class = NULL, last_error = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND status = 'failed'",
        (now_ms(), job_id),
    )
    return cur.rowcount == 1


def delete_finished_job(conn: sqlite3.Connection, meeting_id: str, job_type: JobType) -> bool:
    """会議単位のジョブ（merge / summary）のうち終端のものを消す。次の insert_job が作り直せるようにする。消したら True。

    会議単位のジョブは一意制約で 1 行しか持てない。完了済みの行が残っていると、後から Chunk が増減しても
    ensure_merge_job の insert_job が「既存」で何もせず、transcript が作り直されない。
    消した後に作り直さなかったら、呼び出し側が今のジョブの全件を流す（events.jobs_event。消えた行は job イベントでは伝わらない）
    """
    cur = conn.execute(
        "DELETE FROM processing_jobs WHERE meeting_id = ? AND job_type = ? AND status IN ('completed','failed','cancelled')",
        (meeting_id, job_type),
    )
    return cur.rowcount > 0


def record_input_transcript_version(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, version: int) -> bool:
    """要約の試行が合成に使う transcript の版を控える（lease の現行の所有者だけ）。

    ワーカーが合成の途中で落ちると失敗は報告されず、Sweeper は lease 切れでしか知らない。控えた版を今の版と比べ、
    進んでいれば古い版に対する試行として回数に数えずに戻す（list_expired_stale_summaries）。lease_job が消すので、
    控える前に落ちた試行は前の試行の版で比べられない（比べると、落ち続ける試行を回数を戻して際限なく繰り返す）
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET input_transcript_version = ? WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (version, job_id, owner, attempts),
    )
    return cur.rowcount == 1


def record_attempt_stt_model(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, model_name: str) -> bool:
    """model_name の無い STT のジョブ（手動 STT）の試行が使うモデルを控える（lease の現行の所有者だけ）。

    ワーカーごと落ちた試行は失敗を報告しないので、Sweeper は控えたモデルでしか、会議のモデルの方が小さいかを決められない
    （pipeline.retry_on_smaller_model）。model_name には書かない。書くと次の試行の指定になり、試行の間に利用者が設定のモデルを変えても、
    前のモデルのまま走る。lease_job が消すので、控える前に落ちた試行を前の試行のモデルで比べない
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET attempt_stt_model = ? WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (model_name, job_id, owner, attempts),
    )
    return cur.rowcount == 1


def attempt_stt_model(conn: sqlite3.Connection, job_id: str) -> str | None:
    """最後の試行が控えたモデル（record_attempt_stt_model）。控えていなければ None。"""
    row = conn.execute("SELECT attempt_stt_model AS name FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
    return None if row is None else row["name"]


def mark_job_committed(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """ハンドラが結果をコミットするトランザクションの中で、実行中の試行を completed にする（lease の現行の所有者だけ）。

    lease は外さない。続く Runner の finish_job（lease_owner と attempts の条件）がそのまま当たり、所要時間とモデル名を記録して
    lease を外す。finish_job の前にワーカーが落ちても、Sweeper（leased / processing だけを見る）はこの行を拾わないので、
    コミット済みの結果を作り直さず、failed にもしない。使うのは STT（handle_transcribe。failed のジョブは merge を止める）・
    merge（handle_merge。戻すと版だけが進み、要約まで終えた会議が transcribed に戻る）・要約（handle_summary）。
    結果をコミットした merge は completed なので、その後に終わった撮り直し・手動 STT は、Runner の記録を待たずに
    この行を消して merge を作り直せる（delete_finished_job）。要約では、その後に transcript の版が進んでも
    list_expired_stale_summaries が戻さない（戻すと、§12.7 で利用者の操作に限る「進んだ後の再生成」が自動で走る）
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'completed', updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def mark_job_unreadable(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, message: str) -> bool:
    """録音を読めなかった試行を、Chunk を missing にするトランザクションの中で failed（INVALID_AUDIO）にする（lease の現行の所有者だけ）。

    lease は外さない（mark_job_committed と同じ。続く Runner の finish_job がそのまま当たる）。別のトランザクションにすると、その間に入った修復の
    再 PUT は戻すジョブを見つけられず、その間に落ちると Sweeper が lease 切れ（INTERNAL）として failed にするので、後の再 PUT でも戻らない
    （pipeline.restart_unreadable_jobs は INVALID_AUDIO だけを戻す）。一緒に記録すれば、録音が欠けている間は必ず戻せるジョブがある。
    記録した後に再 PUT が待機に戻したジョブは、試行回数が変わっているので、Runner の finish_job は当たらない
    """
    cur = conn.execute(
        """UPDATE processing_jobs SET status = 'failed', error_class = 'INVALID_AUDIO', last_error = ?, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ?""",
        (message[:2000], now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def list_expired_stale_summaries(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れた要約ジョブのうち、控えた版（record_input_transcript_version）が今の会議の版と違うもの。控えていなければ含めない。

    要約をコミットした試行は含めない。handle_summary は要約と同じトランザクションでジョブを completed にする（mark_job_committed）ので、
    leased / processing だけを見るこの条件に当たらない。版の比較は、まだ要約をコミットしていない試行だけに掛かる
    """
    rows = conn.execute(
        """SELECT j.* FROM processing_jobs j JOIN meetings m ON m.id = j.meeting_id
           WHERE j.job_type = 'synthesize_minutes' AND j.status IN ('leased','processing')
             AND j.lease_until IS NOT NULL AND j.lease_until < ?
             AND j.input_transcript_version IS NOT NULL AND j.input_transcript_version != m.transcript_version""",
        (now,),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def requeue_job(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """実行中の試行を取り消し、同じ行を pending に戻す（lease の現行の所有者だけ。試行回数は戻す）。

    ハンドラが結果を捨ててやり直すときに使う（handle_summary：合成の間に transcript の版が進んだ）。Sweeper も、合成の途中で
    落ちた要約の試行の版が古いときに使う（sweeper.sweep_once。lease を外す前に呼ぶ）。lease を外すので、
    戻った後の Runner の finish_job（lease_owner と attempts の条件）は 0 行になり、この試行を completed にしない。
    """
    cur = conn.execute(
        """UPDATE processing_jobs
           SET status = 'pending', attempts = attempts - 1, lease_owner = NULL, lease_until = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ?""",
        (now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def reset_job_for_rerun(conn: sqlite3.Connection, meeting_id: str, job_type: JobType) -> None:
    """merge / summary の再実行：同じ行を pending に戻す（基本設計 §8.5）。"""
    conn.execute(
        "UPDATE processing_jobs SET status = 'pending', attempts = 0, error_class = NULL, last_error = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?) WHERE meeting_id = ? AND job_type = ?",
        (now_ms(), meeting_id, job_type),
    )


# ---- transcript_segments ----

_SEGMENT_COLUMNS = ("id, meeting_id, chunk_id, source, segment_index, start_ms, end_ms, text, normalized_text, "
                    "language, confidence, no_speech_prob, merged_version, merge_reason, speaker_id, speaker_confidence, created_at")


def insert_segments(conn: sqlite3.Connection, segments: list[Segment], *,
                    job_id: str, owner: str, attempts: int, staged: bool = False) -> int:
    """UNIQUE (chunk_id, segment_index) + INSERT OR IGNORE（Invariant 5）。

    書き込み前に lease を検証する。完了報告を弾くだけでは不十分で、リースが切れた旧ワーカーの
    結果が先に UNIQUE 行を埋めると、正規の再試行の結果が INSERT OR IGNORE で黙って捨てられる。
    検証と INSERT は同じトランザクションで行う（呼び出し側が write() で開いている）。
    staged=True は撮り直しの結果を staged_segments に書く（先に stage_replacement を呼ぶ）。
    """
    if not lease_is_current(conn, job_id, owner, attempts):
        return 0        # 失効したワーカーの結果は破棄する
    table = "staged_segments" if staged else "transcript_segments"
    n = 0
    for s in segments:
        cur = conn.execute(
            f"INSERT OR IGNORE INTO {table} ({_SEGMENT_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (s.id, s.meeting_id, s.chunk_id, s.source, s.segment_index, s.start_ms, s.end_ms, s.text,
             s.normalized_text, s.language, s.confidence, s.no_speech_prob, s.merged_version, s.merge_reason,
             s.speaker_id, s.speaker_confidence, s.created_at),
        )
        n += cur.rowcount
    return n


def insert_sync_sample(conn: sqlite3.Connection, meeting_id: str, source: str, sequence_no: int,
                       sampled_at: int, drift_ms: float) -> None:
    """基本設計 §16.3.1。冪等再送で重複しないよう INSERT OR IGNORE。"""
    conn.execute(
        """INSERT OR IGNORE INTO sync_samples
           (meeting_id, source, sequence_no, sampled_at_epoch_ms, frame_clock_drift_ms, created_at)
           VALUES (?,?,?,?,?,?)""",
        (meeting_id, source, sequence_no, sampled_at, drift_ms, now_ms()),
    )


# mic と system は開始時刻が違うので sequence_no では揃わない。時刻が最も近いものを組にする。
# 片側が停止した後の孤立サンプルを拾わないよう、30 秒（Chunk 1 個ぶん）より離れた組は捨てる。
SYNC_PAIR_MAX_GAP_MS = 30_000


def sync_drift_percentiles(conn: sqlite3.Connection, meeting_id: str) -> dict[str, float] | None:
    """基本設計 §16.3.1。保存済みサンプルから p95 / p99 を返す。system が無ければ None。

    毎回 SQLite から計算するので、サーバーを再起動しても同じ値になる（メモリ上のキャッシュを持たない）。
    """
    rows = conn.execute(
        "SELECT source, sampled_at_epoch_ms AS t, frame_clock_drift_ms AS d FROM sync_samples WHERE meeting_id = ? ORDER BY t",
        (meeting_id,),
    ).fetchall()
    mic = [(r["t"], r["d"]) for r in rows if r["source"] == "mic"]
    system = [(r["t"], r["d"]) for r in rows if r["source"] == "system"]
    if not mic or not system:
        return None
    deltas: list[float] = []
    for t_sys, d_sys in system:
        t_mic, d_mic = min(mic, key=lambda m: abs(m[0] - t_sys))
        if abs(t_mic - t_sys) > SYNC_PAIR_MAX_GAP_MS:
            continue
        delta = abs(d_mic - d_sys)
        if math.isfinite(delta):      # 有限の値どうしでも、差は無限大になりうる。JSON にできず、会議の詳細が 500 になる
            deltas.append(delta)
    if not deltas:
        return None
    deltas.sort()
    return {"p95": _percentile(deltas, 95), "p99": _percentile(deltas, 99)}


def _percentile(sorted_values: list[float], p: int) -> float:
    """nearest-rank。クライアント §6 の percentile と同じ定義にする。"""
    idx = min(len(sorted_values) - 1, max(0, math.ceil(p / 100 * len(sorted_values)) - 1))
    return sorted_values[idx]


def list_segments(conn: sqlite3.Connection, meeting_id: str, merged_version: int | None = None) -> list[Segment]:
    if merged_version is None:
        rows = conn.execute(
            "SELECT * FROM transcript_segments WHERE meeting_id = ? ORDER BY source, start_ms, segment_index", (meeting_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transcript_segments WHERE meeting_id = ? AND merged_version = ? ORDER BY start_ms, source",
            (meeting_id, merged_version),
        ).fetchall()
    return [_row(Segment, r) for r in rows]


def delete_segments_of_chunk(conn: sqlite3.Connection, chunk_id: str) -> None:
    conn.execute("DELETE FROM transcript_segments WHERE chunk_id = ?", (chunk_id,))


def has_merged_segments(conn: sqlite3.Connection, chunk_id: str) -> bool:
    """一度 merge を通った行（merge_reason が付く）が Chunk にあるか。公開中の版に載っていることがあるので、その場で消さずに
    入れ替えの経路（stage_replacement）で置き換える（§12 handle_transcribe・on_vad_completed。STT の再実行の後の Chunk）。

    merge を通っていない行（ハンドラが Chunk の completed と同じトランザクションで書いた直後の行。Phase 3 の Live の結果）は含めない。
    """
    return conn.execute(
        "SELECT 1 FROM transcript_segments WHERE chunk_id = ? AND merge_reason IS NOT NULL LIMIT 1", (chunk_id,)
    ).fetchone() is not None


def stage_replacement(conn: sqlite3.Connection, meeting_id: str, chunk_id: str) -> None:
    """完了済みの Chunk の撮り直しを始める。前の撮り直しでまだ merge されていない結果は捨てる（staged_segments は CASCADE）。

    この時点で終わっていない merge ジョブ（一意制約で多くて 1 行）の id を控える（has_replacements_staged_during）
    """
    conn.execute("DELETE FROM segment_replacements WHERE chunk_id = ?", (chunk_id,))
    open_merge = conn.execute(
        "SELECT id FROM processing_jobs WHERE meeting_id = ? AND job_type = 'merge_transcript' "
        "AND status IN ('pending','leased','processing','retrying')",
        (meeting_id,),
    ).fetchone()
    conn.execute("INSERT INTO segment_replacements (chunk_id, meeting_id, created_at, staged_during_merge) VALUES (?,?,?,?)",
                 (chunk_id, meeting_id, now_ms(), open_merge["id"] if open_merge is not None else None))


def promote_replacements(conn: sqlite3.Connection, meeting_id: str) -> int:
    """撮り直した Chunk の segments を staged_segments から transcript_segments へ入れ替える。戻り値は Chunk 数。

    run_merge が版を上げるのと同じトランザクションで呼ぶ。merge が失敗すれば入れ替えごと巻き戻り、公開中の版が残る。
    消した行を引用している要約は書き換えない。クライアントが表示中の transcript と照合して、生成時の引用として出す（基本設計 §12.7）。
    """
    rows = conn.execute("SELECT chunk_id FROM segment_replacements WHERE meeting_id = ? ORDER BY chunk_id", (meeting_id,)).fetchall()
    for r in rows:
        conn.execute("DELETE FROM transcript_segments WHERE chunk_id = ?", (r["chunk_id"],))
        conn.execute(f"INSERT INTO transcript_segments ({_SEGMENT_COLUMNS}) SELECT {_SEGMENT_COLUMNS} FROM staged_segments WHERE chunk_id = ?",
                     (r["chunk_id"],))
    conn.execute("DELETE FROM segment_replacements WHERE meeting_id = ?", (meeting_id,))
    return len(rows)


def has_replacements(conn: sqlite3.Connection, meeting_id: str) -> bool:
    """まだ merge で入れ替えていない撮り直し（segment_replacements）があるか。"""
    return conn.execute("SELECT 1 FROM segment_replacements WHERE meeting_id = ? LIMIT 1", (meeting_id,)).fetchone() is not None


def has_replacements_staged_during(conn: sqlite3.Connection, meeting_id: str, merge_job_id: str) -> bool:
    """merge_job_id の merge が終わる前に置いた、まだ入れ替えていない撮り直しがあるか（pipeline.on_job_failed の merge の分岐）。"""
    return conn.execute(
        "SELECT 1 FROM segment_replacements WHERE meeting_id = ? AND staged_during_merge = ? LIMIT 1", (meeting_id, merge_job_id)
    ).fetchone() is not None


def set_merge_result(conn: sqlite3.Connection, segment_id: str, merged_version: int | None, reason: str) -> None:
    conn.execute(
        "UPDATE transcript_segments SET merged_version = ?, merge_reason = ? WHERE id = ?",
        (merged_version, reason, segment_id),
    )


# ---- summaries / notes ----

def insert_summary(conn: sqlite3.Connection, s: SummaryVersion) -> None:
    conn.execute(
        """INSERT INTO meeting_summary_versions
           (id, meeting_id, version, transcript_version, model_name, prompt_version, result_json,
            raw_response_json, validation_json, generated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (s.id, s.meeting_id, s.version, s.transcript_version, s.model_name, s.prompt_version, s.result_json,
         s.raw_response_json, s.validation_json, s.generated_at),
    )


def latest_summary(conn: sqlite3.Connection, meeting_id: str, version: int | None = None) -> SummaryVersion | None:
    if version is None:
        row = conn.execute(
            "SELECT * FROM meeting_summary_versions WHERE meeting_id = ? ORDER BY version DESC LIMIT 1", (meeting_id,)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM meeting_summary_versions WHERE meeting_id = ? AND version = ?", (meeting_id, version)
        ).fetchone()
    return _row(SummaryVersion, row)


def next_summary_version(conn: sqlite3.Connection, meeting_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) AS v FROM meeting_summary_versions WHERE meeting_id = ?", (meeting_id,)
    ).fetchone()
    return int(row["v"]) + 1


def get_notes(conn: sqlite3.Connection, meeting_id: str) -> Notes | None:
    return _row(Notes, conn.execute("SELECT * FROM meeting_notes WHERE meeting_id = ?", (meeting_id,)).fetchone())


def notes_revision(conn: sqlite3.Connection, meeting_id: str) -> int:
    """次の保存が If-Match に使う revision。ノートがまだ無ければ最初の番号（0。同じ ID の会議を前に削除していれば delete_meeting が控えた番号）。"""
    row = conn.execute(
        """SELECT COALESCE((SELECT revision FROM meeting_notes WHERE meeting_id = ?),
                           (SELECT revision FROM retired_note_revisions WHERE meeting_id = ?), 0) AS revision""",
        (meeting_id, meeting_id),
    ).fetchone()
    return int(row["revision"])


def put_notes(conn: sqlite3.Connection, meeting_id: str, blocknote_json: str, expected_revision: int,
              last_applied_summary_version: int | None, *, keep_summary_version: bool = False) -> Notes | None:
    """楽観ロック。expected_revision が現在値（notes_revision。まだ無ければ最初の番号）と一致しなければ None（呼び出し側が 409）。無条件の上書きはできない。

    last_applied_summary_version の None は「要約を反映していない」で、前の値を消す。要求が省略したときは keep_summary_version=True で前の値を残す
    """
    if expected_revision != notes_revision(conn, meeting_id):
        return None
    t = now_ms()
    current = get_notes(conn, meeting_id)
    if current is None:
        conn.execute(
            "INSERT INTO meeting_notes (meeting_id, blocknote_json, revision, last_applied_summary_version, updated_at) VALUES (?,?,?,?,?)",
            (meeting_id, blocknote_json, expected_revision + 1, last_applied_summary_version, t),
        )
        return get_notes(conn, meeting_id)
    if keep_summary_version:
        last_applied_summary_version = current.last_applied_summary_version
    conn.execute(
        "UPDATE meeting_notes SET blocknote_json = ?, revision = revision + 1, last_applied_summary_version = ?, updated_at = ? WHERE meeting_id = ?",
        (blocknote_json, last_applied_summary_version, t, meeting_id),
    )
    return get_notes(conn, meeting_id)


# ---- settings / metrics ----

def get_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
    return {r["key"]: json.loads(r["value_json"]) for r in rows}


def put_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO settings (key, value_json, updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
        (key, json.dumps(value), now_ms()),
    )


def record_metric(conn: sqlite3.Connection, metric: str, amount: float, *, model_name: str | None = None,
                  meeting_id: str | None = None) -> None:
    conn.execute(
        "INSERT INTO usage_metrics (metric, model_name, meeting_id, amount, recorded_at) VALUES (?,?,?,?,?)",
        (metric, model_name, meeting_id, amount, now_ms()),
    )
