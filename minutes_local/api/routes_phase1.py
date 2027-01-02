# minutes_local/api/routes_phase1.py
"""Phase 1 §12 の契約。変更禁止（基本設計 §2）。検証規則は Phase 1 の実装 `minutes_local/phase1.py` と同じにする（§21.2）。"""
from __future__ import annotations

import asyncio
import base64
import errno
import json
import math
import re
import shutil
import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Meeting
from ..jobs import pipeline
from ..jobs.context import AppContext
from ..jobs.handlers import _read_off_loop, _write_off_loop
from ..storage import deletion
from ..storage.files import InvalidWavError, chunk_relative_path, parse_wav_header, sha256_hex, sync_directories, write_atomic
from .common import error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# meetingId はファイルパス（recordings/{meetingId}/…）に使うので形式を固定する。".." や区切り文字を通さない
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
SHA256_HEX = re.compile(r"[0-9a-f]{64}\Z")
# finalize 前の状態。これ以外の会議には新しい Chunk を足さず、確定値も書き換えない
OPEN_STATUSES = ("created", "recording", "finalizing")
# PUT と確定が、登録済みの録音を書き込みロックの中で確かめ直す読み取り（_recheck_under_lock）と、ディレクトリの同期（_sync_stored）の、1 回ごとの上限（秒）と枠。
# 上限はジョブの確かめ直し（handlers.VAD_RECHECK_TIMEOUT_S）と同じ。1 つの要求がロックの中で行うのは確かめ直しと同期の 1 回ずつなので、合わせても
# ブラウザの PUT・確定の期限（30 秒）より短い。普段はロックの中なので 1 件ずつ。枠はスレッドが終わるまで返らず、ジョブの枠とは分ける
PUT_RECHECK_TIMEOUT_S = 10.0
_put_recheck_slots = threading.BoundedSemaphore(2)
# 会議の登録の再送が行う同期の枠。ロックの外で重なるので、上の枠とは分け、ブラウザが同時に開く接続の数（6 本）より多くする
_reregister_sync_slots = threading.BoundedSemaphore(8)
_T = TypeVar("_T")


class CreateMeetingRequest(BaseModel):
    meetingId: str
    title: str
    sessionStartEpochMs: int = Field(ge=0)
    nativeSampleRate: int = Field(gt=0)
    consentConfirmedAt: int = Field(ge=0)


class FinalizeRequest(BaseModel):
    expectedChunkCounts: dict[str, int]
    endedAtEpochMs: int = Field(ge=0)
    totalAudioFrames: int = Field(ge=0)
    stopReason: Literal["manual", "mic_ended"] | None = None
    stopDetectedAtEpochMs: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)  # SQLite INTEGER の上限（Phase 1 §12）

    @model_validator(mode="after")
    def validate_stop_observation(self) -> "FinalizeRequest":
        if (self.stopReason is None) != (self.stopDetectedAtEpochMs is None):
            raise ValueError("stopReason and stopDetectedAtEpochMs must be supplied together")
        return self


def _free_disk_bytes(ctx: AppContext) -> int:
    """いまの空き容量。要求のたびに読む（起動時の値のままだと、録音で減っても画面に出ない）。読めなければ hw.detect と同じく 0。"""
    try:
        return shutil.disk_usage(ctx.settings.data_dir).free
    except OSError:
        return 0


