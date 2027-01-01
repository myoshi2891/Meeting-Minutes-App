# minutes_local/api/routes_meetings.py
"""基本設計 §14 の会議・transcript・summary・notes・settings。"""
from __future__ import annotations

import json
import re
from functools import partial
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from ..db import repo
from ..jobs import pipeline
from ..jobs.events import jobs_event
from ..jobs.handlers import _write_off_loop
from ..jobs.selection import refresh_llm, refresh_stt
from ..storage import deletion
from .common import MERGED_STATUSES, POST_FINALIZE_STATUSES, clean_settings, error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# If-Match に載せるノートの revision（0 以上の 10 進数）。str.isdigit() は「²」も通し、int() は 4300 桁を超えると例外になる
REVISION = re.compile(r"[0-9]{1,18}")
# SQLite の INTEGER に収まる番号。収まらない int を渡すと OverflowError で 500 になる
SqliteInt = Annotated[int, Field(ge=-2**63, le=2**63 - 1)]


class RerunRequest(BaseModel):
    sttModel: str | None = None


class NotesPutRequest(BaseModel):
    blocknoteJson: Any
    lastAppliedSummaryVersion: SqliteInt | None = None


class SettingsPutRequest(BaseModel):
    language: str | None = None
    sttModel: str | None = None
    llmModel: str | None = None
    vadSamplingRatio: float | None = None


