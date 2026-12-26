# minutes_local/jobs/pipeline.py
"""finalize → vad → transcribe → merge → summary のジョブ生成規則。基本設計 §9.5 / §12.1。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job
from ..hw.tiers import is_smaller_stt
from ..storage.files import sha256_file

BLOCKING_STT = ("pending", "queued", "processing")


def chunk_file_intact(data_dir: Path, chunk: AudioChunk) -> bool:
    """登録済み Chunk のファイルが存在し、sha256 が登録時と一致するか。finalize と起動時の回収（sweeper）が同じ規則で照合する。

    確かめる・読む途中のファイルシステムのエラー（権限・ディレクトリ・照合中の削除など）は「欠損」として False にする。
    例外のまま上げると、起動時の回収がサーバーの起動ごと止まり、finalize は 500 になる（409 で再送させるべき状態）。
    """
    path = data_dir / chunk.local_path
    try:
        return path.is_file() and sha256_file(path) == chunk.sha256
    except OSError:
        return False


def missing_chunk_files(data_dir: Path, chunks: list[AudioChunk]) -> list[AudioChunk]:
    """ファイルが無くなっている（確かめられない）Chunk。内容は見ない（finalize が chunk_file_intact の照合の後に、書き込みロックの中で使う）。"""
    def present(chunk: AudioChunk) -> bool:
        try:
            return (data_dir / chunk.local_path).is_file()
        except OSError:
            return False
    return [c for c in chunks if not present(c)]


def on_finalized(conn: sqlite3.Connection, meeting_id: str) -> int:
    """全 Chunk に vad_chunk を生成し、meeting を transcribing にする。戻り値は新規ジョブ数。"""
    created = 0
    for chunk in repo.list_chunks(conn, meeting_id):
        if repo.insert_job(conn, meeting_id, "vad_chunk", chunk_id=chunk.id) is not None:
            created += 1
    repo.set_meeting_status(conn, meeting_id, "transcribing")
    if created == 0:
        # Chunk が 1 件もない会議（開始直後の停止など。Phase 1 のクライアントは 0 件でも確定する）は、
        # 完了を契機に merge を起こす vad ジョブがない。ここで判定しないと transcribing のまま止まる
        ensure_merge_job(conn, meeting_id)
    return created


def on_vad_completed(conn: sqlite3.Connection, chunk: AudioChunk, has_voice: bool, model_name: str | None) -> tuple[bool, str | None]:
    """has_voice（サンプリングで STT に回す無音の Chunk も、呼び出し側が True で渡す）なら transcribe_chunk を生成、そうでなければ skipped。
    戻り値は（結果を適用したか, 作った transcribe ジョブの id）。
    id は呼び出し側がコミット後にイベントを流すのに使う（作らなかった・既存なら None）。

    適用するのは Chunk が pending のときだけ。VAD の結果をコミットした後、finish_job の前に lease が切れて回数切れで
    回収された vad ジョブを再試行すると、既に queued / completed の Chunk に来る。queued に戻すと、transcribe ジョブは
    既存（一意制約）で作り直されず、Chunk が queued のまま merge を止める（§14）。
    """
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status != "pending":
        ensure_merge_job(conn, chunk.meeting_id)
        return False, None
    created: str | None = None
    if has_voice:
        repo.update_chunk(conn, chunk.id, stt_status="queued")
        created = repo.insert_job(conn, chunk.meeting_id, "transcribe_chunk", chunk_id=chunk.id, model_name=model_name)
    else:
        repo.update_chunk(conn, chunk.id, stt_status="skipped")
        if repo.has_merged_segments(conn, chunk.id):
            # STT の再実行で無音になった Chunk。前の行は公開中の版に載っているので、空の入れ替えを置き、次の merge で消す。
            # ensure_merge_job より先に置く（後だと、ここで作った merge を staged_during_merge に控え、rerun_merge_for_staged の判定が変わる）
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
    ensure_merge_job(conn, chunk.meeting_id)
    return True, created


def on_transcribe_completed(conn: sqlite3.Connection, chunk: AudioChunk) -> str | None:
    """戻り値は作った merge ジョブの id（ensure_merge_job）。呼び出し側がコミット後にイベントを流す。"""
    repo.update_chunk(conn, chunk.id, stt_status="completed")
    return ensure_merge_job(conn, chunk.meeting_id)


def on_transcribe_failed(conn: sqlite3.Connection, chunk: AudioChunk) -> None:
    """failed は merge をブロックする。利用者が retry か exclude_failed を選ぶまで待つ（v4.0 §97〜§98）。

    completed の Chunk は変えない。failed にすると書き込み済みの segments が gap になる（§14）。ハンドラは結果と同じトランザクションで
    ジョブも completed にする（repo.mark_job_committed）ので、結果を書いた試行はここに来ない。念のため残す
    """
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status == "completed":
        return
    repo.update_chunk(conn, chunk.id, stt_status="failed")


def on_job_failed(conn: sqlite3.Connection, job: Job) -> str | None:
    """ジョブが failed で確定した後の後続処理。Runner（ハンドラの失敗）と Sweeper（lease 切れで回数切れ）が同じ規則を使う。

    戻り値は後続処理で作ったジョブの id（作らなければ None）。呼び出し側がコミット後にイベントを流す（完了時の後続ジョブと同じ）。
    Phase 2 で作るのは merge だけ（入れ替え待ちの撮り直しを公開するもの（rerun_merge_for_staged）と、結果をコミットした後に failed に
    なった VAD の後のもの）。Phase 3 の差し替え版は diarize_meeting の失敗でも merge を作る。
    状態の対応は §14 の表。vad_chunk / merge_transcript の失敗では Chunk も会議も変えない（会議の failed は
    merge 済みを意味する。§21.1 MERGED_STATUSES）。Chunk の pending（vad）と merge の未完了が後続を止めたまま、
    失敗したジョブの再試行（POST /jobs/{id}/retry）を待つ。exclude_failed の対象ではない。
    """
    if job.job_type == "transcribe_chunk":
        on_transcribe_failed(conn, job_of_chunk(conn, job))
    elif job.job_type == "synthesize_minutes":
        on_summary_failed(conn, job.meeting_id)
    elif job.job_type == "vad_chunk":
        # Chunk の stt_status を failed にしない。failed は BLOCKING_STT に含まれず、他の Chunk の完了を契機に
        # その Chunk を欠いたまま merge が作られる。pending のままなら ensure_merge_job が止まる。
        # 結果をコミットした後・完了の記録の前に最後の試行の lease が切れたときは、Chunk は pending ではない。最後に終わった Chunk が
        # 無音（skipped）なら、後に merge を作る完了が無いので、ここで作る（作らないと会議は transcribing のまま止まる）
        return ensure_merge_job(conn, job.meeting_id)
    elif job.job_type == "merge_transcript":
        return rerun_merge_for_staged(conn, job)
    return None


def retry_on_smaller_model(conn: sqlite3.Connection, job: Job, ran_with: str | None, next_run_at: int) -> Job | None:
    """回数切れで failed にした STT のジョブを、会議のモデルが使ったモデル（ran_with）より小さければ、そのモデルの再試行に戻す。

    戻り値は戻した行（戻さなければ None）。Runner（再試行できる失敗）と Sweeper（lease 切れ）が、on_job_failed の前に同じトランザクションで呼ぶ。
    会議のモデルは、最後の試行自身か並行したジョブの OOM で落ちる（Runner._downgrade_stt）。回数だけで failed にすると、会議が選んだモデルを
    一度も試さないまま、その Chunk が merge を止める（基本設計 §7.3）。戻すたびに使うモデルは必ず小さくなるので、モデルの段数を超えては続かない。
    試行回数は戻さない。attempts は旧ワーカーを見分ける番号でもあり（repo.lease_is_current）、戻すと次の試行の番号が、lease を失った試行と重なる。
    使ったモデルが分からなければ戻さない（行に model_name の無い手動 STT のジョブの、lease 切れと、推論の前の失敗（音声の読み取りの打ち切りなど））
    """
    if job.job_type != "transcribe_chunk" or ran_with is None:
        return None
    meeting = repo.get_meeting(conn, job.meeting_id)
    if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, ran_with):
        return None
    conn.execute("UPDATE processing_jobs SET status = 'retrying', model_name = ?, next_run_at = ?, updated_at = ? WHERE id = ? AND status = 'failed'",
                 (meeting.stt_model_used, next_run_at, now_ms(), job.id))
    return repo.get_job(conn, job.id)


def retry_failed_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """failed のジョブを待機に戻す（試行回数も戻す）。failed でなければ何もせず False。利用者の再試行と、録音の修復の後の再開が使う。"""
    if not repo.retry_job(conn, job_id):
        return False
    job = repo.get_job(conn, job_id)
    # queued に戻すのは transcribe だけ。vad の再試行で queued にすると、VAD の結果が適用済みの Chunk
    # （completed など）を戻してしまい、transcribe ジョブは既存なので作り直されず止まる（§14）
    # transcribe でも completed の Chunk は戻さない。queued にすると、再試行が失敗したとき on_transcribe_failed が completed を見られず
    # failed（書き込み済みの segments が gap）にする。再試行が成功すれば on_transcribe_completed が completed を書き直す
    if job is not None and job.chunk_id is not None and job.job_type == "transcribe_chunk":
        chunk = repo.get_chunk(conn, job.chunk_id)
        if chunk is not None and chunk.stt_status != "completed":
            repo.update_chunk(conn, job.chunk_id, stt_status="queued")
    return True


def restart_unreadable_jobs(conn: sqlite3.Connection, chunk_id: str) -> list[str]:
    """録音が無事にあると確かめた Chunk の、録音を読めずに failed になった VAD・STT を待機に戻す。戻り値は戻したジョブの id。

    INVALID_AUDIO は再試行しない失敗なので、録音を書き戻すだけでは進まない。確定の再送も、確定済みの会議にはジョブを作らない。戻さないと、
    録音は直ったのに、利用者がジョブを再試行するまで merge が止まる。除外した STT（cancelled）は利用者の判断なので戻さない。
    呼び出し側（Chunk の PUT）が、修復と同じトランザクションで呼び、コミット後にイベントを流す
    """
    rows = conn.execute(
        """SELECT id FROM processing_jobs WHERE chunk_id = ? AND job_type IN ('vad_chunk','transcribe_chunk')
           AND status = 'failed' AND error_class = 'INVALID_AUDIO'""", (chunk_id,)
    ).fetchall()
    return [r["id"] for r in rows if retry_failed_job(conn, r["id"])]


def restart_if_repaired(conn: sqlite3.Connection, job: Job) -> bool:
    """録音を読めずに failed と記録したばかりのジョブを、録音が既に書き戻されていれば待機に戻す。戻したら True。

    missing の記録（_recover_unreadable_chunk）と failed の記録（Runner._on_failure）は別のトランザクションで、確かめ直しの間ロックを待っていた
    再 PUT はその間に入る。その PUT は、まだ failed でないジョブを戻せない（restart_unreadable_jobs）。missing の印が消えていれば修復済み。
    missing と記録した失敗（JobError.chunk_marked_missing）だけに使う（読めた音声の失敗に使うと、印が無いので際限なく戻す）
    """
    chunk = job_of_chunk(conn, job)
    return chunk.save_status != "missing" and job.id in restart_unreadable_jobs(conn, chunk.id)


def rerun_merge_for_staged(conn: sqlite3.Connection, job: Job) -> str | None:
    """failed で確定した merge の後に、入れ替え待ちの撮り直しを公開する merge を作る。戻り値は作った merge の id（作らなければ None）。

    merge の書き込み（入れ替えと版）をコミットした後・finish_job の前に lease が切れ、Sweeper が回数切れで failed にすることがある。
    その間（processing）にコミットした撮り直しは staged に置かれ（handle_transcribe）、Runner が merge の完了を記録するときに
    作り直す merge が入れ替える前提だが、完了は記録されない。failed の行が一意制約で ensure_merge_job を止めるので、
    作り直さないと利用者が merge を再試行するまで撮り直しは公開されない。
    作るのは、この merge が終わる前に置いた撮り直しがあるときだけ（stage_replacement が控えた merge の id。
    has_replacements_staged_during）。前後は時刻ではなく id で決める（同じミリ秒・時計の巻き戻しでも取り違えない）。
    書き込みの前に落ち続けて回数切れになった merge もこれに当たり 1 度は作り直すが、撮り直しが控えたのは前の行の id なので、
    作り直した行も落ちて回数切れになれば作らない（落ち続ける merge を際限なく作り直さない。§8 fail_exhausted_expired の意図）。
    作り直した行も回数切れになったら、自動では作り直さない（has_replacements_staged_during が一致しない）。入れ替え待ちは staged に
    残り、transcript は前の版のまま待つ（受け入れた遅れ。失われはしない）。公開するのは、利用者による failed の merge の再試行か、後の
    撮り直し・手動 STT の完了が作る merge（どちらも控えた id を問わず、会議の入れ替え待ちをすべて入れ替える。promote_replacements）。
    作り直した merge の実行中に置いた撮り直しはその行の id を控えるので、もう 1 度だけ作り直す。
    作るのは ensure_merge_job で、必要な Chunk が pending のまま・vad が残る・未承認の failed transcribe があれば作らない
    （消した行の代わりは、それらが片付いたときの ensure_merge_job が作る）
    """
    if not repo.has_replacements_staged_during(conn, job.meeting_id, job.id):
        return None
    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
    return ensure_merge_job(conn, job.meeting_id)


def ensure_merge_job(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """全 Chunk が終端（completed / skipped / 除外承認済み failed）かつ vad が残っていなければ merge を生成。

    戻り値は作ったジョブの id（作らなかった・既存なら None）。呼び出し側がコミット後にイベントを流すのに使う。
    """
    counts = repo.count_chunks_by_stt(conn, meeting_id)
    if any(counts[s] > 0 for s in BLOCKING_STT):
        return None
    if repo.count_jobs(conn, meeting_id, "vad_chunk", ["pending", "leased", "processing", "retrying"]) > 0:
        return None
    # 未承認の failed transcribe ジョブがあれば待つ
    if repo.count_jobs(conn, meeting_id, "transcribe_chunk", ["failed"]) > 0:
        return None
    return repo.insert_job(conn, meeting_id, "merge_transcript")


def exclude_failed(conn: sqlite3.Connection, meeting_id: str) -> tuple[list[str], str | None]:
    """failed の transcribe ジョブを cancelled にし、merge を進める。戻り値は（除外したジョブの id, 作った merge の id。作らなければ None）。
    呼び出し側がコミット後にイベントを流す。"""
    rows = conn.execute(
        "SELECT id FROM processing_jobs WHERE meeting_id = ? AND job_type = 'transcribe_chunk' AND status = 'failed'",
        (meeting_id,),
    ).fetchall()
    for r in rows:
        # updated_at も進める。画面は updated_at の古い行を捨てる
        conn.execute("UPDATE processing_jobs SET status = 'cancelled', updated_at = ? WHERE id = ?", (now_ms(), r["id"]))
    return [r["id"] for r in rows], ensure_merge_job(conn, meeting_id)


def on_merge_completed(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """基本設計 §12.1：transcribed にし、summary ジョブを生成（INSERT OR IGNORE）。戻り値は作った要約ジョブの id（既存なら None）。
    呼び出し側がコミット後にイベントを流す。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")
    return repo.insert_job(conn, meeting_id, "synthesize_minutes")