def _capabilities(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    hw, m, s = ctx.hardware, ctx.models, ctx.settings
    return {
        "service": "minutes-local", "version": ctx.server_version, "dataDir": str(s.data_dir),
        "freeDiskBytes": _free_disk_bytes(ctx),
        "gpu": {"available": hw.gpu.available, "name": hw.gpu.name, "vramBytes": hw.gpu.vram_bytes},
        "cpuCores": hw.cpu_cores, "totalMemoryBytes": hw.total_memory_bytes,
        "sttModel": m.stt.name if m.stt else None, "llmModel": m.llm, "maxConcurrentStt": m.max_concurrent_stt,
        "tier": m.tier,
        "availableSttModels": [
            {"name": n, "computeType": m.stt.compute_type if m.stt else "int8", "estimatedMemoryBytes": 0, "installed": True}
            for n in sorted(m.installed_stt)
        ],
        "availableLlmModels": [{"name": n, "parameterSizeB": None, "quantization": None, "estimatedMemoryBytes": None}
                               for n in m.available_llm],
        "ollamaReachable": m.ollama_reachable, "allowConcurrentSttAndLlm": m.allow_concurrent_stt_and_llm,
    }


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    body: dict[str, Any] = {"status": "ok", "service": "minutes-local"}
    if getattr(request.state, "authenticated", False):
        body["capabilities"] = _capabilities(request)
    return body


def _meeting_json(m: Meeting) -> bytes:
    """meeting.json（録音メタデータの控え、Phase 1 §13）。作成・再送・確定のどこで書いても同じ形にする。

    作成時の要求（req）から書くと、確定後に控えが失われて再送されたとき確定値のない控えに戻る。DB の会議行を正とする。
    世代（generation）は、DB を古いバックアップに戻した後に、録音が行と同じ世代のものかを確かめるのに使う（storage/deletion.py generation_of）。
    """
    return json.dumps({
        "meetingId": m.id, "generation": m.generation, "title": m.title, "sessionStartEpochMs": m.session_start_epoch_ms,
        "nativeSampleRate": m.native_sample_rate, "consentConfirmedAt": m.consent_confirmed_at,
        "endedAtEpochMs": m.ended_at, "totalAudioFrames": m.total_audio_frames,
        "stopReason": m.stop_reason, "stopDetectedAtEpochMs": m.stop_detected_at,
    }, ensure_ascii=False).encode()


def _shares_recordings(ctx: AppContext, conn: sqlite3.Connection, meeting_id: str) -> bool:
    """新しい会議の録音のディレクトリが、大文字小文字だけが違う ID の会議と同じ実体になるか。書き込みロックの中で呼ぶ。

    ID の比較だけで断ると、区別するファイルシステムで、録音が別々になる会議まで作れない。既にある会議のディレクトリが無ければ
    （控えを書けなかったなど）実体を比べられないので、作ってから比べる（会議の行はあるので、空でも余分なものにはならない）
    """
    for other in repo.list_case_variants(conn, meeting_id):
        directory = ctx.settings.recordings_dir / other.id
        directory.mkdir(parents=True, exist_ok=True)
        if same_directory(ctx.settings.recordings_dir / meeting_id, directory):
            return True
    return False


@router.post("/meetings")
async def create_meeting(req: CreateMeetingRequest, request: Request) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(req.meetingId):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    t = now_ms()
    m = Meeting(id=req.meetingId, title=req.title, status="recording", session_start_epoch_ms=req.sessionStartEpochMs,
                native_sample_rate=req.nativeSampleRate, consent_confirmed_at=req.consentConfirmedAt, created_at=t, updated_at=t)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, m.id) is None and _shares_recordings(ctx, conn, m.id):
            # 大文字小文字を区別しないファイルシステムでは、既にある会議と録音のディレクトリが同じになる（片方の削除がもう片方の録音を消す）
            return JSONResponse(error_body("VALIDATION", "meetingId differs only in case from an existing meeting"), status_code=422)
        created = repo.insert_meeting(conn, m)
        current = repo.get_meeting(conn, req.meetingId)
    assert current is not None
    # 録音メタデータの控え（Phase 1 §13）。作成時に書き、再送時はファイルが失われているときだけ書き直す
    # （finalize 後の再送で、確定値を持つ meeting.json を作成時の内容へ戻さない）
    rel = f"recordings/{current.id}/meeting.json"
    if created or not (ctx.settings.data_dir / rel).is_file():
        failed = await _write_meeting_json(ctx, current)
    else:
        failed = await _sync_stored(ctx, [rel], _reregister_sync_slots)
    if failed is not None:
        return failed
    # status は Phase 1 の契約の値（finalized まで）で返す。確定の応答を受け取れなかったブラウザは、登録からやり直して確定を再送する。処理の状態
    # （transcribing など）をそのまま返すと、壊れた応答として扱われて確定の再送に届かず、「確定待ち」のまま止まる。今の状態は GET /meetings/{id} が返す
    status = current.status if current.status in OPEN_STATUSES else "finalized"
    body = {"meetingId": current.id, "status": status, "dataPath": f"recordings/{current.id}"}
    return JSONResponse(body, status_code=201 if created else 200)


