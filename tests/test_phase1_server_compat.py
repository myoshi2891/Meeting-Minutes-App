# tests/test_phase1_server_compat.py
"""Phase 1 の実装（minutes_local/phase1.py）が持つ検証規則を、本実装が引き継いでいることの回帰。

server_tests/test_phase1_api.py（Phase 1 のサーバーテスト）の各項目を、本書のハーネスへ移したもの。
Phase 1 のサーバーを本実装へ置き換えても、ブラウザから見た挙動が緩まないことを保証する（§21.2）。
"""
from __future__ import annotations

import asyncio
import base64
import contextvars
import errno
import json
import logging
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import threading
import types
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fastapi import Request
from starlette.datastructures import URL

from minutes_local.api.app import DEV_ORIGIN, create_app
from minutes_local.bootstrap import (acquire_data_dir_lock, bind_listen_socket, build_context, read_token,
                                     restrict_to_current_user, rotate_token)
from minutes_local.config import Settings
from minutes_local.db import repo
from minutes_local.db.models import AudioChunk
from minutes_local.jobs import handlers, pipeline
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.storage.files import build_wav, sha256_hex, write_atomic
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import BASE, CPU_HW, TOKEN, delete_meeting, finalize, put_chunk, recording_dir, sine_pcm

AUTH = {"Authorization": f"Bearer {TOKEN}"}
MEETING = {"meetingId": "m-1", "title": "定例", "sessionStartEpochMs": 1000, "nativeSampleRate": 48000, "consentConfirmedAt": 900}


def _b64(meta: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(meta).encode()).decode().rstrip("=")


def _meta(seq: int = 0, **overrides: object) -> dict[str, object]:
    return {"meetingId": "m-1", "source": "mic", "sequenceNo": seq, "sampleCount": 16000,
            "startOffsetMs": seq * 30000, "endOffsetMs": seq * 30000 + 1000, "vadScore": 0.5, "hasVoice": True, **overrides}


async def _raw_put(client: httpx.AsyncClient, *, meeting_id: str = "m-1", seq: int = 0, headers: dict[str, str] | None = None,
                   meta: dict[str, object] | None = None, drop: tuple[str, ...] = ()) -> httpx.Response:
    """ヘッダを個別に壊せる PUT。既定は 1 秒の正しい Chunk。"""
    wav = build_wav(sine_pcm(1))
    h = {"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": _b64(meta if meta is not None else _meta(seq))}
    h.update(headers or {})
    for name in drop:
        del h[name]
    return await client.put(f"/v1/meetings/{meeting_id}/chunks/mic/{seq}", content=wav, headers=h)


# ---- CORS とエラー応答の形（Phase 1 §12） ----

@pytest.mark.parametrize("headers", [
    {"Authorization": b"Bearer \xe9"}, {"Cookie": b"minutes_token=\xe9"}, {"Cookie": rb'minutes_token="\303\251"'},
], ids=["bearer", "cookie", "escaped-cookie"])
async def test_non_ascii_credentials_are_rejected_not_an_error(ctx: AppContext, headers: dict[str, bytes]) -> None:
    """ASCII でないトークンも、ただの不一致として 401 にする。hmac.compare_digest は ASCII でない str に TypeError を投げ、認証の前に 500 になる。"""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ctx, TOKEN)), base_url=BASE) as c:
        denied = await c.get("/v1/meetings", headers=headers)
        health = await c.get("/v1/health", headers=headers)
    assert denied.status_code == 401
    assert denied.json()["code"] == "UNAUTHORIZED"
    assert health.status_code == 200
    assert "capabilities" not in health.json()