def on_summary_started(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "summarizing")


def on_summary_completed(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "completed")


def on_summary_deferred(conn: sqlite3.Connection, meeting_id: str) -> None:
    """要約が retrying に戻った：transcribed に戻し、transcript の閲覧を妨げない。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")


def on_summary_failed(conn: sqlite3.Connection, meeting_id: str) -> None:
    """transcript は残る（Invariant 2）。meeting は failed だが transcribed 版の閲覧は可能。

    completed の会議は変えない（要約をコミット済み）。ハンドラは要約と同じトランザクションでジョブも completed にする
    （repo.mark_job_committed）ので、finish_job の前に lease が切れても Sweeper は回収せず、ここには来ない。ハンドラの失敗（Runner）
    では、mark_processing の時点で on_summary_started が summarizing にしているので completed は来ない（§14）。念のため残す
    """
    current = repo.get_meeting(conn, meeting_id)
    if current is not None and current.status == "completed":
        return
    repo.set_meeting_status(conn, meeting_id, "failed")


def request_regenerate_summary(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.reset_job_for_rerun(conn, meeting_id, "synthesize_minutes")
    repo.insert_job(conn, meeting_id, "synthesize_minutes")


def request_rerun_stt(conn: sqlite3.Connection, meeting_id: str, stt_model: str | None) -> int:
    """STT 再実行：chunk を pending に戻し、vad からやり直す（基本設計 §10.5）。

    公開中の segments は消さない。やり直しの結果は撮り直しと同じく staged に置き、merge が版を上げるのと同じトランザクションで
    入れ替える（handle_transcribe・on_vad_completed・repo.promote_replacements）。やり直しの間も前の版を欠かさずに返し、
    STT に失敗して除外した Chunk は前の行のまま merge する（gap にしない。§18 render_lines）。
    入れ替えで消えた segments を引用している要約は書き換えない（基本設計 §12.7「transcript が進んだ後の引用」）。
    """
    # ジョブは行ごと消す。実行中のハンドラは lease の検査（行がない）で結果を書けなくなる（§8 lease_is_current）
    conn.execute("DELETE FROM processing_jobs WHERE meeting_id = ?", (meeting_id,))
    # まだ merge されていない撮り直しの結果も捨てる（残すと、やり直しで失敗・除外した Chunk に古い撮り直しの結果が入る）
    conn.execute("DELETE FROM segment_replacements WHERE meeting_id = ?", (meeting_id,))
    # merge を通っていない行（merge 前の再実行・merge 待ちの手動 STT の結果）はどの版にも載っていないので捨てる。残すと、
    # やり直しの VAD が無音にした Chunk（has_merged_segments が偽で入れ替えを置かない）の行を後の merge が公開する
    conn.execute("DELETE FROM transcript_segments WHERE meeting_id = ? AND merge_reason IS NULL", (meeting_id,))
    for chunk in repo.list_chunks(conn, meeting_id):
        repo.update_chunk(conn, chunk.id, stt_status="pending")
    repo.update_meeting(conn, meeting_id, stt_model_used=stt_model, status="transcribing")
    return on_finalized(conn, meeting_id)


def job_of_chunk(conn: sqlite3.Connection, job: Job) -> AudioChunk:
    if job.chunk_id is None:
        raise ValueError(f"job {job.id} has no chunk")
    chunk = repo.get_chunk(conn, job.chunk_id)
    if chunk is None:
        raise ValueError(f"chunk {job.chunk_id} not found")
    return chunk