async def _store(write: Callable[[], object]) -> JSONResponse | None:
    """write（write_atomic など）をイベントループの外で行い、終わるまで待つ（_write_off_loop）。書き込みロックの中で呼ぶ。

    戻り値は返すべき失敗の応答（ディスク満杯）。書けたら None
    """
    try:
        await _write_off_loop(write)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _write_meeting_json(ctx: AppContext, meeting: Meeting) -> JSONResponse | None:
    """meeting の控え（meeting.json）を、今の行の内容で書く。会議の行をコミットした後に呼ぶ。戻り値は _store と同じ。

    コミットの後・書く前に、会議が削除・作り直しされうるので、書き込みロックを取り直して世代を確かめる。もう無ければ書かない（書くと、消した録音の
    ディレクトリを作り直すか、作り直した会議の控えを前の会議のものにする）。呼び出し側の操作はコミット済みなので、失敗にはしない。
    別の世代の録音がある場所にも書かない（deletion.may_write_snapshot。DB を古いバックアップに戻した後など）。これも失敗にしない：ブラウザは Chunk を
    送る前に必ず登録するので、登録を失敗にすると、残りの録音を保存できず、壊れた録音も書き戻せない。確定を失敗にすると、何度やり直しても終わらない
    """
    async with ctx.db.write() as conn:
        current = repo.get_meeting(conn, meeting.id)
        if current is None or current.generation != meeting.generation:
            return None
        rel, content = f"recordings/{current.id}/meeting.json", _meeting_json(current)
        directory, generation, registered = (ctx.settings.data_dir / rel).parent, current.generation, deletion.registered_audio(conn, current.id)

        def write() -> None:
            if deletion.may_write_snapshot(directory, generation, registered):
                write_atomic(ctx.settings.data_dir, rel, content)
        return await _store(write)


async def _sync_stored(ctx: AppContext, relative_paths: list[str], slots: threading.BoundedSemaphore | None = None) -> JSONResponse | None:
    """既にあるファイルを書き直さずに成功を返す前に、それらのファイルのディレクトリを data_dir まで同期する。

    前の書き込みが rename の後の同期に失敗していると（write_atomic が例外を上げ、500 を返した）、ファイルは見えていても電源断で失われうる。
    あることだけを見て成功を返すと、ブラウザは保存できたものとして手元の録音を消しうる。内容は rename の前に同期してある。
    戻り値は返すべき失敗の応答（ディスク満杯）。同期できたら None。止まった同期は _recheck_under_lock と同じく打ち切って JobTimeoutError を上げる
    （同期できたか分からないので、成功を返さない）。上限はディレクトリごとではなく全体で 1 回。slots を省略すれば書き込みロックの中の枠を使う
    """
    data_dir = ctx.settings.data_dir
    directories = dict.fromkeys((data_dir / p).parent for p in relative_paths)

    def sync() -> None:
        for directory in directories:
            sync_directories(directory, data_dir)
    try:
        await _read_off_loop(sync, "directory sync", _put_recheck_slots if slots is None else slots, PUT_RECHECK_TIMEOUT_S)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _sync_chunk_directories(ctx: AppContext, chunks: list[AudioChunk]) -> JSONResponse | None:
    """Chunk の録音を載せているディレクトリ（source ごとに 1 つ）をすべて同期する。戻り値と失敗の扱いは _sync_stored と同じ。

    書き戻しの rename の後の同期に失敗した Chunk（PUT は 500）も、ファイルは見えていて、一覧では registered: true になる。ブラウザは
    送り直さずに確定へ進み、確定の成功を見て手元の録音を消しうるので、確定の側でも同期する
    """
    return await _sync_stored(ctx, [c.local_path for c in chunks])


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_meta(header: str, meeting_id: str, source: str, sequence_no: int, sample_count: int, sha: str, size: int) -> dict[str, Any]:
    """X-Chunk-Meta（Base64URL の JSON）を復号し、URL・WAV と食い違えば ValueError（→ 422）。

    メタデータは録音時刻の正なので、既定値で補わない。食い違ったまま登録すると transcript の時刻がずれる。
    """
    try:
        meta = json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))
    except ValueError as e:      # binascii.Error / JSONDecodeError / UnicodeDecodeError はすべて ValueError の派生
        raise ValueError("invalid X-Chunk-Meta") from e
    if not isinstance(meta, dict):
        raise ValueError("metadata must be an object")
    if (meta.get("meetingId") != meeting_id or meta.get("source") != source
            or meta.get("sequenceNo") != sequence_no or meta.get("sampleCount") != sample_count):
        raise ValueError("metadata does not match URL or WAV")
    start, end = meta.get("startOffsetMs"), meta.get("endOffsetMs")
    if not _is_int(start) or not _is_int(end) or start < 0 or end < start:
        raise ValueError("invalid timing")
    # VAD の結果も既定値で補わない。hasVoice を True で補うと無音の Chunk まで文字起こしに回る（欠落は 422）
    score = meta.get("vadScore")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("invalid vadScore")
    if not isinstance(meta.get("hasVoice"), bool):
        raise ValueError("invalid hasVoice")
    if (meta.get("sha256", sha) != sha or meta.get("sizeBytes", size) != size
            or meta.get("sampleRate", 16000) != 16000 or meta.get("channels", 1) != 1):
        raise ValueError("metadata does not match WAV")
    return meta