@router.get("/meetings")
async def list_meetings(request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        ms = repo.list_meetings(conn)
    return {"meetings": [{"meetingId": m.id, "title": m.title, "status": m.status, "createdAt": m.created_at,
                          "transcriptVersion": m.transcript_version, "generation": m.generation} for m in ms]}


@router.get("/meetings/{meeting_id}")
async def meeting_detail(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
        stt_counts = repo.count_chunks_by_stt(conn, meeting_id)
        latest = repo.latest_summary(conn, meeting_id)
        drift = repo.sync_drift_percentiles(conn, meeting_id)      # 基本設計 §16.3.1
    return {
        "meetingId": m.id, "title": m.title, "status": m.status,
        "chunkCounts": {"mic": sum(1 for c in chunks if c.source == "mic"), "system": sum(1 for c in chunks if c.source == "system")},
        "sttStatusCounts": stt_counts, "transcriptVersion": m.transcript_version,
        "latestSummaryVersion": latest.version if latest else None,
        "sttModelUsed": m.stt_model_used, "llmModelUsed": m.llm_model_used, "syncDriftMs": drift,
        "generation": m.generation,      # DELETE の If-Match に使う
    }


@router.delete("/meetings/{meeting_id}", status_code=204)
async def delete_meeting(meeting_id: str, request: Request, if_match: Annotated[str | None, Header()] = None) -> Response:
    ctx = get_ctx(request)
    # If-Match（会議の世代。GET が返す）は必須。会議 ID だけだと、応答が失われて送り直した削除が、その間に同じ ID で作り直した会議の録音を消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    recordings_dir = ctx.settings.recordings_dir
    moved: Path | None = None      # 退けた録音の元の場所
    try:
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, meeting_id)
            if m is not None and m.generation == if_match:
                recordings = recordings_dir / meeting_id
                if any(same_directory(recordings, recordings_dir / v.id) for v in repo.list_case_variants(conn, meeting_id)):
                    # 大文字小文字だけが違う ID の会議と、録音のディレクトリを共有している（区別しないファイルシステム）。消すと、残る会議の録音も消える。
                    # 作成時に断る（routes_phase1 create_meeting）ので、ここに来るのはその検査より前からある行だけ
                    return JSONResponse(error_body("VALIDATION", "recordings are shared with a meeting whose id differs only in case"), status_code=422)
                # 録音を消し始めるのは、行の削除が確定した後（storage/deletion.py）。先に消し始めると、途中の失敗・中断で、残った会議の録音が欠ける。
                # 書き込みロックの中で退け、Chunk の PUT（登録・修復の書き込み）と重ねない
                registered = deletion.registered_audio(conn, meeting_id)      # 行を消す前に読む
                # 照合は録音をすべて読むので、イベントループの外で行う。取り消されても、読み終わるまでロックを持つ（_write_off_loop）。行を消した後は
                # await を挟まない（失敗したとき、ロックを手放した後に録音を戻すので、その前にほかの要求を割り込ませない）
                check = partial(deletion.check_before_set_aside, recordings_dir, recordings, m.generation, registered)
                ours = await _write_off_loop(check)
                repo.delete_meeting(conn, meeting_id)
                deletion.set_aside(recordings_dir, recordings, m.generation, registered, ours)
                moved = recordings
            elif not deletion.is_set_aside(recordings_dir, if_match) or repo.get_meeting_by_generation(conn, if_match) is not None:
                # 世代が違えば、指した会議はもう無い（削除は済んでいる）。録音だけを消し終えていなければ、下で続きを消す
                return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    except BaseException:
        # 失敗（COMMIT の失敗を含む）で会議の行は残った。ロックは外れているが、ここまで await を挟まないので、ほかの要求・ジョブは割り込まない
        if moved is not None:
            deletion.put_back(recordings_dir, moved, if_match)
        raise
    # ここから先に失敗しても会議は残らない。500 を返し、録音は退けたまま残る（同じ要求の送り直しか、次の起動で消す）
    await ctx.db.flush()
    deletion.discard(recordings_dir, if_match)
    return Response(status_code=204)


@router.get("/meetings/{meeting_id}/transcript")
async def transcript(meeting_id: str, request: Request, version: int | None = None) -> Any:
    from ..merge.merger import render_lines
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        v = m.transcript_version
        if version is not None and version != v:
            # 読めるのは今の版だけ（run_merge は残す行の版を新しい版に付け替える）。空の一覧を 200 で返すと、発話の無い会議と区別できない
            return JSONResponse(error_body("NOT_FOUND", "transcript version not available"), status_code=404)
        segs = repo.list_segments(conn, meeting_id, merged_version=v)
        chunks = {c.id: c for c in repo.list_chunks(conn, meeting_id)}
        _, gaps = render_lines(conn, meeting_id, v)
    return {
        "meetingId": meeting_id, "transcriptVersion": v,
        "segments": [{"id": s.id, "source": s.source, "startMs": s.start_ms, "endMs": s.end_ms, "text": s.text,
                      "confidence": s.confidence, "language": s.language,
                      "chunkSequenceNo": chunks[s.chunk_id].sequence_no if s.chunk_id in chunks else -1,
                      "speakerId": s.speaker_id} for s in segs],
        "gaps": [{"source": g.source, "startMs": g.start_ms, "endMs": g.end_ms} for g in gaps],
    }


@router.get("/meetings/{meeting_id}/segments")
async def segments(meeting_id: str, request: Request, includeRejected: bool = False) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        segs = repo.list_segments(conn, meeting_id)
    if not includeRejected:
        segs = [s for s in segs if s.merged_version is not None]
    return {"meetingId": meeting_id, "segments": [s.model_dump() for s in segs]}


@router.get("/meetings/{meeting_id}/summary")
async def summary(meeting_id: str, request: Request, version: SqliteInt | None = None) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        s = repo.latest_summary(conn, meeting_id, version)
    if s is None:
        return JSONResponse(error_body("NOT_FOUND", "summary not found"), status_code=404)
    return {"meetingId": meeting_id, "version": s.version, "summary": json.loads(s.result_json),
            "validation": json.loads(s.validation_json)}


@router.post("/meetings/{meeting_id}/summary/regenerate", status_code=202)
async def regenerate(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None or m.transcript_version == 0:
            return JSONResponse(error_body("VALIDATION", "transcript not ready"), status_code=422)
        if not pipeline.request_regenerate_summary(conn, meeting_id):
            return JSONResponse(error_body("VALIDATION", "summary is already running"), status_code=422)
        jobs = [j for j in repo.list_jobs(conn, meeting_id) if j.job_type == "synthesize_minutes"]
        events = job_events(conn, [j.id for j in jobs])
    # コミットの後に流す（retry と同じ。流さないと、ほかのジョブが走っている間、開いている画面は completed のまま）
    for target, event in events:
        ctx.events.publish(target, event)
    return {"jobId": jobs[0].id if jobs else None}


@router.post("/meetings/{meeting_id}/transcript/rerun", status_code=202)
async def rerun(meeting_id: str, req: RerunRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと会議が transcribing に進み、以後の Chunk の PUT が「確定済み」の 409 になる
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        if req.sttModel is not None and req.sttModel not in ctx.models.installed_stt:
            # 未配置のモデルで作り直すと、全 Chunk が MODEL_MISSING の待機に入る（前の版のまま transcript が進まない）
            return JSONResponse(error_body("VALIDATION", "stt model is not installed"), status_code=422)
        n = pipeline.request_rerun_stt(conn, meeting_id, req.sttModel)
        restarted = repo.get_meeting(conn, meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # ジョブは行ごと作り直した（前の id はもう無い）。今の全件を 1 つのイベントで流し、画面のジョブを置き換えさせる（job イベントでは消えた id を伝えられない）
    ctx.events.publish(meeting_id, replaced)
    # 会議は transcribing に戻った。finalize と同じくコミットの後に流す（流さないと、開いている画面は最初のジョブが始まるまで前の状態のまま）
    if restarted is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": restarted.status})
    return {"jobsCreated": n}


@router.get("/meetings/{meeting_id}/notes")
async def get_notes(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            # 控えた revision（repo.delete_meeting）は返さない。消した会議の画面が自分の revision とみなし、作り直した会議の最初のノートとして保存できてしまう
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        n = repo.get_notes(conn, meeting_id)
        revision = repo.notes_revision(conn, meeting_id)
    if n is None:
        # 最初の保存はこの revision を If-Match に付ける。同じ ID の会議を前に削除していれば 0 ではない（repo.delete_meeting）
        return {"meetingId": meeting_id, "blocknoteJson": None, "revision": revision, "lastAppliedSummaryVersion": None}
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.put("/meetings/{meeting_id}/notes")
async def put_notes(meeting_id: str, req: NotesPutRequest, request: Request,
                    if_match: Annotated[str | None, Header()] = None) -> Any:
    ctx = get_ctx(request)
    # If-Match は必須（基本設計 §14）。無い・読めないときに無条件の上書きとして通すと、別の画面の新しい保存を 409 なしで消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    if REVISION.fullmatch(if_match) is None:
        return JSONResponse(error_body("VALIDATION", "If-Match must be a revision number"), status_code=422)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 反映した要約の版は、null なら消し、省略なら前の値のままにする
        n = repo.put_notes(conn, meeting_id, json.dumps(req.blocknoteJson, ensure_ascii=False), int(if_match), req.lastAppliedSummaryVersion,
                           keep_summary_version="lastAppliedSummaryVersion" not in req.model_fields_set)
    if n is None:
        return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "revision mismatch"), status_code=409)
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.post("/meetings/{meeting_id}/chunks/{source}/{sequence_no}/transcribe", status_code=202)
async def transcribe_silent_chunk(meeting_id: str, source: str, sequence_no: SqliteInt, request: Request) -> Any:
    """has_voice=0 の Chunk を手動で STT（基本設計 §13.2）。"""
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        c = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if m is None or c is None:
            return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
        if m.status not in MERGED_STATUSES:
            # merge の前（録音中・transcribing）は受けない。実行待ちの merge が、この Chunk の STT より先に走りうる
            return JSONResponse(error_body("VALIDATION", "transcript is not ready"), status_code=422)
        if c.stt_status != "skipped":
            # 対象は VAD が無音と判定した Chunk だけ。それ以外は transcribe ジョブが既にあり（一意制約）、
            # ジョブを作れないまま queued にすると、終端にならない Chunk が残って merge が永久に止まる
            return JSONResponse(error_body("VALIDATION", "chunk is not a skipped chunk"), status_code=422)
        job_id = repo.insert_job(conn, meeting_id, "transcribe_chunk", chunk_id=c.id)
        if job_id is None:
            return JSONResponse(error_body("VALIDATION", "chunk already has a transcribe job"), status_code=422)
        repo.update_chunk(conn, c.id, stt_status="queued", has_voice=True)
        # 完了済みの merge ジョブを消す。この Chunk の STT が終わると ensure_merge_job が作り直し、transcript の版が上がる。
        # 要約は自動では作り直さない（会議は transcribed に戻る。利用者が再生成を選ぶ）
        repo.delete_finished_job(conn, meeting_id, "merge_transcript")
        repo.record_metric(conn, "vad_manual_transcribe", 1, meeting_id=meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # コミットの後に、今の全件を流す（rerun と同じ）。作ったジョブだけを流すと、消した merge の行が画面に残る（この STT が失敗すれば作り直されない）
    ctx.events.publish(meeting_id, replaced)
    return {"jobId": job_id}


@router.put("/settings")
async def put_settings(req: SettingsPutRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    values = {k: v for k, v in {"language": req.language, "stt_model": req.sttModel, "llm_model": req.llmModel,
                                "vad_sampling_ratio": req.vadSamplingRatio}.items() if v is not None}
    error = clean_settings(values)      # 検査に通らなければ 1 つも保存しない
    if error is not None:
        return JSONResponse(error_body("VALIDATION", error), status_code=422)
    async with ctx.db.write() as conn:
        for k, v in values.items():
            repo.put_setting(conn, k, v)
    ctx.settings = ctx.settings.with_overrides(values)
    # モデルの指定を変えたら選定をやり直す（やり直さないと再起動するまで前のモデルで走る）
    if "stt_model" in values:
        refresh_stt(ctx)
    if "llm_model" in values:
        await refresh_llm(ctx)
    return {"updated": sorted(values)}
