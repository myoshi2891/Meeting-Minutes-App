# tests/conftest.py
from __future__ import annotations

import json
import math
import re
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.api.app import create_app
from minutes_local.bootstrap import build_context
from minutes_local.config import Settings
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.hw.tiers import SttCandidate
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.provider import LLMRequest
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.storage.files import build_wav, sha256_hex
from minutes_local.vad.fake_provider import FakeVADProvider

TOKEN = "test-token"
BASE = "http://127.0.0.1:43117"
CPU_HW = Hardware(gpu=GpuInfo(False, None, None, None), cpu_cores=4, total_memory_bytes=16 * 1024 ** 3, free_disk_bytes=10 * 1024 ** 3)


def sine_pcm(seconds: float, freq: float = 440.0, amplitude: float = 0.3) -> bytes:
    n = int(seconds * 16000)
    return struct.pack(f"<{n}h", *(int(amplitude * 32767 * math.sin(2 * math.pi * freq * i / 16000)) for i in range(n)))


def silence_pcm(seconds: float) -> bytes:
    return b"\x00\x00" * int(seconds * 16000)


def _reduced_summary(partials: list[dict[str, Any]]) -> dict[str, Any]:
    """区間ごとの要約（Reduce の入力）を 1 つにまとめる。根拠はそのまま引き継ぎ、同じ内容の項目は先のものだけを残す。"""
    def merged(field: str, key: str) -> list[dict[str, Any]]:
        first: dict[str, dict[str, Any]] = {}
        for item in (item for p in partials for item in p[field]):
            first.setdefault(item[key], item)
        return list(first.values())
    return {"summary": "テスト会議の要約", "topics": merged("topics", "title"), "decisions": merged("decisions", "text"),
            "actionItems": merged("actionItems", "task")}


def valid_summary_response(req: LLMRequest) -> str:
    """transcript 中の [seg:xxxxxxxx] を根拠として引用する、検証を通る応答。Reduce の要求には、区間の要約の根拠を引き継いで返す。"""
    # Reduce の入力は transcript の行ではなく区間の要約の JSON（prompts.reduce_prompt）。[seg:…] を探すと根拠が空になり、全項目が検証で落ちる
    partials = re.findall(r"^--- 区間 \d+ ---\n(.*)$", req.user, re.MULTILINE)
    if partials:
        return json.dumps(_reduced_summary([json.loads(p) for p in partials]), ensure_ascii=False)
    # 段階2（v4.0 §66.2）を通すには、逐語引用とその位置まで揃える必要がある。
    # 本文を伴わないダミー応答にすると検証が素通りし、回帰テストの意味がなくなる
    hits = re.findall(r"\[seg:([0-9a-f]{8,12})\]\s*(.*)", req.user)
    first = hits[:1]
    ids = [h[0] for h in first]
    quote = first[0][1] if first else ""
    span = {"segmentId": ids[0], "start": 0, "end": len(quote)} if first else {"segmentId": "", "start": 0, "end": 0}
    evidence = {"sourceSegmentIds": ids, "quote": quote, "evidenceSpan": span}
    return json.dumps({
        "summary": "テスト会議の要約",
        "topics": [{"title": "話題A", "description": "説明", "sourceSegmentIds": ids}],
        # claim は quote に裏付けられている必要があるので、引用本文から作る
        "decisions": [{"text": quote, **evidence}],
        "actionItems": [{"task": quote, "assignee": None, "deadline": None, **evidence}],
    }, ensure_ascii=False)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def stt_provider() -> FakeSTTProvider:
    return FakeSTTProvider()


@pytest.fixture
def llm_provider() -> FakeSummaryProvider:
    return FakeSummaryProvider([valid_summary_response] * 10)


@pytest.fixture
async def ctx(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider) -> AsyncIterator[AppContext]:
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=CPU_HW)
    c.models.stt = SttCandidate("small", "int8", 0)   # モデル未配置環境でも STT ジョブを流すため
    c.models.installed_stt = {"small", "base", "tiny"}
    try:
        yield c
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.fixture
def runner(ctx: AppContext) -> JobRunner:
    return JobRunner(ctx, HANDLERS)


@pytest.fixture
async def client(ctx: AppContext) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        yield c


def recording_dir(ctx: AppContext, meeting_id: str) -> Path:
    """会議の録音ディレクトリ。物理配置はフェーズで変わるので、テストはこの関数経由で参照する。"""
    return ctx.settings.data_dir / "recordings" / meeting_id


async def create_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> None:
    r = await client.post("/v1/meetings", json={"meetingId": meeting_id, "title": "t", "sessionStartEpochMs": 0,
                                                "nativeSampleRate": 48000, "consentConfirmedAt": 1})
    assert r.status_code in (200, 201)


async def put_chunk(client: httpx.AsyncClient, meeting_id: str, seq: int, pcm: bytes, source: str = "mic",
                    meta: str | None = None) -> httpx.Response:
    """meta は X-Chunk-Meta の中身（Base64URL 済み）。未指定なら既定のメタデータを組み立てる。"""
    wav = build_wav(pcm)
    duration = len(pcm) // 32
    import base64
    if meta is None:
        # Phase 1 のクライアントが送る ChunkTimingMetadata のうち、サーバーが照合する項目（§21.2）
        body = {"meetingId": meeting_id, "source": source, "sequenceNo": seq, "sampleCount": len(pcm) // 2,
                "startOffsetMs": seq * 30000, "endOffsetMs": seq * 30000 + duration, "vadScore": 0.5, "hasVoice": True}
        meta = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return await client.put(f"/v1/meetings/{meeting_id}/chunks/{source}/{seq}", content=wav,
                            headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": meta})


async def finalize(client: httpx.AsyncClient, meeting_id: str, mic: int, system: int = 0) -> httpx.Response:
    return await client.post(f"/v1/meetings/{meeting_id}/finalize",
                             json={"expectedChunkCounts": {"mic": mic, "system": system}, "endedAtEpochMs": 1, "totalAudioFrames": mic * 480000})


async def delete_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> httpx.Response:
    """画面と同じく、会議の詳細で読んだ世代を付けて削除する（§21.3）。"""
    generation = (await client.get(f"/v1/meetings/{meeting_id}")).json().get("generation", "")
    return await client.delete(f"/v1/meetings/{meeting_id}", headers={"If-Match": generation})


ChunkFactory = Callable[[float], bytes]