def _sync_sample(meta: dict[str, Any], duration_ms: int, received_at: int) -> tuple[int, float] | None:
    """同期誤差サンプル（基本設計 §16.3.1）の (記録時刻, ずれ)。記録しないなら None。received_at は受け取った時刻（Chunk の created_at と同じ値）。

    frameClockDriftMs は Phase 1 の ChunkTimingMetadata に後から足した optional フィールドなので、欠落や非数値は 422 にせず無視する
    （Phase 1 クライアントがそのまま Phase 2 サーバーに繋がる、§2 の後方互換）。計測値のために録音の保存を止めないので、
    float・SQLite INTEGER に収まらない値もここで除く（挿入で OverflowError になると、Chunk の登録ごと巻き戻って 500 になる）。
    """
    drift = meta.get("frameClockDriftMs")
    if isinstance(drift, bool) or not isinstance(drift, (int, float)):
        return None
    try:
        drift_ms = float(drift)
    except OverflowError:
        return None
    if not math.isfinite(drift_ms):
        return None
    wall_start = meta.get("wallClockStartEpochMs")
    if not _is_int(wall_start) or not -2**63 <= wall_start + duration_ms <= 2**63 - 1:
        return received_at, drift_ms      # 時刻が無い・使えない。受け取った時刻は録音の終わりより後なので、長さは足さない（足すと未来になる）
    return wall_start + duration_ms, drift_ms


