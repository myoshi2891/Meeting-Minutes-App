# minutes_local/api/routes_jobs.py
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..db import repo
from ..jobs import pipeline
from .common import POST_FINALIZE_STATUSES, error_body, get_ctx

router = APIRouter(prefix="/v1")

STATUSES = ("pending", "leased", "processing", "retrying", "completed", "failed", "cancelled")


def job_view(j: Any) -> dict[str, Any]:
    return {"jobId": j.id, "jobType": j.job_type, "status": j.status, "chunkId": j.chunk_id, "attempts": j.attempts,
            "errorClass": j.error_class, "lastError": j.last_error, "modelName": j.model_name,
            "durationMs": j.duration_ms, "updatedAt": j.updated_at}


def job_events(conn: sqlite3.Connection, job_ids: list[str]) -> list[tuple[str, dict[str, Any]]]:
    """流す job イベント（会議 ID, イベント）。書き込みトランザクションの中で読んで確定し、コミットの後に流す（Runner._job_events と同じ）。"""
    jobs = (repo.get_job(conn, job_id) for job_id in job_ids)
    return [(j.meeting_id, {"type": "job", "job": j.model_dump()}) for j in jobs if j is not None]


def jobs_event(conn: sqlite3.Connection, meeting_id: str) -> dict[str, Any]:
    """会議の今のジョブの全件。受け取った画面は、手元のジョブをこの一覧で置き換える（一覧に無い id は消えた）。

    1 つのイベントにまとめる。「消した」と 1 件ずつの job に分けると、長い会議では件数が購読のキューの上限（EventBroker）を超え、
    接続を閉じてつなぎ直すことになる
    """
    return {"type": "jobs", "jobs": [j.model_dump() for j in repo.list_jobs(conn, meeting_id)]}


@router.get("/meetings/{meeting_id}/jobs")
async def list_jobs(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        jobs = repo.list_jobs(conn, meeting_id)
    counts = dict.fromkeys(STATUSES, 0)
    for j in jobs:
        counts[j.status] += 1
    return {"meetingId": meeting_id, "jobs": [job_view(j) for j in jobs], "counts": counts}


@router.post("/jobs/{job_id}/retry")
async def retry(job_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        ok = repo.retry_job(conn, job_id)
        job = repo.get_job(conn, job_id)
        # queued に戻すのは transcribe だけ。vad の再試行で queued にすると、VAD の結果が適用済みの Chunk
        # （completed など）を戻してしまい、transcribe ジョブは既存なので作り直されず止まる（§14）
        # transcribe でも completed の Chunk は戻さない。結果のコミット後に lease 切れで回収されたジョブの再試行で queued にすると、
        # 再試行が失敗したとき on_transcribe_failed が completed を見られず failed（書き込み済みの segments が gap）にする。
        # 再試行が成功すれば on_transcribe_completed が completed を書き直す
        if ok and job is not None and job.chunk_id is not None and job.job_type == "transcribe_chunk":
            chunk = repo.get_chunk(conn, job.chunk_id)
            if chunk is not None and chunk.stt_status != "completed":
                repo.update_chunk(conn, job.chunk_id, stt_status="queued")
        events = job_events(conn, [job_id])
    if not ok:
        return JSONResponse(error_body("VALIDATION", "job is not failed"), status_code=422)
    # ワーカーが拾うまで待たせずに pending を流す（流さないと、ほかのジョブが走っている間、別の画面は failed のまま）
    for meeting_id, event in events:
        ctx.events.publish(meeting_id, event)
    return {"jobId": job_id, "status": "pending"}


@router.post("/meetings/{meeting_id}/jobs/exclude-failed")
async def exclude_failed(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            # 確かめないと、merge ジョブの挿入が外部キー違反になり 500 を返す
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと、Chunk がまだ 1 件も無い会議に merge が作られて transcribed に進み、以後の Chunk の PUT が
            # 「確定済み」の 409 になる。0 件で確定した会議の merge は on_finalized が作る
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        excluded, merge = pipeline.exclude_failed(conn, meeting_id)
        events = job_events(conn, [*excluded, *([merge] if merge is not None else [])])
    for target, event in events:
        ctx.events.publish(target, event)
    return {"meetingId": meeting_id, "excluded": len(excluded)}