async def test_preflight_is_answered_without_token_for_dev_origin_only(ctx: AppContext) -> None:
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:   # トークンなし
        preflight = {"Origin": DEV_ORIGIN, "Access-Control-Request-Method": "PUT",
                     "Access-Control-Request-Headers": "authorization,content-type,x-chunk-sha256,x-chunk-meta,if-match"}
        ok = await c.options("/v1/meetings/m-1/chunks/mic/0", headers=preflight)
        other = await c.get("/v1/health", headers={"Origin": "https://example.com"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == DEV_ORIGIN
    assert "access-control-allow-origin" not in other.headers


async def test_error_responses_carry_cors_headers_and_api_error_body(ctx: AppContext) -> None:
    app = create_app(ctx, TOKEN)
    origin = {"Origin": DEV_ORIGIN}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        denied = await c.post("/v1/meetings", json=MEETING, headers=origin)
        invalid = await c.post("/v1/meetings", json={"meetingId": "bad"}, headers={**origin, **AUTH})
    assert denied.status_code == 401 and denied.json()["code"] == "UNAUTHORIZED"
    assert denied.headers["access-control-allow-origin"] == DEV_ORIGIN
    # FastAPI 既定の {"detail": [...]} ではなく ApiErrorBody で返る
    assert invalid.status_code == 422 and invalid.json() == {"error": "invalid request", "code": "VALIDATION"}
    assert invalid.headers["access-control-allow-origin"] == DEV_ORIGIN


async def test_auth_decision_uses_routed_path_not_request_url(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """認証が要るかは、ルータと同じ scope["path"] で決める。request.url は Host ヘッダから組み立てるので、Host を検証しない版の Starlette
    （0.38.6 で確認）では、Host に「/x?」を混ぜると /v1/ の外のパスに見え、トークンなしで通る。"""
    # Arrange: Host を検証する版（1.7.0 で確認）でも同じ状況になるよう、細工した Host で組み立てた request.url を再現する
    monkeypatch.setattr(Request, "url", property(lambda _self: URL("http://127.0.0.1:43117/x?/v1/meetings")))
    app = create_app(ctx, TOKEN)
    # Act: トークンなし
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        r = await c.get("/v1/meetings", headers={"Host": "127.0.0.1:43117/x?"})
    # Assert
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"


async def test_api_schema_and_docs_are_not_served(ctx: AppContext) -> None:
    """API の仕様書（/openapi.json・/docs・/redoc）を配らない（Phase 1 の実装と同じ。確認項目書 LG-09）。認証は /v1/ だけに掛かるので、配ると未認証で読める。"""
    # Arrange
    app = create_app(ctx, TOKEN)
    # Act: トークンなし
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        codes = {path: (await c.get(path)).status_code for path in ("/openapi.json", "/docs", "/redoc")}
    # Assert
    assert codes == {"/openapi.json": 404, "/docs": 404, "/redoc": 404}


async def test_health_reports_the_current_free_disk_space(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """空き容量は要求のたびに読む（Phase 1 の実装と同じ）。起動時の値のままだと、長い録音の間に減っても画面に出ない。"""
    # Arrange
    usage, asked = shutil.disk_usage(ctx.settings.data_dir), []

    def current(path: object) -> object:
        asked.append(path)
        return usage._replace(free=123)

    def unreadable(_path: object) -> object:
        raise FileNotFoundError("unmounted")
    # Act
    monkeypatch.setattr(shutil, "disk_usage", current)
    now = await client.get("/v1/health")
    monkeypatch.setattr(shutil, "disk_usage", unreadable)
    failed = await client.get("/v1/health")
    # Assert: 読めなければ、起動時の検出と同じ 0 にする（ヘルスを 500 にしない）
    assert now.json()["capabilities"]["freeDiskBytes"] == 123 and asked == [ctx.settings.data_dir]
    assert failed.status_code == 200 and failed.json()["capabilities"]["freeDiskBytes"] == 0


async def test_unhandled_exception_becomes_internal_error_body(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("secret detail")
    await client.post("/v1/meetings", json=MEETING)
    monkeypatch.setattr(repo, "list_chunks", boom)
    r = await client.get("/v1/meetings/m-1/chunks")
    assert r.status_code == 500 and r.json() == {"error": "internal server error", "code": "INTERNAL"}


async def test_unhandled_exception_is_logged_with_its_traceback(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch,
                                                                caplog: pytest.LogCaptureFixture) -> None:
    """500 の本文に出さない原因はサーバーのログに残す（どこにも無いと調べられない）。トークン・クエリは書かない（確認項目書 LG-04）。"""
    # Arrange
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("secret detail")
    await client.post("/v1/meetings", json=MEETING)
    monkeypatch.setattr(repo, "list_chunks", boom)
    # Act
    with caplog.at_level(logging.ERROR, logger="minutes_local.api.app"):
        r = await client.get("/v1/meetings/m-1/chunks?q=query-value")
    # Assert
    assert r.status_code == 500
    [record] = [x for x in caplog.records if x.name == "minutes_local.api.app"]
    assert record.exc_info is not None and "secret detail" in str(record.exc_info[1])
    assert "GET" in record.getMessage() and "/v1/meetings/m-1/chunks" in record.getMessage()
    assert TOKEN not in caplog.text and "query-value" not in caplog.text


# ---- 会議 ID と Chunk ヘッダの検証 ----

@pytest.mark.parametrize("bad_id", ["..", ".hidden", "a/b", "a b", "", "x" * 129, "日本語"])
async def test_create_meeting_rejects_unsafe_id(client: httpx.AsyncClient, ctx: AppContext, bad_id: str) -> None:
    r = await client.post("/v1/meetings", json={**MEETING, "meetingId": bad_id})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    with ctx.db.read() as conn:
        assert repo.list_meetings(conn) == []


async def test_create_meeting_rejects_negative_or_zero_numbers(client: httpx.AsyncClient) -> None:
    for bad in ({"sessionStartEpochMs": -1}, {"nativeSampleRate": 0}, {"consentConfirmedAt": -1}):
        assert (await client.post("/v1/meetings", json={**MEETING, **bad})).status_code == 422


async def test_create_meeting_writes_meeting_json_and_resend_does_not_overwrite_finalized_snapshot(client: httpx.AsyncClient, ctx: AppContext) -> None:
    path = recording_dir(ctx, "m-1") / "meeting.json"
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
    created = json.loads(path.read_text(encoding="utf-8"))
    assert {k: created[k] for k in MEETING} == MEETING
    assert created["endedAtEpochMs"] is None and created["stopReason"] is None      # 確定時と同じ形（確定値は null）
    await finalize(client, "m-1", mic=0)
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 200     # 確定後の再送
    finalized = json.loads(path.read_text(encoding="utf-8"))
    assert finalized["endedAtEpochMs"] == 1                                          # 確定値を持つ控えのまま
    path.unlink()
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 200     # 失われていれば書き直す
    assert json.loads(path.read_text(encoding="utf-8")) == finalized                                 # 作成時の内容ではなく、DB の確定値から書く


async def test_put_chunk_rejects_bad_key_and_headers(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    cases = [
        await _raw_put(client, meeting_id=".hidden"),                                # 形式外の会議 ID（"/.." は HTTP クライアントが正規化するので別途 POST で検査）
        await client.put("/v1/meetings/m-1/chunks/mic/-1", content=b"x", headers={"Content-Type": "audio/wav"}),
        await _raw_put(client, headers={"Content-Type": "application/octet-stream"}),
        await _raw_put(client, drop=("X-Chunk-SHA256",)),
        await _raw_put(client, headers={"X-Chunk-SHA256": "0" * 64}),                # 形式は正しいが本文と不一致
        await _raw_put(client, headers={"X-Chunk-SHA256": "ABC"}),
        await _raw_put(client, drop=("X-Chunk-Meta",)),
        await _raw_put(client, headers={"X-Chunk-Meta": "%%%"}),
    ]
    assert [r.status_code for r in cases] == [422] * len(cases)
    assert all(r.json()["code"] == "VALIDATION" for r in cases)
    assert (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"] == []


@pytest.mark.parametrize("meta", [
    _meta(meetingId="m-other"), _meta(source="system"), _meta(sequenceNo=1), _meta(sampleCount=15999),
    {k: v for k, v in _meta().items() if k != "startOffsetMs"}, _meta(startOffsetMs=-1), _meta(endOffsetMs=-1),
    _meta(startOffsetMs=1.5), _meta(vadScore="high"), _meta(hasVoice="yes"), _meta(sampleRate=48000), _meta(channels=2),
    {k: v for k, v in _meta().items() if k != "vadScore"}, {k: v for k, v in _meta().items() if k != "hasVoice"},
    _meta(sizeBytes=1), _meta(sha256="0" * 64),
])
async def test_put_chunk_rejects_meta_that_disagrees_with_url_or_wav(client: httpx.AsyncClient, meta: dict[str, object]) -> None:
    await client.post("/v1/meetings", json=MEETING)
    r = await _raw_put(client, meta=meta)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"


async def test_put_chunk_rejects_empty_wav(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(b"")
    r = await client.put("/v1/meetings/m-1/chunks/mic/0", content=wav, headers={
        "Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": _b64(_meta(sampleCount=0))})
    assert r.status_code == 422


async def test_put_to_unknown_meeting_is_404(client: httpx.AsyncClient) -> None:
    r = await _raw_put(client, meeting_id="m-missing", meta=_meta(meetingId="m-missing"))
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


# ---- 保存の失敗と修復 ----

async def test_disk_full_returns_507_and_leaves_no_row(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)

    def full(*_args: object) -> Path:
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(routes_phase1, "write_atomic", full)
    r = await _raw_put(client)
    assert r.status_code == 507 and r.json()["code"] == "INSUFFICIENT_STORAGE"
    monkeypatch.undo()
    assert (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"] == []
    assert (await _raw_put(client)).status_code == 201


async def test_full_database_returns_507_and_recovers(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """DB の書き込みがディスク満杯で失敗したときも、Phase 1 と同じ 507 で返す。500 にすると、ブラウザは満杯と分からずに再送を続ける。"""
    # Arrange: いまの大きさから増やせない DB（本物の SQLITE_FULL を起こす）
    await client.post("/v1/meetings", json=MEETING)
    pages = ctx.db._write_conn.execute("PRAGMA max_page_count").fetchone()[0]
    ctx.db._write_conn.execute("PRAGMA max_page_count = 1")

    async def save(text: str) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [text]}, headers={"If-Match": "0"})
    # Act
    full = await save("x" * 1_000_000)
    ctx.db._write_conn.execute(f"PRAGMA max_page_count = {pages}")
    # Assert: 空きができれば、同じ保存が通る
    assert full.status_code == 507 and full.json()["code"] == "INSUFFICIENT_STORAGE"
    assert (await save("x" * 1_000_000)).status_code == 200


async def test_other_database_errors_stay_500(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """507 にするのはディスク満杯だけ。ほかの DB のエラーは従来どおり 500。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)

    def broken(*_args: object) -> None:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "put_notes", broken)
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": []}, headers={"If-Match": "0"})
    # Assert
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"


async def test_finalize_publishes_status_even_when_snapshot_write_fails(client: httpx.AsyncClient, ctx: AppContext,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """状態の遷移はコミット済み。控えの書き出しが 507 でも通知し、再送（transitioned=False）で 2 度目は流さない。"""
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    published: list[dict[str, object]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _m, ev: published.append(ev))

    def full(*_args: object) -> Path:
        raise OSError(errno.ENOSPC, "disk full")
    body = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0}
    with monkeypatch.context() as m:
        m.setattr(routes_phase1, "write_atomic", full)
        if hasattr(routes_phase1, "write_meeting_json"):      # Phase 3 は控えを write_meeting_json で書く（Phase 3 §20.2）
            m.setattr(routes_phase1, "write_meeting_json", full)
        r = await client.post("/v1/meetings/m-1/finalize", json=body)
    assert r.status_code == 507 and r.json()["code"] == "INSUFFICIENT_STORAGE"
    assert [e["type"] for e in published] == ["meeting_status"]

    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200   # 再送で控えを書き直す
    assert [e["type"] for e in published] == ["meeting_status"]                              # 同じ遷移を 2 度流さない
    assert json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))["endedAtEpochMs"] == 2000


async def test_corrupt_file_blocks_finalize_until_resend_repairs_it(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.write_bytes(b"corrupt")
    assert (await finalize(client, "m-1", mic=1)).status_code == 409
    assert (await _raw_put(client)).status_code == 200                               # 同じ内容の再送で書き戻す
    assert sha256_hex(path.read_bytes()) == sha256_hex(build_wav(sine_pcm(1)))
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


async def test_after_finalize_new_chunk_is_rejected_but_resend_and_repair_pass(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    assert (await finalize(client, "m-1", mic=1)).status_code == 200

    late = await _raw_put(client, seq=1)

    assert late.status_code == 409 and late.json()["code"] == "CONFLICT_MEETING_FINALIZED"
    assert not (recording_dir(ctx, "m-1") / "mic/000001.wav").exists()
    assert [c["sequenceNo"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [0]
    assert (await _raw_put(client)).status_code == 200
    (recording_dir(ctx, "m-1") / "mic/000000.wav").write_bytes(b"corrupt")
    assert (await _raw_put(client)).status_code == 200
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status == "registered"


# Windows は os.geteuid が無く、chmod(0) でも読み取りを禁止できない（読み取り専用になるだけ）
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="chmod で読めなくできない環境（Windows）か、権限に関係なく読める root")
async def test_resend_repairs_unreadable_chunk_file_instead_of_500(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: 登録済み Chunk のファイルが読めない（権限）
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.chmod(0)
    try:
        # Act: 同じ内容の再送
        r = await _raw_put(client)
    finally:
        if path.exists():
            path.chmod(0o600)
    # Assert: 500 にせず、欠損として書き戻す
    assert r.status_code == 200
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


async def test_resend_does_not_recreate_files_of_meeting_deleted_during_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 再送の照合（書き込みロックの外）の間に会議が削除され、ファイルも消える
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    rec = recording_dir(ctx, "m-1")

    def broken_then_deleted(*_args: object) -> bool:
        conn = sqlite3.connect(ctx.db.path)
        try:
            with conn:
                conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        finally:
            conn.close()
        shutil.rmtree(rec)
        return False
    if hasattr(routes_phase1, "_stored_chunk_intact"):   # Phase 3 は read_pcm で照合する（Phase 3 §20.2）
        monkeypatch.setattr(routes_phase1, "_stored_chunk_intact", broken_then_deleted)
    else:
        monkeypatch.setattr("minutes_local.jobs.pipeline.chunk_file_intact", broken_then_deleted)
    # Act
    r = await _raw_put(client)
    # Assert: 削除された録音を書き戻して作り直さない
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    assert not rec.exists()


async def test_resend_clears_a_missing_mark_when_the_file_is_intact(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音が一時的に読めず missing と記録された Chunk は、ファイルが無事なら、再送で registered に戻る（書き戻さない）。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    written_at = path.stat().st_mtime_ns
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.get_chunk_by_key(conn, "m-1", "mic", 0).id, save_status="missing")
    # Act
    r = await _raw_put(client)
    # Assert
    assert r.status_code == 200 and r.json()["registered"] is True
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status == "registered"
    assert path.stat().st_mtime_ns == written_at


@pytest.mark.parametrize("outcome", ["deleted", "recreated", "file-lost"])
async def test_resend_is_not_acknowledged_when_the_copy_is_removed_during_the_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    """再送の照合が「無事」と分かった後・応答の前に会議が削除されたら、登録済みと返さない。ブラウザは 200 を見て手元の録音を消しうる。"""
    # Arrange: 照合を終えたところで止める
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    owner, name = (routes_phase1, "_stored_chunk_intact") if hasattr(routes_phase1, "_stored_chunk_intact") else (pipeline, "chunk_file_intact")
    real_check = getattr(owner, name)

    def paused_check(*args: object) -> bool:
        intact = real_check(*args)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact

    with monkeypatch.context() as m:
        m.setattr(owner, name, paused_check)
        resending = asyncio.create_task(_raw_put(client))
        await asyncio.wait_for(checked.wait(), timeout=5)
        m.setattr(owner, name, real_check)
        # Act: 照合の後・応答の前に、会議を削除する（完了・作り直し）か、録音だけが失われる（手で消した・記憶装置の故障など）
        if outcome == "file-lost":
            (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
        else:
            assert (await delete_meeting(client, "m-1")).status_code == 204
        if outcome == "recreated":
            assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
            assert (await _raw_put(client)).status_code == 201
        resume.set()
        r = await resending
    # Assert: 会議が残っていれば書き戻してから 200。消えていれば（作り直した会議も別の会議）404
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    if outcome == "file-lost":
        assert r.status_code == 200 and sha256_hex(path.read_bytes()) == r.json()["sha256"]
    else:
        assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
        assert path.exists() is (outcome == "recreated")


async def test_put_does_not_store_audio_in_a_meeting_recreated_while_the_body_arrives(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """本文を受け取る間に削除・作り直された会議に、前の録音を登録しない。登録すると、作り直した会議の本来の音声が 409 で断られる。"""
    # Arrange: 作成時刻では見分けられない形にする（同じミリ秒の作り直し・時計の巻き戻し）
    from minutes_local.api import routes_phase1
    monkeypatch.setattr(routes_phase1, "now_ms", lambda: 1_000)
    await client.post("/v1/meetings", json=MEETING)
    old = build_wav(sine_pcm(1, freq=880.0))

    async def body() -> AsyncIterator[bytes]:
        yield old[:100]
        assert (await delete_meeting(client, "m-1")).status_code == 204
        assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
        yield old[100:]
    # Act
    r = await client.put("/v1/meetings/m-1/chunks/mic/0", content=body(),
                         headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(old), "X-Chunk-Meta": _b64(_meta())})
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    with ctx.db.read() as conn:
        assert repo.list_chunks(conn, "m-1") == []
    assert (await _raw_put(client)).status_code == 201


# ---- finalize ----

async def test_finalize_returns_404_when_meeting_is_deleted_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: ファイルの照合（書き込みトランザクションの前）の間に会議が削除される
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201

    def intact_then_deleted(_data_dir: object, _chunk: object) -> bool:
        conn = sqlite3.connect(ctx.db.path)
        try:
            with conn:
                conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        finally:
            conn.close()
        return True
    monkeypatch.setattr("minutes_local.jobs.pipeline.chunk_file_intact", intact_then_deleted)
    # Act
    r = await finalize(client, "m-1", mic=1)
    # Assert: 削除された会議を「確定した」と返さない
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


async def test_finalize_does_not_confirm_a_meeting_recreated_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の間に削除され、同じ ID・同じ件数で作り直された会議は、照合した会議ではない。確定せず、作り直した会議は録音を続けられる。"""
    # Arrange: 照合を終えたところで止める。作成時刻では見分けられない形にする（同じミリ秒の作り直し・時計の巻き戻し）
    from minutes_local.api import routes_phase1
    monkeypatch.setattr(routes_phase1, "now_ms", lambda: 1_000)
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    real_check = pipeline.chunk_file_intact

    def paused_check(data_dir: Path, chunk: AudioChunk) -> bool:
        intact = real_check(data_dir, chunk)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact
    monkeypatch.setattr(pipeline, "chunk_file_intact", paused_check)
    finalizing = asyncio.create_task(finalize(client, "m-1", mic=1))
    await asyncio.wait_for(checked.wait(), timeout=5)
    # Act: 照合の後・確定の前に、削除して同じ ID で録音をやり直す
    assert (await delete_meeting(client, "m-1")).status_code == 204
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
    assert (await _raw_put(client)).status_code == 201
    resume.set()
    r = await finalizing
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    with ctx.db.read() as conn:
        recreated = repo.get_meeting(conn, "m-1")
        assert recreated.status == "recording" and recreated.ended_at is None and repo.list_jobs(conn, "m-1") == []
    assert (await _raw_put(client, seq=1)).status_code == 201


async def test_finalize_rejects_audio_lost_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける。行の比較だけでは、欠けた録音を確定する。"""
    # Arrange: 照合を終えたところで止める
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    real_check = pipeline.chunk_file_intact

    def paused_check(data_dir: Path, chunk: AudioChunk) -> bool:
        intact = real_check(data_dir, chunk)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact

    with monkeypatch.context() as m:
        m.setattr(pipeline, "chunk_file_intact", paused_check)
        finalizing = asyncio.create_task(finalize(client, "m-1", mic=1))
        await asyncio.wait_for(checked.wait(), timeout=5)
        # Act: 照合の後・確定の前に、録音が 1 つ失われる
        (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
        resume.set()
        r = await finalizing
    # Assert: 確定しない。ブラウザの再送で直り、確定できる
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "recording" and repo.list_jobs(conn, "m-1") == []
    assert (await _raw_put(client)).status_code == 200
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


@pytest.mark.parametrize(("replaced", "status", "code"), [
    ("meeting", 404, "NOT_FOUND"),                       # Chunk 0 件どうしは件数でも Chunk の集合でも見分けられない
    ("chunk", 409, "CONFLICT_CHUNKS_MISSING"),           # 件数は同じで、照合した行と違う
])
async def test_finalize_binds_to_the_verified_rows(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                   replaced: str, status: int, code: str) -> None:
    """確定するのは、照合した会議の行と Chunk の行だけ。ID・状態・件数が同じでも、行が入れ替わっていれば確定しない。"""
    # Arrange: 確定の要求が会議と Chunk を読んだ後、書き込みロックを待つ間に行が入れ替わる
    await client.post("/v1/meetings", json=MEETING)
    count = 1 if replaced == "chunk" else 0
    if count:
        assert (await _raw_put(client)).status_code == 201
    reads = _count_calls(monkeypatch, repo, "list_chunks")
    async with ctx.db.write() as conn:
        finalizing = asyncio.create_task(finalize(client, "m-1", mic=count))
        await _wait_until(lambda: reads[0] >= 1)
        meeting = repo.get_meeting(conn, "m-1")
        if replaced == "meeting":
            repo.delete_meeting(conn, "m-1")
            assert repo.insert_meeting(conn, meeting)               # 控えた行をそのまま入れ直しても、別の会議として扱う
        else:
            chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
            conn.execute("DELETE FROM audio_chunks WHERE id = ?", (chunk.id,))
            repo.upsert_chunk(conn, chunk.model_copy(update={"id": repo.new_id()}))
    # Act
    r = await finalizing
    # Assert
    assert r.status_code == status and r.json()["code"] == code
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "recording" and repo.list_jobs(conn, "m-1") == []


async def test_finalize_requires_both_sources_and_non_negative_counts(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    base = {"endedAtEpochMs": 2000, "totalAudioFrames": 0}
    for counts in ({"mic": 0}, {"mic": 0, "system": 0, "other": 0}, {"mic": -1, "system": 0}):
        r = await client.post("/v1/meetings/m-1/finalize", json={**base, "expectedChunkCounts": counts})
        assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    bad_id = await client.post("/v1/meetings/.hidden/finalize", json={**base, "expectedChunkCounts": {"mic": 0, "system": 0}})
    assert bad_id.status_code == 422
    assert (await client.get("/v1/meetings/.hidden/chunks")).status_code == 422


async def test_finalize_rejects_sequence_gap_even_when_count_matches(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    for seq in (0, 2):                                                               # 1 が欠けている
        assert (await _raw_put(client, seq=seq)).status_code == 201
    r = await finalize(client, "m-1", mic=2)
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"


async def test_finalize_rejects_missing_chunk_even_when_remaining_count_matches(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: 3 件登録した後、末尾の 1 件のファイルが壊れる。ブラウザの期待件数は残りの 2 件と一致する
    await client.post("/v1/meetings", json=MEETING)
    for seq in range(3):
        assert (await _raw_put(client, seq=seq)).status_code == 201
    with ctx.db.read() as conn:
        broken = repo.get_chunk_by_key(conn, "m-1", "mic", 2)
    (ctx.settings.data_dir / broken.local_path).write_bytes(b"corrupted")
    # Act
    r = await finalize(client, "m-1", mic=2)
    # Assert: 壊れた Chunk を抱えたまま確定しない
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status not in ("finalized", "transcribing")


async def test_first_finalize_wins_and_resend_does_not_republish_status(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)
    published: list[dict[str, object]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    body = {"expectedChunkCounts": {"mic": 1, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 16000}
    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200
    assert (await client.post("/v1/meetings/m-1/finalize", json={**body, "endedAtEpochMs": 3000})).status_code == 200
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").ended_at == 2000
    statuses = [ev["status"] for ev in published if ev.get("type") == "meeting_status"]
    assert statuses == ["transcribing"]                                              # 再送では流さない


@pytest.mark.parametrize("status", ["transcribing", "transcribed", "summarizing", "completed", "failed"])
async def test_reregistering_a_finalized_meeting_answers_finalized(client: httpx.AsyncClient, ctx: AppContext, status: str) -> None:
    """確定の応答が失われると、ブラウザは会議の登録からやり直す（Finalizer → MeetingRegistrar）。登録の応答は Phase 1 の契約の値だけで返す。
    処理の状態をそのまま返すと、ブラウザは壊れた応答として扱い、確定の再送まで進めずに「確定待ち」のまま止まる。"""
    # Arrange: サーバーは確定済みで、処理が status まで進んでいる
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)
    assert (await finalize(client, "m-1", mic=1)).status_code == 200
    async with ctx.db.write() as conn:
        repo.set_meeting_status(conn, "m-1", status)  # type: ignore[arg-type]
    with ctx.db.read() as conn:
        jobs = repo.list_jobs(conn, "m-1")
    # Act
    registered = await client.post("/v1/meetings", json=MEETING)
    finalized = await finalize(client, "m-1", mic=1)
    # Assert: 確定済みとして受け取れ、処理は巻き戻らない
    assert (registered.status_code, registered.json()["status"]) == (200, "finalized")
    assert (finalized.status_code, finalized.json()["status"]) == (200, "finalized")
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == status and repo.list_jobs(conn, "m-1") == jobs


async def test_reregistering_an_open_meeting_keeps_its_status(client: httpx.AsyncClient) -> None:
    """確定前の会議を「確定済み」と返さない。"""
    await client.post("/v1/meetings", json=MEETING)
    assert (await client.post("/v1/meetings", json=MEETING)).json()["status"] == "recording"


async def test_meeting_without_chunks_completes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """開始直後に停止した会議（Chunk 0 件）。Phase 1 のクライアントはこれも確定する。"""
    await client.post("/v1/meetings", json=MEETING)
    assert (await finalize(client, "m-1", mic=0)).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


# ---- 並行実行（Phase 1 §12.1） ----

async def test_parallel_put_of_same_key_registers_once(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    results = await asyncio.gather(_raw_put(client), _raw_put(client))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert not list(recording_dir(ctx, "m-1").rglob("*.part"))
    with ctx.db.read() as conn:
        assert len(repo.list_chunks(conn, "m-1")) == 1


def _count_calls(monkeypatch: pytest.MonkeyPatch, owner: object, name: str) -> list[int]:
    """owner.name の呼び出しを数える（戻り値の [0]）。並行する要求が、書き込みロックの手前まで来たことを確かめるのに使う。"""
    calls, real = [0], getattr(owner, name)

    def counted(*args: object, **kwargs: object) -> object:
        calls[0] += 1
        return real(*args, **kwargs)
    monkeypatch.setattr(owner, name, counted)
    return calls


async def _wait_until(ready: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not ready():
            await asyncio.sleep(0)


@pytest.mark.parametrize(("second_freq", "statuses"), [(440.0, [200, 201]), (880.0, [201, 409])])
async def test_competing_puts_of_same_key_keep_file_and_row_consistent(client: httpx.AsyncClient, ctx: AppContext,
                                                                       monkeypatch: pytest.MonkeyPatch,
                                                                       second_freq: float, statuses: list[int]) -> None:
    """同じ番号の PUT が重なっても、登録された行とファイルは同じ内容になる。内容が同じなら冪等、違えば後の方が 409。

    書き込みロックの外でファイルを書くと、先に登録した行のファイルを後の PUT が上書きし、確定のときに破損とみなされる。
    """
    # Arrange: 他のジョブが書き込みロックを持つ間に 2 つの PUT が来る（空いていれば 1 つずつ最後まで進み、重ならない）
    await client.post("/v1/meetings", json=MEETING)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write():
        puts = [asyncio.create_task(put_chunk(client, "m-1", 0, sine_pcm(1, freq=f))) for f in (440.0, second_freq)]
        await _wait_until(lambda: reads[0] >= 2)
    # Act
    results = await asyncio.gather(*puts)
    # Assert
    assert sorted(r.status_code for r in results) == statuses
    assert [r.json()["code"] for r in results if r.status_code == 409] == ["CONFLICT_HASH_MISMATCH"] * statuses.count(409)
    with ctx.db.read() as conn:
        [row] = repo.list_chunks(conn, "m-1")
    assert sha256_hex((ctx.settings.data_dir / row.local_path).read_bytes()) == row.sha256
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


@pytest.mark.parametrize("stored", [True, False], ids=["file-present", "file-missing"])
async def test_put_of_a_chunk_registered_and_finalized_while_waiting_is_idempotent(client: httpx.AsyncClient, ctx: AppContext,
                                                                                   monkeypatch: pytest.MonkeyPatch, stored: bool) -> None:
    """書き込みロックを待つ間に、同じ内容が登録されて会議が確定しても、冪等な再送として 200 を返す（登録済みの録音を「確定済み」の失敗にしない）。
    200 を返すのは録音がディスクにあるときだけ。登録された行のファイルが無ければ、受け取った本文で書き戻す（ブラウザは 200 を見て手元の録音を消しうる）。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=(recording_dir(ctx, "m-1") / "mic/000000.wav").relative_to(ctx.settings.data_dir).as_posix(),
                            sha256=sha256_hex(wav), created_at=0)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        repo.upsert_chunk(conn, registered)
        repo.set_meeting_status(conn, "m-1", "transcribing")
        if stored:
            write_atomic(ctx.settings.data_dir, registered.local_path, wav)
    # Act
    r = await putting
    # Assert: 応答のパスに、送った内容の録音がある
    assert r.status_code == 200 and r.json()["sha256"] == registered.sha256
    assert r.json()["path"] == registered.local_path
    assert sha256_hex((ctx.settings.data_dir / r.json()["path"]).read_bytes()) == sha256_hex(wav)


async def test_stalled_recheck_of_a_chunk_registered_while_waiting_releases_the_write_lock(client: httpx.AsyncClient, ctx: AppContext,
                                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """待つ間に登録された録音を確かめ直す読み取り（書き込みロックの中）が止まったら、上限で打ち切ってロックを手放す。止まったままだと、ほかの PUT も
    ジョブの記録も lease の延長もすべて待つ。無事か分からないので、成功も返さず、壊れているとみなして書き戻しもしない。"""
    # Arrange: 登録された録音の読み取りが止まる（取り外し中の記憶装置など）
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=path.relative_to(ctx.settings.data_dir).as_posix(), sha256=sha256_hex(wav), created_at=0)
    owner, name = (routes_phase1, "_stored_chunk_intact") if hasattr(routes_phase1, "_stored_chunk_intact") else (pipeline, "chunk_file_intact")
    resume = threading.Event()

    def stalled(*_args: object) -> bool:
        resume.wait(timeout=10)
        return False
    monkeypatch.setattr(routes_phase1, "PUT_RECHECK_TIMEOUT_S", 0.05, raising=False)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    with monkeypatch.context() as m:
        m.setattr(owner, name, stalled)
        async with ctx.db.write() as conn:
            putting = asyncio.create_task(_raw_put(client))
            await _wait_until(lambda: reads[0] >= 1)
            repo.upsert_chunk(conn, registered)
            write_atomic(ctx.settings.data_dir, registered.local_path, wav)
        written_at = path.stat().st_mtime_ns
        try:
            # Act
            r = await asyncio.wait_for(putting, timeout=5)
            async with ctx.db.write() as conn:      # 読み取りは止まったまま。ロックは空いている
                repo.set_meeting_status(conn, "m-1", "recording")
        finally:
            resume.set()
    # Assert: 再試行できる失敗。録音には触れない。読めるようになれば、再送は成功する
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"
    assert path.stat().st_mtime_ns == written_at
    assert (await _raw_put(client)).status_code == 200


@pytest.mark.parametrize(("operation", "stalled"), [
    ("resend", "presence-check"), ("resend", "directory-sync"), ("registered-while-waiting", "directory-sync"),
    ("finalize", "presence-check"), ("finalize", "directory-sync"), ("reregister", "directory-sync"),
])
async def test_stalled_storage_does_not_hold_the_write_lock_or_acknowledge(client: httpx.AsyncClient, ctx: AppContext,
                                                                           monkeypatch: pytest.MonkeyPatch, operation: str, stalled: str) -> None:
    """登録済みの録音の有無の確かめ直しとディレクトリの同期も、止まったら上限で打ち切ってロックを手放す。同期できたか分からないので、
    成功を返さず、行も会議も変えず、ジョブも作らない。動くようになれば、再送は成功する。"""
    # Arrange: 登録済みの録音（ファイルは無事だが、欠損の印が付いている）。確かめ直しか同期が止まる（取り外し中の記憶装置など）
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    async with ctx.db.write() as conn:
        [row] = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, row.id, save_status="missing")
        row = repo.get_chunk(conn, row.id)
        if operation == "registered-while-waiting":
            conn.execute("DELETE FROM audio_chunks WHERE id = ?", (row.id,))

    async def send() -> httpx.Response:
        if operation == "finalize":
            return await finalize(client, "m-1", mic=1)
        if operation == "reregister":
            return await client.post("/v1/meetings", json=MEETING)
        if operation == "resend":
            return await _raw_put(client)
        with monkeypatch.context() as counting:
            reads = _count_calls(counting, repo, "get_chunk_by_key")
            async with ctx.db.write() as conn:
                putting = asyncio.create_task(_raw_put(client))
                await _wait_until(lambda: reads[0] >= 1)
                repo.upsert_chunk(conn, row)
            return await putting

    def state() -> tuple[str, str, int]:
        with ctx.db.read() as conn:
            return (repo.get_meeting(conn, "m-1").status, repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status,
                    len(repo.list_jobs(conn, "m-1")))
    resume = threading.Event()

    def stall(*_args: object) -> list[AudioChunk]:
        resume.wait(timeout=10)
        return []
    owner, name = (pipeline, "missing_chunk_files") if stalled == "presence-check" else (routes_phase1, "sync_directories")
    with monkeypatch.context() as m:
        m.setattr(routes_phase1, "PUT_RECHECK_TIMEOUT_S", 0.05)
        m.setattr(owner, name, stall)
        try:
            # Act
            r = await asyncio.wait_for(send(), timeout=3)
            async with ctx.db.write() as conn:      # 止まったまま。ロックは空いている。会議は書き換えず、変わっていないことを見る
                assert repo.get_meeting(conn, "m-1").status == "recording"
        finally:
            resume.set()
    # Assert
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"
    assert state() == ("recording", "missing", 0)
    again = await (client.post("/v1/meetings", json=MEETING) if operation == "reregister"
                   else finalize(client, "m-1", mic=1) if operation == "finalize" else _raw_put(client))
    assert again.status_code == 200


@pytest.mark.parametrize("operation", ["create", "store", "repair", "finalize"])
async def test_stalled_write_does_not_block_the_server(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, operation: str) -> None:
    """録音と meeting.json の書き込みはイベントループの外で行う。ループで書くと、止まった記憶装置（取り外し中など）で、読み取りの API・SSE まで止まる。"""
    # Arrange: 書き込みが、一時ファイルを最終の名前へ置き換えるところで止まる
    if operation != "create":
        await client.post("/v1/meetings", json=MEETING)
    if operation in ("repair", "finalize"):
        assert (await _raw_put(client)).status_code == 201
    if operation == "repair":
        (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
    resume, writing, written = threading.Event(), threading.Event(), threading.Event()
    real_replace = os.replace

    def stalled(src: str, dst: str | Path) -> None:
        writing.set()
        resume.wait(timeout=2)
        real_replace(src, dst)
        written.set()
    monkeypatch.setattr(os, "replace", stalled)
    send = {"create": lambda: client.post("/v1/meetings", json=MEETING), "finalize": lambda: finalize(client, "m-1", mic=1)}.get(operation, lambda: _raw_put(client))
    task = asyncio.create_task(send())
    try:
        await _wait_until(writing.is_set)
        # Act: 書き込みの途中で、別の要求に答えられる
        listed = await asyncio.wait_for(client.get("/v1/meetings"), timeout=1)
        # Assert: 書き終わるまで、書き込みロックは手放さない（会議の削除と入れ替わらない）
        assert listed.status_code == 200
        assert not written.is_set()
        assert ctx.db._lock.locked()
    finally:
        resume.set()
        response = await asyncio.wait_for(task, 5)
    assert response.status_code in (200, 201)
    assert written.is_set()


async def test_cancelled_put_keeps_the_write_lock_until_its_write_ends(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """要求が打ち切られても、始まった書き込みのスレッドは止められない。終わるまでロックを持つ。先に手放すと、その間に削除した会議の録音を、
    後からの rename が作り直す。"""
    # Arrange
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    resume, writing = threading.Event(), threading.Event()

    def stalled(*args: object) -> Path:
        writing.set()
        resume.wait(timeout=5)
        return write_atomic(*args)  # type: ignore[arg-type]
    monkeypatch.setattr(routes_phase1, "write_atomic", stalled)
    putting = asyncio.create_task(_raw_put(client))
    await _wait_until(writing.is_set)
    # Act: 何度打ち切っても待つ。その間に来た削除は、書き込みの後になる
    deleting = asyncio.create_task(delete_meeting(client, "m-1"))
    for _ in range(3):
        putting.cancel()
        await asyncio.sleep(0.01)
    still_locked = ctx.db._lock.locked() and not deleting.done()
    resume.set()
    # Assert
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(putting, 5)
    assert still_locked
    assert (await asyncio.wait_for(deleting, 5)).status_code == 204
    assert not recording_dir(ctx, "m-1").exists()


async def test_cancelled_write_is_awaited_without_spinning(monkeypatch: pytest.MonkeyPatch) -> None:
    """anyio は、取り消した要求が終わるまで、イベントループの 1 周ごとに取り消しを送り直す。受け取るたびに待ち直すと、書き込みが止まっている間
    （取り外し中の記憶装置など）ループが空回りし、CPU を使い続ける。"""
    # Arrange
    resume, writing = threading.Event(), threading.Event()
    waits, real_wait = 0, asyncio.wait

    def stalled() -> None:
        writing.set()
        resume.wait(timeout=5)

    async def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal waits
        waits += 1
        return await real_wait(*args, **kwargs)
    monkeypatch.setattr(asyncio, "wait", counted)
    scope = anyio.CancelScope()

    async def write() -> None:
        with scope:
            await handlers._write_off_loop(stalled)
    task = asyncio.create_task(write())
    await _wait_until(writing.is_set)
    # Act
    scope.cancel()
    await asyncio.sleep(0.1)
    waits_while_stalled, ended_early = waits, task.done()
    resume.set()
    await asyncio.wait_for(task, 5)
    # Assert: 書き終わるまで待ち、取り消しは終わった後に伝わる
    assert not ended_early
    assert waits_while_stalled <= 2
    assert scope.cancelled_caught


@pytest.mark.parametrize("recreated", [False, True])
async def test_meeting_json_is_not_written_for_a_meeting_deleted_after_the_commit(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                                  recreated: bool) -> None:
    """確定の控え（meeting.json）はコミットの後に書く。その間に会議が削除されていれば書かない。書くと、消した録音のディレクトリを作り直すか、
    同じ ID で作り直した会議の控えを前の会議の内容にする。"""
    # Arrange: 確定のコミットの直後（控えを書く前）に、削除（と作り直し）が終わる
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    real_publish = ctx.events.publish
    changes: list[asyncio.Task[None]] = []
    changing: contextvars.ContextVar[bool] = contextvars.ContextVar("changing", default=False)   # 要求が作る子タスクにも引き継がれる

    async def replace_meeting() -> None:
        changing.set(True)
        assert (await delete_meeting(client, "m-1")).status_code == 204
        if recreated:
            assert (await client.post("/v1/meetings", json={**MEETING, "title": "次の会議"})).status_code == 201

    def deleted_after_commit(meeting_id: str, event: dict[str, object]) -> None:
        real_publish(meeting_id, event)
        if not changes:
            changes.append(asyncio.create_task(replace_meeting()))
    monkeypatch.setattr(ctx.events, "publish", deleted_after_commit)
    lock = ctx.db._lock
    real_acquire = lock.acquire

    async def acquire_after_the_change() -> bool:
        if changes and not changing.get():
            await asyncio.wait({changes[0]}, timeout=5)
        return await real_acquire()
    monkeypatch.setattr(lock, "acquire", acquire_after_the_change)
    # Act
    r = await finalize(client, "m-1", mic=1)
    await changes[0]
    # Assert: 確定はコミット済みなので成功のまま
    assert r.status_code == 200
    path = recording_dir(ctx, "m-1") / "meeting.json"
    assert (json.loads(path.read_text(encoding="utf-8"))["title"] == "次の会議") if recreated else not path.parent.exists()


async def test_parallel_reregistrations_do_not_run_out_of_sync_workers(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """登録の再送の同期はロックの外なので重なる。ブラウザが同時に開く接続の数（6 本）までは、枠が足りずに失敗させない。"""
    # Arrange: 6 件の同期が同時に走るまで、どれも終わらない
    from minutes_local.api import routes_phase1
    meetings = [{**MEETING, "meetingId": f"m-{i}"} for i in range(6)]
    for meeting in meetings:
        assert (await client.post("/v1/meetings", json=meeting)).status_code == 201
    together = threading.Barrier(len(meetings), timeout=5)
    monkeypatch.setattr(routes_phase1, "sync_directories", lambda *_args: together.wait())
    # Act
    results = await asyncio.gather(*(client.post("/v1/meetings", json=meeting) for meeting in meetings))
    # Assert
    assert [r.status_code for r in results] == [200] * len(meetings)


async def test_put_does_not_store_a_chunk_of_a_meeting_deleted_while_waiting(client: httpx.AsyncClient, ctx: AppContext,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """PUT が書き込みロックを待つ間に会議が消えたら 404 を返し、消えた会議の録音を作らない。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        shutil.rmtree(recording_dir(ctx, "m-1"))
        repo.delete_meeting(conn, "m-1")
    # Act
    r = await putting
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    assert not recording_dir(ctx, "m-1").exists()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_atomic_write_syncs_the_directories_after_the_rename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """rename とディレクトリの作成は、親ディレクトリを同期するまで電源断で失われうる。成功を返す前に、データディレクトリまでの全段を同期する。
    作ったディレクトリだけを同期すると、同期に失敗した後のやり直し（ディレクトリは既にある）が、同期しないまま成功を返す。"""
    # Arrange: os.replace と、ディレクトリの os.fsync の順序を記録する
    events: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def recording_fsync(fd: int) -> None:
        inode = os.fstat(fd).st_ino
        events.extend(d for d in (".", "recordings", "recordings/m-1", "recordings/m-1/mic") if (tmp_path / d).stat().st_ino == inode)
        real_fsync(fd)

    def recording_replace(src: str, dst: str | Path) -> None:
        events.append("replace")
        real_replace(src, dst)
    monkeypatch.setattr(os, "fsync", recording_fsync)
    monkeypatch.setattr(os, "replace", recording_replace)
    for _ in range(2):          # 2 回目はディレクトリが既にある
        events.clear()
        # Act
        write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
        # Assert
        assert events == ["replace", "recordings/m-1/mic", "recordings/m-1", "recordings", "."]


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("unsupported", [None, errno.ENOTSUP, errno.EINVAL, errno.ENOTTY], ids=lambda c: "supported" if c is None else errno.errorcode[c])
def test_mac_writes_are_flushed_past_the_drive_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unsupported: int | None) -> None:
    """macOS の fsync は、記憶装置の書き込みキャッシュまでしか書き出さない。F_FULLFSYNC まで頼まないと、保存の成功を返した録音が電源断で消えうる。
    対応していないファイルシステム（ネットワーク共有など）では、fsync までで成功とする。"""
    # Arrange: Linux でも、macOS として走らせる
    calls: list[tuple[str, int]] = []
    real_fsync = os.fsync

    def recording_fsync(fd: int) -> None:
        calls.append(("fsync", os.fstat(fd).st_ino))
        real_fsync(fd)

    def fake_fcntl(fd: int, command: int) -> int:
        assert command == 51
        calls.append(("full", os.fstat(fd).st_ino))
        if unsupported is not None:
            raise OSError(unsupported, os.strerror(unsupported))
        return 0
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "fcntl", types.SimpleNamespace(F_FULLFSYNC=51, fcntl=fake_fcntl))
    monkeypatch.setattr(os, "fsync", recording_fsync)
    # Act
    path = write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
    # Assert: ファイル → 親からデータディレクトリまでの順に、どれも fsync と F_FULLFSYNC の両方を通す
    order = [p.stat().st_ino for p in (path, path.parent, tmp_path / "recordings/m-1", tmp_path / "recordings", tmp_path)]
    assert calls == [(kind, inode) for inode in order for kind in ("fsync", "full")]


def test_mac_flush_failure_is_not_reported_as_saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """書き出しそのものの失敗（I/O エラー）は、対応していないのとは違うので隠さない。"""
    def broken(_fd: int, _command: int) -> int:
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "fcntl", types.SimpleNamespace(F_FULLFSYNC=51, fcntl=broken))
    with pytest.raises(OSError):
        write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
    assert list(tmp_path.rglob("*.wav")) == []
    assert list(tmp_path.rglob("*.part")) == []


def test_checkpoints_are_flushed_past_the_drive_cache(ctx: AppContext) -> None:
    """録音を消す前の、行の削除の書き出し（flush_commits のチェックポイント）も同じ。"""
    with ctx.db.read() as conn:
        assert conn.execute("PRAGMA checkpoint_fullfsync").fetchone()[0] == 1


def _directory_sync(monkeypatch: pytest.MonkeyPatch, code: int | None) -> list[int]:
    """ディレクトリの同期を code で失敗させる（None なら成功させる）。戻り値は同期したディレクトリの inode（呼ばれた順）。"""
    synced: list[int] = []
    real_fsync = os.fsync

    def fsync(fd: int) -> None:
        st = os.fstat(fd)
        if stat.S_ISDIR(st.st_mode):
            if code is not None:
                raise OSError(code, os.strerror(code))
            synced.append(st.st_ino)
        real_fsync(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    return synced


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("target", ["repaired-chunk", "meeting-json"])
async def test_resend_does_not_succeed_until_the_directories_are_synced(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """rename の後の同期に失敗した書き込みは、ファイルが見えていても電源断で失われうる。やり直しは、ファイルがあることだけで成功を返さず、
    ディレクトリを同期してから返す（ブラウザは 200 を見て手元の録音を消しうる）。"""
    # Arrange: 書き戻し（rename まで）の後、ディレクトリの同期だけが失敗する
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    name = "mic/000000.wav" if target == "repaired-chunk" else "meeting.json"
    path = recording_dir(ctx, "m-1") / name
    path.unlink()

    async def send() -> httpx.Response:
        return await _raw_put(client) if target == "repaired-chunk" else await client.post("/v1/meetings", json=MEETING)
    with monkeypatch.context() as m:
        _directory_sync(m, errno.EIO)
        assert (await send()).status_code == 500 and path.exists()
        # Act / Assert: 同期できない間は、ファイルが見えていても成功を返さない。満杯なら 507
        assert (await send()).status_code == 500
    with monkeypatch.context() as m:
        _directory_sync(m, errno.ENOSPC)
        full = await send()
        assert full.status_code == 507 and full.json()["code"] == "INSUFFICIENT_STORAGE"
    # Act / Assert: 同期できれば成功する。ファイルの親からデータディレクトリまで同期している
    with monkeypatch.context() as m:
        synced = _directory_sync(m, None)
        assert (await send()).status_code == 200
    assert {path.parent.stat().st_ino, ctx.settings.data_dir.stat().st_ino} <= set(synced)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
async def test_put_of_a_chunk_registered_while_waiting_syncs_before_success(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """書き込みロックを待つ間に同じ内容が登録されたときも、ディレクトリを同期できなければ 200 を返さない。"""
    # Arrange: 待つ間に登録された行。ファイルは見えているが、まだ同期されていない
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=path.relative_to(ctx.settings.data_dir).as_posix(), sha256=sha256_hex(wav), created_at=0)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        repo.upsert_chunk(conn, registered)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wav)
        _directory_sync(monkeypatch, errno.EIO)
    # Act
    r = await putting
    # Assert
    assert r.status_code == 500


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
async def test_finalize_does_not_verify_audio_until_its_directories_are_synced(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """書き戻しが rename の後の同期に失敗した録音は、見えていても電源断で失われうる。同期できるまで、verified にも確定にもせず、
    ジョブも作らない（一覧は registered: true なので、ブラウザは送り直さずに確定へ進み、成功を見て手元の録音を消しうる）。"""
    # Arrange: 書き戻し（rename まで）の後、ディレクトリの同期だけが失敗した
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.unlink()

    def state() -> tuple[str, str, int]:
        with ctx.db.read() as conn:
            return (repo.get_meeting(conn, "m-1").status, repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status,
                    len(repo.list_jobs(conn, "m-1")))
    for code, status in ((errno.EIO, 500), (errno.ENOSPC, 507)):
        with monkeypatch.context() as m:
            _directory_sync(m, code)
            assert (await _raw_put(client)).status_code == status and path.exists()
            # Act / Assert: 同期できない間は確定しない
            assert (await finalize(client, "m-1", mic=1)).status_code == status
        assert state() == ("recording", "registered", 0)
    # Act / Assert: 同期できれば確定する。録音のディレクトリからデータディレクトリまで同期している
    with monkeypatch.context() as m:
        synced = _directory_sync(m, None)
        assert (await finalize(client, "m-1", mic=1)).status_code == 200
    assert {path.parent.stat().st_ino, ctx.settings.data_dir.stat().st_ino} <= set(synced)
    assert state() == ("transcribing", "verified", 1)


async def test_chunk_list_does_not_report_removed_audio_as_registered(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音だけが失われた後（行は残る。手で消した・記憶装置の故障など）、一覧は無い録音を registered: false で返す。true のままだと、ブラウザの確定処理は
    送り直さずに登録済みとみなし、手元の録音が消えた後は直せなくなる。"""
    # Arrange: 2 件のうち 1 件の録音だけが消えた
    await client.post("/v1/meetings", json=MEETING)
    for seq in range(2):
        assert (await _raw_put(client, seq=seq)).status_code == 201
    (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()

    async def registered() -> list[tuple[int, bool]]:
        return [(c["sequenceNo"], c["registered"]) for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]]
    # Act / Assert: 無い録音だけが registered: false。行（照合キーと sha256）は従来どおり返す
    assert await registered() == [(0, False), (1, True)]
    # Act / Assert: 一覧を見て送り直せば直り、確定できる
    assert (await _raw_put(client, seq=0)).status_code == 200
    assert await registered() == [(0, True), (1, True)]
    assert (await finalize(client, "m-1", mic=2)).status_code == 200


async def test_chunk_list_reports_audio_marked_missing_as_unregistered(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """サーバーが欠損・破損と記録した Chunk（save_status が missing）も、ファイルの有無によらず registered: false で返す。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.get_chunk_by_key(conn, "m-1", "mic", 0).id, save_status="missing")
    # Act
    chunks = (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]
    # Assert
    assert [c["registered"] for c in chunks] == [False]


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize(("code", "raises"), [(errno.EIO, True), (errno.EINVAL, False)], ids=["io-error", "unsupported-filesystem"])
def test_atomic_write_propagates_directory_sync_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, raises: bool) -> None:
    """ディレクトリの同期の失敗は、保存の失敗として上げる。同期の仕組みが無いファイルシステム（EINVAL）でだけ、同期せずに続ける。"""
    # Arrange
    real_fsync = os.fsync

    def failing_for_directories(fd: int) -> None:
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(code, os.strerror(code))
        real_fsync(fd)
    monkeypatch.setattr(os, "fsync", failing_for_directories)
    # Act / Assert
    if raises:
        with pytest.raises(OSError) as e:
            write_atomic(tmp_path, "recordings/m-1/meeting.json", b"x")
        assert e.value.errno == code
    else:
        assert write_atomic(tmp_path, "recordings/m-1/meeting.json", b"x").read_bytes() == b"x"


def test_concurrent_atomic_writes_to_same_path_do_not_share_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 両スレッドが一時ファイルを書き終えてから rename するよう待ち合わせる
    original_replace = os.replace
    barrier = threading.Barrier(2)

    def waiting_replace(src: str, dst: str | Path) -> None:
        barrier.wait(timeout=2)
        original_replace(src, dst)
    monkeypatch.setattr(os, "replace", waiting_replace)

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(write_atomic, tmp_path, "recordings/m-1/meeting.json", data) for data in (b"first", b"second")]
        errors = [f.exception() for f in futures]

    # Assert: 一時ファイル名が固定だと片方が相手のファイルを rename して失敗する
    assert errors == [None, None]
    assert (tmp_path / "recordings/m-1/meeting.json").read_bytes() in (b"first", b"second")
    assert not list(tmp_path.rglob("*.part"))


async def test_concurrent_finalize_keeps_first_result_in_db_and_snapshot(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)

    def body(ended_at: int) -> dict[str, object]:
        return {"expectedChunkCounts": {"mic": 1, "system": 0}, "endedAtEpochMs": ended_at, "totalAudioFrames": ended_at}
    results = await asyncio.gather(*(client.post("/v1/meetings/m-1/finalize", json=body(e)) for e in (2000, 3000)))

    assert [r.status_code for r in results] == [200, 200]
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
    assert m.ended_at in (2000, 3000) and m.total_audio_frames == m.ended_at       # 片方の値だけがそろって残る
    snapshot = json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))
    assert (snapshot["endedAtEpochMs"], snapshot["totalAudioFrames"]) == (m.ended_at, m.total_audio_frames)


# ---- 停止理由（Phase 1 §12） ----

async def test_stop_metadata_is_stored_and_first_finalize_wins(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    body = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0,
            "stopReason": "mic_ended", "stopDetectedAtEpochMs": 1800}
    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200
    path = recording_dir(ctx, "m-1") / "meeting.json"
    path.unlink()                                                                    # 再送で控えを書き直すことを確かめる
    changed = {**body, "stopReason": "manual", "stopDetectedAtEpochMs": 1900}
    assert (await client.post("/v1/meetings/m-1/finalize", json=changed)).status_code == 200
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
    assert (m.stop_reason, m.stop_detected_at) == ("mic_ended", 1800)
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    assert (snapshot["stopReason"], snapshot["stopDetectedAtEpochMs"]) == ("mic_ended", 1800)


async def test_invalid_stop_metadata_is_rejected_and_legacy_request_stays_unknown(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    base = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0}
    for invalid in ({"stopReason": "manual"}, {"stopDetectedAtEpochMs": 1800},
                    {"stopReason": "cable_unplugged", "stopDetectedAtEpochMs": 1800},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": -1},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": True},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": 2**63}):
        assert (await client.post("/v1/meetings/m-1/finalize", json={**base, **invalid})).status_code == 422
    assert (await client.post("/v1/meetings/m-1/finalize", json=base)).status_code == 200
    # 旧クライアントで確定済みの理由を、後から届いた値で埋めない
    late = {**base, "stopReason": "manual", "stopDetectedAtEpochMs": 1800}
    assert (await client.post("/v1/meetings/m-1/finalize", json=late)).status_code == 200
    snapshot = json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))
    assert snapshot["stopReason"] is None and snapshot["stopDetectedAtEpochMs"] is None


# ---- トークンと配信 ----

def test_rotate_token_changes_value_and_keeps_owner_only_permission(tmp_path: Path) -> None:
    path = tmp_path / "data" / "token"
    assert read_token(path) is None
    first = rotate_token(path)
    path.chmod(0o644)
    second = rotate_token(path)
    assert first != second and len(second) == 64 and read_token(path) == second
    # Windows の st_mode は ACL を表さない（権限はデータディレクトリの ACL で守る。下の Windows の ACL のテスト）
    if not sys.platform.startswith("win"):
        assert path.stat().st_mode & 0o777 == 0o600


def test_rotate_token_creates_token_owner_only_from_creation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """作成後に締めるだけでは、その間は umask どおりの権限で読める（確認項目書 AU-02 の作成時の権限）。"""
    # Arrange: まだ無いトークン。トークンのパスへの os.open の引数を記録する
    path = tmp_path / "data" / "token"
    opened: list[tuple[int, int]] = []
    real_open = os.open

    def recording_open(file: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if Path(file) == path:
            opened.append((flags, mode))
        return real_open(file, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", recording_open)
    # Act
    rotate_token(path)
    # Assert
    assert opened
    assert all(flags & os.O_CREAT and mode == 0o600 for flags, mode in opened)


def test_rotate_token_writes_every_byte_even_when_writes_are_short(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """os.write は途中までしか書かないことがある。1 回で終えると、サーバーが受け付ける値とファイルの値が食い違う。"""
    # Arrange
    path, real_write = tmp_path / "data" / "token", os.write
    monkeypatch.setattr(os, "write", lambda fd, data: real_write(fd, data[:10]))
    # Act
    token = rotate_token(path)
    # Assert
    assert len(token) == 64 and read_token(path) == token


def test_rotate_token_raises_when_a_later_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """続きの書き込みの失敗（ディスク満杯）も送出する。書きかけのトークンで起動しない。"""
    # Arrange: 1 回目は途中まで、2 回目は失敗
    calls, real_write = 0, os.write

    def short_then_full(fd: int, data: bytes) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_write(fd, data[:10])
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(os, "write", short_then_full)
    # Act / Assert
    with pytest.raises(OSError):
        rotate_token(tmp_path / "data" / "token")


def test_acquire_data_dir_lock_allows_only_one_server(tmp_path: Path) -> None:
    # Arrange: 1 つ目の serve がロックを持つ
    data_dir = tmp_path / "data"
    first = acquire_data_dir_lock(data_dir)
    assert first is not None
    try:
        # Act / Assert: 2 つ目は取れない（別のポートで起動しても、動いているサーバーのトークンを作り直さない）
        assert acquire_data_dir_lock(data_dir) is None
    finally:
        os.close(first)
    # 1 つ目が終われば取れる
    again = acquire_data_dir_lock(data_dir)
    assert again is not None
    os.close(again)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("entry", ["lock", "context"])
async def test_new_data_dir_is_synced_into_its_parents(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
                                                       monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry: str) -> None:
    """データディレクトリを作ったら、それを載せている親も同期する。しないと、保存の成功を返した録音ごと、電源断でディレクトリが消えうる
    （write_atomic が同期するのはデータディレクトリまで）。前の起動が同期に失敗していても、次の起動で同期する。"""
    # Arrange: 親も無いデータディレクトリ。1 回目の起動は同期に失敗する
    data_dir = tmp_path / "new" / "minutes"

    async def start() -> None:
        if entry == "lock":
            fd = acquire_data_dir_lock(data_dir)
            assert fd is not None
            os.close(fd)
            return
        c = await build_context(replace(settings, data_dir=data_dir), stt_provider=stt_provider, vad_provider=FakeVADProvider(),
                                llm_provider=llm_provider, hardware=CPU_HW)
        c.stt.shutdown()
        c.db.close()
    with monkeypatch.context() as m:
        _directory_sync(m, errno.EIO)
        with pytest.raises(OSError):
            await start()
    assert data_dir.is_dir()
    # Act
    synced = _directory_sync(monkeypatch, None)
    await start()
    # Assert
    assert {(tmp_path / "new").stat().st_ino, tmp_path.stat().st_ino} <= set(synced)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_unreadable_ancestors_do_not_stop_the_start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """書き込めない祖先（利用者が読めない /home など）には何も作れないので、同期しない。開こうとすると、起動できなくなる。"""
    # Arrange: tmp_path より上は、開くことも書くこともできない
    real_open, real_access = os.open, os.access

    def guarded_open(path: str | os.PathLike[str], *args: object, **kwargs: object) -> int:
        if Path(path) in tmp_path.resolve().parents:
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_open(path, *args, **kwargs)  # type: ignore[arg-type]
    monkeypatch.setattr(os, "open", guarded_open)
    monkeypatch.setattr(os, "access", lambda path, mode, **kw: Path(path) not in tmp_path.resolve().parents and real_access(path, mode, **kw))
    synced = _directory_sync(monkeypatch, None)
    # Act
    fd = acquire_data_dir_lock(tmp_path / "data")
    # Assert
    assert fd is not None
    assert tmp_path.stat().st_ino in synced
    os.close(fd)


def _record_created_dir_modes(monkeypatch: pytest.MonkeyPatch) -> dict[Path, int]:
    """実際に作れた os.mkdir の mode だけを記録する（確認項目書 AU-02 の作成時の権限）。

    Path.mkdir(exist_ok=True) は既にあるディレクトリにも os.mkdir(path, 0o777) を呼んで FileExistsError を捨てる
    （Database の path.parent.mkdir など）。全呼び出しを記録すると、作成と関係ない 0o777 が残る。
    """
    created: dict[Path, int] = {}
    real_mkdir = os.mkdir

    def recording_mkdir(path: str | os.PathLike[str], mode: int = 0o777, *, dir_fd: int | None = None) -> None:
        real_mkdir(path, mode, dir_fd=dir_fd)
        created[Path(path)] = mode

    monkeypatch.setattr(os, "mkdir", recording_mkdir)
    return created


def test_acquire_data_dir_lock_creates_data_dir_owner_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """serve で最初にデータディレクトリを作るのはロック。作成後に締めるだけでは、その間は umask どおりの権限で開ける。"""
    # Arrange: まだ無いデータディレクトリ
    data_dir = tmp_path / "data"
    created = _record_created_dir_modes(monkeypatch)
    # Act
    fd = acquire_data_dir_lock(data_dir)
    assert fd is not None
    os.close(fd)
    # Assert
    assert created[data_dir] == 0o700


async def test_build_context_creates_data_dir_owner_only(settings: Settings, stt_provider: FakeSTTProvider,
                                                         llm_provider: FakeSummaryProvider,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """serve を通らない入口（doctor など）で最初に作るのは build_context。ctx フィクスチャは mkdir を包む前に作られるので直接呼ぶ。"""
    # Arrange: まだ無いデータディレクトリ
    assert not settings.data_dir.exists()
    created = _record_created_dir_modes(monkeypatch)
    # Act
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=CPU_HW)
    try:
        # Assert
        assert created[settings.data_dir] == 0o700
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows の st_mode は ACL を表さない。ACL は下の Windows のテストで確かめる")
def test_restrict_to_current_user_sets_owner_only_mode_on_unix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(sys, "platform", "linux")
    target = tmp_path / "data"
    target.mkdir(mode=0o755)
    # Act
    restrict_to_current_user(target)
    # Assert
    assert target.stat().st_mode & 0o777 == 0o700


def test_restrict_to_current_user_sets_windows_acl_by_user_sid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows の os.chmod は ACL に効かない。ルートを先に SID だけにしてから、既存の配下を 1 件ずつ継承に戻す。"""
    # Arrange: 既存の配下（ファイルとサブディレクトリ）がある
    (tmp_path / "token").write_text("x")
    (tmp_path / "recordings").mkdir()
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        out = '"pc\\alice","S-1-5-21-1-2-3-1001"\r\n' if args[0].lower().endswith("whoami.exe") else ""
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("SystemRoot", "C:\\Windows")
    monkeypatch.setattr(subprocess, "run", fake_run)
    # Act
    restrict_to_current_user(tmp_path)
    # Assert
    icacls = [c for c in calls if c[0].lower().endswith("icacls.exe")]
    # ルートを先に締め、配下の明示 ACE はルートに触れずに 1 件ずつ消す（ルートに /reset や再帰の操作をかけない）。順序も検証する
    exe = icacls[0][0]
    assert icacls == [
        [exe, str(tmp_path), "/inheritance:r", "/grant:r", "*S-1-5-21-1-2-3-1001:(OI)(CI)F"],
        [exe, str(tmp_path / "recordings"), "/reset", "/T", "/Q"],
        [exe, str(tmp_path / "token"), "/reset", "/Q"],
    ]


def test_restrict_to_current_user_does_not_touch_descendants_when_root_acl_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: ルートの ACL の設定に失敗する
    (tmp_path / "recordings").mkdir()
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0].lower().endswith("whoami.exe"):
            return subprocess.CompletedProcess(args, 0, stdout='"pc\\alice","S-1-5-21-1-2-3-1001"\r\n', stderr="")
        raise subprocess.CalledProcessError(5, args)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "run", fake_run)
    # Act / Assert: 起動を止め、配下には触らない
    with pytest.raises(subprocess.CalledProcessError):
        restrict_to_current_user(tmp_path)
    assert [c[1] for c in calls if c[0].lower().endswith("icacls.exe")] == [str(tmp_path)]


def test_restrict_to_current_user_fails_closed_on_unexpected_sid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: whoami の出力が SID の形でない
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "run", lambda args, **_: subprocess.CompletedProcess(args, 0, stdout='"pc\\alice","Everyone"\r\n', stderr=""))
    # Act / Assert: ACL を緩いまま起動しない
    with pytest.raises(RuntimeError, match="SID"):
        restrict_to_current_user(tmp_path)


def test_bind_listen_socket_fails_while_port_is_in_use() -> None:
    """serve はこの確保が成功してからトークンを作り直す。使用中なら OSError で止まり、トークンファイルに触れない。"""
    with bind_listen_socket("127.0.0.1", 0) as first:
        port = first.getsockname()[1]
        with pytest.raises(OSError):
            bind_listen_socket("127.0.0.1", port)


@pytest.mark.parametrize("bind", ["0.0.0.0", "::", "192.168.1.10", "fd00::10", "minutes.example"])
def test_serve_refuses_non_loopback_bind_before_touching_anything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                  capsys: pytest.CaptureFixture[str], bind: str) -> None:
    """TLS の無い serve は、ワイルドカードも特定の非 loopback アドレス・ホスト名も拒否する（セキュリティ確認項目 SE-01）。"""
    # Arrange: ロックの取得で止める（拒否されずに進んでも、実際に待ち受けない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    (tmp_path / "token").write_text("existing", encoding="ascii")
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act
    code = cli.main(["serve", "--bind", bind])
    # Assert: ロックも取らずに終わり、トークンを書き換えない
    assert code == 2 and locked == []
    assert "ERROR" in capsys.readouterr().err
    assert (tmp_path / "token").read_text(encoding="ascii") == "existing"


def test_serve_accepts_loopback_bind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act: 既定と明示のどちらも、bind の検査を通ってロックの取得まで進む
    codes = [cli.main(["serve"]), cli.main(["serve", "--bind", "127.0.0.1"])]
    # Assert
    assert codes == [1, 1] and len(locked) == 2


@pytest.mark.parametrize("data_dir", [r"\\attacker.example\share\minutes", r"\\?\UNC\attacker.example\share\minutes",
                                      "//attacker.example/share/minutes", "smb://attacker.example/share"])
def test_serve_refuses_network_data_dir_before_touching_anything(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                                                                 data_dir: str) -> None:
    """MINUTES_DATA_DIR がネットワーク上の場所なら、ロック・ACL の設定（icacls）・トークンに触れる前に起動を拒否する（§4.4）。"""
    # Arrange: ロックの取得と build_context で止める（拒否されずに進んでも、実際には作らない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", data_dir)
    touched: list[object] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda d: touched.append(d))
    monkeypatch.setattr(cli, "build_context", lambda *a, **k: touched.append(a))
    # Act
    codes = [cli.main(["serve"]), cli.main(["doctor"]), cli.main(["token"])]
    # Assert: どのコマンドもデータディレクトリに触れずに 2 で終わる
    assert codes == [2, 2, 2] and touched == []
    assert "network location" in capsys.readouterr().err


@pytest.mark.parametrize("version", [(3, 11, 9, "final", 0), (3, 11, 10, "candidate", 1), (3, 12, 0, "final", 0),
                                     (3, 12, 3, "final", 0), (3, 12, 4, "candidate", 1), (3, 13, 0, "alpha", 1),
                                     (3, 13, 0, "alpha", 6)])
def test_require_windows_mkdir_acl_refuses_windows_python_without_mkdir_acl(version: tuple[int, int, int, str, int]) -> None:
    """Windows の mkdir(mode=0o700) が新しいディレクトリの ACL を締めない版（3.11.10 の正式版より前・3.12.0〜3.12.3・3.13.0a1〜a6。
    CVE-2024-4030）は断る（確認項目書 AU-02）。先行版は版の番号が正式版と同じなので、リリースレベルで見分ける。3.11.10rc1・3.12.4rc1 は
    境目の正式版より前なので断る（3 つ組の (3, 11, 10) と比べると境目以上とみなされて通る）。"""
    # Arrange
    from minutes_local.bootstrap import UnsafeWindowsPythonError, require_windows_mkdir_acl
    # Act / Assert
    with pytest.raises(UnsafeWindowsPythonError, match="CVE-2024-4030"):
        require_windows_mkdir_acl("win32", version)


@pytest.mark.parametrize(("platform", "version"), [("win32", (3, 11, 10, "final", 0)), ("win32", (3, 12, 4, "final", 0)),
                                                   ("win32", (3, 13, 0, "beta", 1)), ("win32", (3, 13, 0, "final", 0)),
                                                   ("win32", (3, 14, 0, "alpha", 1)), ("linux", (3, 11, 2, "final", 0)),
                                                   ("linux", (3, 12, 3, "final", 0)), ("darwin", (3, 11, 0, "final", 0))])
def test_require_windows_mkdir_acl_accepts_fixed_windows_python_and_other_os(platform: str,
                                                                             version: tuple[int, int, int, str, int]) -> None:
    """断るのは Windows の古い版だけ。Windows 以外は mode が効くので、修正を版を変えずに取り込むディストリビューションの Python（3.11.2・3.12.3 など）も通す。"""
    # Arrange
    from minutes_local.bootstrap import require_windows_mkdir_acl
    # Act / Assert: 例外にならない
    require_windows_mkdir_acl(platform, version)


def test_cli_refuses_windows_python_without_mkdir_acl_before_touching_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                             capsys: pytest.CaptureFixture[str]) -> None:
    """Windows の古い Python では、どのコマンドもデータディレクトリを作らずに 2 で終わる（mode が効かず、締めるまで親の ACL のまま）。"""
    # Arrange: Windows の 3.12.3 として確かめさせ、ロックと build_context で止める（断られずに進んでも、実際には作らない）
    from minutes_local import __main__ as cli
    from minutes_local import bootstrap
    data_dir = tmp_path / "data"
    monkeypatch.setenv("MINUTES_DATA_DIR", str(data_dir))
    real_check = bootstrap.require_windows_mkdir_acl
    monkeypatch.setattr(cli, "require_windows_mkdir_acl", lambda: real_check("win32", (3, 12, 3, "final", 0)))
    touched: list[object] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda d: touched.append(d))
    monkeypatch.setattr(cli, "build_context", lambda *a, **k: touched.append(a))
    # Act
    codes = [cli.main(["serve"]), cli.main(["doctor"]), cli.main(["token"])]
    # Assert: データディレクトリを作らず、ロックも build_context も呼ばない
    assert codes == [2, 2, 2] and touched == []
    assert not data_dir.exists()
    assert "CVE-2024-4030" in capsys.readouterr().err


@pytest.mark.parametrize("data_dir", [r"\\?\C:\minutes", r"C:\minutes", "C://minutes", "/srv/minutes", "private/phase1-data"])
def test_settings_from_env_accepts_local_data_dir(monkeypatch: pytest.MonkeyPatch, data_dir: str) -> None:
    """拒否の対照：ローカルのパス（拡張長のドライブ・相対パスを含む）はそのまま使う。"""
    # Arrange
    from minutes_local.config import settings_from_env
    monkeypatch.setenv("MINUTES_DATA_DIR", data_dir)
    # Act
    s = settings_from_env()
    # Assert
    assert s.data_dir == Path(data_dir)


@pytest.mark.parametrize(("platform", "var", "value"), [("win32", "LOCALAPPDATA", r"\\attacker.example\share\AppData\Local"),
                                                       ("linux", "XDG_DATA_HOME", "//attacker.example/share/data"),
                                                       ("linux", "XDG_DATA_HOME", "smb://attacker.example/share")])
def test_settings_from_env_refuses_network_default_data_dir(monkeypatch: pytest.MonkeyPatch, platform: str, var: str, value: str) -> None:
    """MINUTES_DATA_DIR が無くても、既定のデータディレクトリ（LOCALAPPDATA・XDG_DATA_HOME から作る）がネットワーク上なら拒否する（§4.4）。"""
    # Arrange: リダイレクトされたプロファイルなどで、既定の元になる環境変数が UNC パス・URL を指している
    # （URL は Path にすると「smb:/attacker…」に縮むので、Path にする前の文字列で確かめないと通ってしまう）
    from minutes_local import config
    monkeypatch.delenv("MINUTES_DATA_DIR", raising=False)
    monkeypatch.setattr(config.sys, "platform", platform)
    monkeypatch.setenv(var, value)
    # Act / Assert
    with pytest.raises(config.NetworkDataDirError, match="network location"):
        config.settings_from_env()


async def test_web_dir_is_served_at_root_without_token_and_does_not_shadow_api(ctx: AppContext, tmp_path: Path) -> None:
    web = tmp_path / "dist"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>minutes</title>")
    ctx.settings = replace(ctx.settings, web_dir=web)
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        page = await c.get("/")
        api = await c.get("/v1/meetings")
    assert page.status_code == 200 and "minutes" in page.text
    assert api.status_code == 401                                                    # /v1/ は従来どおり認証が要る