@router.put("/meetings/{meeting_id}/chunks/{source}/{sequence_no}")
async def put_chunk(meeting_id: str, source: str, sequence_no: int, request: Request,
                    x_chunk_sha256: Annotated[str | None, Header()] = None,
                    x_chunk_meta: Annotated[str | None, Header()] = None) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id) or source not in ("mic", "system") or sequence_no < 0:
        return JSONResponse(error_body("VALIDATION", "invalid chunk key"), status_code=422)
    if (request.headers.get("content-type") != "audio/wav" or x_chunk_sha256 is None
            or not SHA256_HEX.fullmatch(x_chunk_sha256) or x_chunk_meta is None):
        return JSONResponse(error_body("VALIDATION", "invalid chunk headers"), status_code=422)
    # この PUT が送られた先の会議。本文を受け取る間に削除され、同じ ID で作り直された会議に登録しないよう、受け取る前に控える
    with ctx.db.read() as conn:
        addressed = repo.get_meeting(conn, meeting_id)
    data = await request.body()
    try:
        header = parse_wav_header(data)
    except InvalidWavError as e:
        return JSONResponse(error_body("VALIDATION", "invalid wav", str(e)), status_code=422)
    sha = sha256_hex(data)
    if x_chunk_sha256 != sha:
        return JSONResponse(error_body("VALIDATION", "sha256 header mismatch"), status_code=422)
    try:
        meta = _validate_meta(x_chunk_meta, meeting_id, source, sequence_no, header.sample_count, sha, len(data))
    except ValueError as e:
        return JSONResponse(error_body("VALIDATION", str(e)), status_code=422)

    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        if meeting is None or addressed is None or meeting.generation != addressed.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        existing = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
    if existing is not None:
        if existing.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        # finalize と同じ照合（読めないファイルも欠損として修復へ進める。例外のまま 500 にしない）。sha256 の計算はスレッドで行う
        intact = await asyncio.to_thread(pipeline.chunk_file_intact, ctx.settings.data_dir, existing)
        # 照合（スレッド）の間に会議・Chunk が削除されていれば、登録済みと返さず、書き戻しもしない。削除は録音も行も書き込みロックの中で
        # 消すので、同じロックの下で確かめ直す（ブラウザは 200 を見て手元の録音を消しうる。消えた録音を作り直しもしない）
        async with ctx.db.write() as conn:
            latest = repo.get_meeting(conn, meeting_id)
            current = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
            if latest is None or latest.generation != meeting.generation or current is None or current.id != existing.id:
                return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
            # 修復：登録済みだがファイルが失われた・壊れた。確定後の会議でも受け付ける（finalize の 409 CONFLICT_CHUNKS_MISSING から
            # ブラウザが再送して回復する経路）。照合の後に録音だけが失われる（手で消した・記憶装置の故障など）こともあるので、有無はロックの中で見直す
            if not intact or await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, [current]), current.id):
                failed = await _restore_chunk_file(ctx, conn, current, data)
                if failed is not None:
                    return failed
            else:
                failed = await _sync_stored(ctx, [current.local_path])
                if failed is not None:
                    return failed
                if current.save_status == "missing":
                    # ファイルは無事（VAD・STT が読めなかったのは一時的だった・手動で戻された）。印だけ直す
                    repo.update_chunk(conn, current.id, save_status="registered")
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, current.id))
        _publish(ctx, restarted)
        return JSONResponse(_chunk_response(current), status_code=200)   # 冪等再送（基本設計 §11）
    if meeting.status not in OPEN_STATUSES:
        # 確定後の会議には新しい Chunk を足さない（登録済み Chunk の再送・修復は上で受け付け済み）
        return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)

    rel = chunk_relative_path(meeting_id, source, sequence_no)
    duration_ms = round(header.sample_count / 16)
    chunk = AudioChunk(
        id=repo.new_id(), meeting_id=meeting_id, source=source, sequence_no=sequence_no,  # type: ignore[arg-type]
        start_offset_ms=meta["startOffsetMs"], end_offset_ms=meta["endOffsetMs"],
        duration_ms=duration_ms, sample_count=header.sample_count, local_path=rel, size_bytes=len(data), sha256=sha,
        vad_score=float(meta["vadScore"]), has_voice=meta["hasVoice"], created_at=now_ms(),
    )
    sample = _sync_sample(meta, duration_ms, chunk.created_at)

    restarted = []
    async with ctx.db.write() as conn:
        # 読み取った後に会議が削除・確定された場合と、同じ番号の PUT が先に登録した場合に備え、書き込みロック下で確かめ直す
        latest = repo.get_meeting(conn, meeting_id)
        if latest is None or latest.generation != meeting.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        registered = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if registered is not None and registered.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        if registered is None:
            if latest.status not in OPEN_STATUSES:
                return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)
            # ファイルも同じロックの中で書く。外で書くと、内容の違う PUT が重なったとき、先に登録した行のファイルを後の PUT が上書きする
            failed = await _store(partial(write_atomic, ctx.settings.data_dir, rel, data))
            if failed is not None:
                return failed
        elif not await _recheck_under_lock(partial(pipeline.chunk_file_intact, ctx.settings.data_dir, registered), registered.id):
            # 待つ間に同じ内容が登録された。200 を返すのは録音があるときだけなので、無い・壊れていれば書き戻す（上の再送と同じ）
            failed = await _restore_chunk_file(ctx, conn, registered, data)
            if failed is not None:
                return failed
        else:
            # 上の再送と同じく、無事なら同期してから、印だけ直す
            failed = await _sync_stored(ctx, [registered.local_path])
            if failed is not None:
                return failed
            if registered.save_status == "missing":
                repo.update_chunk(conn, registered.id, save_status="registered")
        stored = repo.upsert_chunk(conn, chunk)
        if sample is not None:
            # 冪等再送で重複しないよう INSERT OR IGNORE（UNIQUE (meeting_id, source, sequence_no)）
            repo.insert_sync_sample(conn, meeting_id, source, sequence_no, *sample)
        if registered is not None:
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, registered.id))
    _publish(ctx, restarted)
    return JSONResponse(_chunk_response(stored), status_code=201 if stored.id == chunk.id else 200)


