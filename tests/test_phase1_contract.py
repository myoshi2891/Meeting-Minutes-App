# tests/test_phase1_contract.py
from __future__ import annotations

import base64
import json

import httpx

from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.storage.files import build_wav, sha256_hex
from tests.conftest import BASE, TOKEN, create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def test_health_without_token_has_no_capabilities(ctx: AppContext) -> None:
    from minutes_local.api.app import create_app
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        r = await c.get("/v1/health")
        assert r.status_code == 200
        assert r.json()["service"] == "minutes-local"
        assert "capabilities" not in r.json()
        assert (await c.get("/v1/meetings")).status_code == 401


async def test_health_with_token(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/health")
    caps = r.json()["capabilities"]
    assert caps["tier"] == "cpu_only" and caps["sttModel"] == "small"


async def test_create_meeting_idempotent(client: httpx.AsyncClient) -> None:
    body = {"meetingId": "m-x", "title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 44100, "consentConfirmedAt": 1}
    assert (await client.post("/v1/meetings", json=body)).status_code == 201
    assert (await client.post("/v1/meetings", json=body)).status_code == 200


async def test_put_chunk_idempotent_and_conflict(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    pcm = sine_pcm(30)
    r1 = await put_chunk(client, "m-1", 0, pcm)
    assert r1.status_code == 201 and r1.json()["registered"] is True and r1.json()["sizeBytes"] == 960044
    r2 = await put_chunk(client, "m-1", 0, pcm)
    assert r2.status_code == 200 and r2.json()["sha256"] == r1.json()["sha256"]
    r3 = await put_chunk(client, "m-1", 0, sine_pcm(30, freq=880))
    assert r3.status_code == 409 and r3.json()["code"] == "CONFLICT_HASH_MISMATCH"
    assert (ctx.settings.data_dir / "recordings/m-1/mic/000000.wav").exists()
    assert not list((ctx.settings.data_dir / "recordings/m-1/mic").glob("*.part"))


async def test_put_chunk_rejects_invalid_wav_and_bad_hash(client: httpx.AsyncClient) -> None:
    """壊れた WAV と、本文と違う sha256 をそれぞれ断る。ほかのヘッダは正しくし、理由も見る（ヘッダの欠落でも 422 になるので、それでは通さない）。"""
    # Arrange: 1 秒の正しい Chunk のメタデータ
    await create_meeting(client)
    meta = base64.urlsafe_b64encode(json.dumps({
        "meetingId": "m-1", "source": "mic", "sequenceNo": 0, "sampleCount": 16000,
        "startOffsetMs": 0, "endOffsetMs": 1000, "vadScore": 0.5, "hasVoice": True}).encode()).decode().rstrip("=")

    async def put(content: bytes, sha256: str) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/chunks/mic/0", content=content,
                                headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256, "X-Chunk-Meta": meta})
    wav = build_wav(sine_pcm(1))
    # Act
    broken = await put(b"RIFFxxxx", sha256_hex(b"RIFFxxxx"))
    mismatched = await put(wav, "0" * 64)
    # Assert
    assert broken.status_code == 422
    assert (broken.json()["code"], broken.json()["error"]) == ("VALIDATION", "invalid wav")
    assert mismatched.status_code == 422
    assert (mismatched.json()["code"], mismatched.json()["error"]) == ("VALIDATION", "sha256 header mismatch")
    assert (await put(wav, sha256_hex(wav))).status_code == 201          # 同じメタデータで、正しい本文と sha256 なら通る


async def test_list_and_finalize(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(3):
        await put_chunk(client, "m-1", seq, sine_pcm(30) if seq != 1 else silence_pcm(30))
    r = await client.get("/v1/meetings/m-1/chunks")
    assert [c["sequenceNo"] for c in r.json()["chunks"]] == [0, 1, 2]
    bad = await finalize(client, "m-1", mic=4)
    assert bad.status_code == 409 and bad.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    ok = await finalize(client, "m-1", mic=3)
    assert ok.status_code == 200 and ok.json()["registeredChunkCounts"] == {"mic": 3, "system": 0}
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "transcribing"
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3
        assert all(c.save_status == "verified" for c in repo.list_chunks(conn, "m-1"))
    again = await finalize(client, "m-1", mic=3)
    assert again.status_code == 200
    with ctx.db.read() as conn:
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3  # 冪等