def _publish(ctx: AppContext, events: list[tuple[str, dict[str, Any]]]) -> None:
    """トランザクションの中で確定した job イベント（routes_jobs.job_events）を、コミットの後に流す。"""
    for target, event in events:
        ctx.events.publish(target, event)


async def _recheck_under_lock(check: Callable[[], _T], what: str) -> _T:
    """登録済みの録音が無事かを、書き込みロックの中で確かめ直す（check は、全体を読む照合か、ファイルの有無の確かめ）。

    ロックの中で読むのは、確かめてから応答・書き戻しをするまでに、削除や別の修復を割り込ませないため。読み取りが止まる（取り外し中の記憶装置など）と、
    ロックを待つ書き込み（ほかの PUT・ジョブの記録・lease の延長）がすべて止まるので、PUT_RECHECK_TIMEOUT_S で打ち切る。
    打ち切り・枠が無いときは JobTimeoutError のまま上げる：書き込みロックを手放して 500 になり、ブラウザが再送する。無事か分からないので、
    成功も返さず、壊れているとみなして書き戻しもしない（同じ記憶装置への書き込みも止まりうる）。
    打ち切ってもスレッドは止まらず、ロックを手放した後も続く。渡してよいのは読むだけの処理（と _sync_stored の同期）で、書き込み（write_atomic）は
    渡さない：後から rename が起きると、削除された会議の録音を作り直し、後の修復を上書きする（書き込みは、終わるまで待つ _store で行う）
    """
    return await _read_off_loop(check, what, _put_recheck_slots, PUT_RECHECK_TIMEOUT_S)


async def _restore_chunk_file(ctx: AppContext, conn: sqlite3.Connection, chunk: AudioChunk, data: bytes) -> JSONResponse | None:
    """登録済みの Chunk のファイルを、受け取った同じ内容（呼び出し側が sha256 の一致を確かめた）で書き戻す。書き込みロックの中で呼ぶ。

    戻り値は返すべき失敗の応答（ディスク満杯）。書き戻せたら None
    """
    failed = await _store(partial(write_atomic, ctx.settings.data_dir, chunk.local_path, data))
    if failed is None:
        repo.update_chunk(conn, chunk.id, save_status="registered")
    return failed


def _chunk_response(c: AudioChunk) -> dict[str, Any]:
    return {"meetingId": c.meeting_id, "source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256,
            "sizeBytes": c.size_bytes, "path": c.local_path, "registered": True}


@router.get("/meetings/{meeting_id}/chunks")
async def list_chunks(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
    # 録音が無い Chunk（手で消した・記憶装置の故障など。行は残る）と、欠損・破損と記録した Chunk は registered: false で返す。ブラウザの確定処理は
    # この一覧で送り直す Chunk を決める。行があるだけで true にすると、送り直さないまま手元の録音を消し、直せなくなる
    gone = {c.id for c in await asyncio.to_thread(pipeline.missing_chunk_files, ctx.settings.data_dir, chunks)}
    return {"meetingId": meeting_id, "chunks": [
        {"source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256, "sizeBytes": c.size_bytes,
         "registered": c.id not in gone and c.save_status != "missing"}
        for c in chunks]}


@router.post("/meetings/{meeting_id}/finalize")
async def finalize(meeting_id: str, req: FinalizeRequest, request: Request) -> Any:
    """Finalization Barrier のサーバー側：件数一致 + 連番の連続 + ファイル存在 + sha256 照合 → finalized → ジョブ生成。"""
    ctx = get_ctx(request)
    if (not SAFE_ID.fullmatch(meeting_id) or set(req.expectedChunkCounts) != {"mic", "system"}
            or any(v < 0 for v in req.expectedChunkCounts.values())):
        return JSONResponse(error_body("VALIDATION", "invalid finalize request"), status_code=422)
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        chunks = repo.list_chunks(conn, meeting_id)
    if meeting is None:
        return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    counts = {"mic": 0, "system": 0}
    missing: list[str] = []
    for c in chunks:
        # sha256 の計算はファイル全体を読むので、イベントループを塞がないようスレッドで行う（書き込みトランザクションの前）
        if not await asyncio.to_thread(pipeline.chunk_file_intact, ctx.settings.data_dir, c):
            missing.append(f"{c.source}/{c.sequence_no}")
            continue
        counts[c.source] += 1
    for source, expected in req.expectedChunkCounts.items():
        if counts.get(source, 0) != expected:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: have {counts.get(source, 0)}, expected {expected}",
                                           ", ".join(missing) or None), status_code=409)
        # 件数が合っていても連番に穴があれば確定しない（0,1,3 の 3 件を「3 件そろった」と扱わない）
        seqs = sorted(c.sequence_no for c in chunks if c.source == source)
        if seqs != list(range(len(seqs))):
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: sequence gap"), status_code=409)
    # 件数が期待と合っていても、登録済みで欠損・破損した Chunk があれば確定しない（期待より多く登録されていて、余りが壊れた場合）
    if missing:
        return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks", ", ".join(missing)), status_code=409)
    transitioned = False
    async with ctx.db.write() as conn:
        # 先に確定した値を正とする。書き込みロック下で確かめ直し、2 回目以降は更新しない
        current = repo.get_meeting(conn, meeting_id)
        # 照合の間に削除された会議を「確定した」と返さない。同じ ID で作り直された会議（世代が違う）も、照合した会議ではない。
        # Chunk 0 件の会議は下の Chunk の比較では見分けられないので、会議の行でも確かめる
        if current is None or current.generation != meeting.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 確定するのは照合した Chunk の行だけ。件数で比べると、入れ替わった行を照合せずに確定する
        stored = repo.list_chunks(conn, meeting_id)
        if current.status in OPEN_STATUSES and {(c.id, c.sha256) for c in stored} != {(c.id, c.sha256) for c in chunks}:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "chunks changed during finalize"), status_code=409)
        # 照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける。書き戻しは同じロックの中なので、
        # ここではファイルが残っているかだけを見る（内容は照合済み。sha256 はロックの中で計算し直さない）
        gone = await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, stored), meeting_id)
        if gone:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks",
                                           ", ".join(f"{c.source}/{c.sequence_no}" for c in gone)), status_code=409)
        # 見えているだけの録音を確定しない。修復も同じロックの中で書き戻すので、確かめた後に同期されていないファイルは増えない
        failed = await _sync_chunk_directories(ctx, stored)
        if failed is not None:
            return failed
        for c in chunks:
            repo.update_chunk(conn, c.id, save_status="verified")
        if current.status in OPEN_STATUSES:
            repo.update_meeting(conn, meeting_id, status="finalized", ended_at=req.endedAtEpochMs, total_audio_frames=req.totalAudioFrames,
                                stop_reason=req.stopReason, stop_detected_at=req.stopDetectedAtEpochMs)
            pipeline.on_finalized(conn, meeting_id)
            transitioned = True
        snapshot = repo.get_meeting(conn, meeting_id)
    # 状態の遷移はコミット済みなので、控えの書き出しより先に通知する。書き出しが 507 で終わると、
    # 再送は transitioned が False になり、この遷移を通知する機会がなくなる。
    # 再送（確定済み会議への 2 回目以降の POST）では状態を進めていないので通知しない。
    # 毎回 transcribing を流すと、completed の会議の画面が再送のたびに処理中へ戻る
    if transitioned and snapshot is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": snapshot.status})
    # コミット後に確定値から書き、meeting.json が DB より先行しないようにする。再送でも毎回書き直す（Phase 1 §12。別の世代の録音があれば書かない）
    if snapshot is not None:
        failed = await _write_meeting_json(ctx, snapshot)
        if failed is not None:
            return failed
    return {"meetingId": meeting_id, "status": "finalized", "registeredChunkCounts": counts}
