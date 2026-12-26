# tests/test_pipeline.py
from __future__ import annotations

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import _sampled_for_stt, handle_transcribe
from minutes_local.jobs.retry import InvalidAudioError
from minutes_local.jobs.runner import JobRunner
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.provider import STTSegment
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def test_full_pipeline_with_silent_chunk(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    for seq, pcm in enumerate([sine_pcm(30), silence_pcm(30), sine_pcm(30)]):
        await put_chunk(client, "m-1", seq, pcm)
    await finalize(client, "m-1", mic=3)
    n = await runner.run_until_idle()
    assert n == 3 + 2 + 1 + 1   # vad×3, transcribe×2, merge, summary
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        chunks = repo.list_chunks(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
        summary = repo.latest_summary(conn, "m-1")
    assert m.status == "completed" and m.transcript_version == 1 and m.stt_model_used == "small"
    assert [c.stt_status for c in chunks] == ["completed", "skipped", "completed"]
    assert all(c.vad_source == "server_silero" for c in chunks)
    # Chunk 0: 6 セグメント。Chunk 2: 前 Chunk 末尾 3 秒を連結した 33 秒入力から 7 セグメント（先頭は境界を跨ぐため保持）
    assert len(segs) == 13
    assert segs[0].start_ms == 0 and segs[-1].end_ms == 90000
    boundary = [x for x in segs if x.start_ms == 57000]
    assert len(boundary) == 1 and boundary[0].end_ms == 62000     # 60000 − 3000 + 0 〜 60000 − 3000 + 5000
    assert summary is not None and summary.version == 1
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["status"] == "completed" and detail["latestSummaryVersion"] == 1
    tr = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert tr["transcriptVersion"] == 1 and len(tr["segments"]) == 13 and tr["gaps"] == []
    sm = (await client.get("/v1/meetings/m-1/summary")).json()
    assert sm["summary"]["rejected"] == [] and sm["validation"]["mapWindows"] == 1


async def test_all_silent_meeting_still_completes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


@pytest.mark.parametrize("server_vad", [True, False], ids=["server-vad", "browser-vad"])
@pytest.mark.parametrize(("ratio", "status"), [(0.0, "skipped"), (1.0, "completed")])
async def test_sampling_ratio_sends_silent_chunks_to_stt(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                                         server_vad: bool, ratio: float, status: str) -> None:
    """設定 vadSamplingRatio の割合だけ、無音と判定した Chunk も STT に回す（基本設計 §13.2）。既定の 0 では回さない。VAD の判定は書き換えない。"""
    # Arrange: サーバーの VAD があればその判定、無ければブラウザの判定（hasVoice）で無音になる Chunk。STT は小声の発話を拾う
    stt_provider.script = lambda _req: [STTSegment(0.0, 2.0, "小声の発話", -0.2, 0.05)]
    if not server_vad:
        ctx.vad = None
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.list_chunks(conn, "m-1")[0].id, has_voice=False)
    assert (await client.put("/v1/settings", json={"vadSamplingRatio": ratio})).status_code == 200
    await finalize(client, "m-1", mic=1)
    # Act
    await runner.run_until_idle()
    # Assert: 文字起こしの結果があれば、無音の判定の誤りとして数える
    with ctx.db.read() as conn:
        chunk = repo.list_chunks(conn, "m-1")[0]
        missed = conn.execute("SELECT COUNT(*) AS n FROM usage_metrics WHERE metric = 'vad_false_negative'").fetchone()["n"]
        assert repo.get_meeting(conn, "m-1").status == "completed"
        assert bool(repo.list_segments(conn, "m-1", merged_version=1)) is (ratio == 1.0)
    assert chunk.stt_status == status and chunk.has_voice is False
    assert missed == (1 if ratio == 1.0 else 0)


async def test_sampling_is_decided_by_the_chunk_id(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """サンプリングは Chunk の ID で決める。再試行で結果が変わらず、選ばれる割合は設定に近い。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(1))
    with ctx.db.read() as conn:
        base = repo.list_chunks(conn, "m-1")[0]
    chunks = [base.model_copy(update={"id": f"chunk-{i}"}) for i in range(2000)]
    # Act
    picked = [_sampled_for_stt(c, 0.1) for c in chunks]
    # Assert
    assert picked == [_sampled_for_stt(c, 0.1) for c in chunks]
    assert 140 <= sum(picked) <= 260
    assert not any(_sampled_for_stt(c, 0.0) for c in chunks) and all(_sampled_for_stt(c, 1.0) for c in chunks)


async def test_expired_worker_with_no_segments_does_not_complete_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                       stt_provider: FakeSTTProvider) -> None:
    """無音で segments が空でも、lease を失った旧ワーカーは Chunk を完了にしない（基本設計 §9.3）。現行の所有者は完了できる。"""
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    stt_provider.script = lambda _req: []
    async with ctx.db.write() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        assert chunk is not None
        repo.insert_job(conn, "m-1", "transcribe_chunk", chunk_id=chunk.id)
        old = repo.lease_job(conn, "worker-old", ["transcribe_chunk"], now_ms())
        repo.sweep_expired(conn, now_ms() + 10**7)                 # 旧ワーカーの lease を回収
        new = repo.lease_job(conn, "worker-new", ["transcribe_chunk"], now_ms())
    assert old is not None and new is not None and new.attempts == old.attempts + 1

    await handle_transcribe(ctx, old)
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status != "completed"

    await handle_transcribe(ctx, new)
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "completed"


async def test_failed_chunk_blocks_until_excluded(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                  stt_provider: FakeSTTProvider) -> None:
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")     # non-retryable
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        counts = repo.count_chunks_by_stt(conn, "m-1")
    assert m.status == "transcribing" and counts["failed"] == 1 and counts["completed"] == 1
    jobs = (await client.get("/v1/meetings/m-1/jobs")).json()
    assert jobs["counts"]["failed"] == 1
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    assert r.json()["excluded"] == 1
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    tr = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert len(tr["gaps"]) == 1                                # 失敗区間は gap として明示


async def test_retry_failed_job_via_api(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                        stt_provider: FakeSTTProvider) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    jobs = (await client.get("/v1/meetings/m-1/jobs")).json()["jobs"]
    failed = [j for j in jobs if j["status"] == "failed"][0]
    assert failed["errorClass"] == "INVALID_AUDIO"
    assert (await client.post(f"/v1/jobs/{failed['jobId']}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_regenerate_creates_new_version_and_keeps_notes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [{"type": "p", "content": "手動"}]}, headers={"If-Match": "0"})
    assert r.status_code == 200 and r.json()["revision"] == 1
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    await runner.run_until_idle()
    assert (await client.get("/v1/meetings/m-1/summary")).json()["version"] == 2
    assert (await client.get("/v1/meetings/m-1/summary", params={"version": 1})).json()["version"] == 1
    notes = (await client.get("/v1/meetings/m-1/notes")).json()
    assert notes["blocknoteJson"] == [{"type": "p", "content": "手動"}] and notes["revision"] == 1   # Invariant 6
    stale = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": []}, headers={"If-Match": "0"})
    assert stale.status_code == 409

async def _merged_two_chunk_meeting(client: httpx.AsyncClient, runner: JobRunner) -> dict:  # type: ignore[type-arg]
    """2 Chunk の会議を merge・要約まで終え、その transcript（版 1）を返す。"""
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    before = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert before["transcriptVersion"] == 1 and before["segments"] and not before["gaps"]
    return before   # type: ignore[no-any-return]


async def test_transcript_of_a_version_that_is_not_kept_is_rejected(client: httpx.AsyncClient, runner: JobRunner) -> None:
    """読めるのは今の版だけ（merge は残す行の版を新しい版に付け替える）。ほかの版を空の一覧の 200 で返すと、発話の無い会議と区別できない。"""
    async def get(version: int | None = None) -> httpx.Response:
        return await client.get("/v1/meetings/m-1/transcript", params={} if version is None else {"version": version})
    # Arrange / Assert: merge の前（版 0）と、やり直しの途中（今の版は 1 のまま）は、今の版として読める
    await create_meeting(client)
    assert (await get()).status_code == 200 and (await get(0)).json() == (await get()).json()
    before = await _merged_two_chunk_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    assert (await get(1)).json() == before
    # Act: やり直しの merge が版を 2 に進める
    await runner.run_until_idle()
    # Assert: 前の版・まだ無い版は 404。今の版は、明示しても省略と同じ
    for version in (0, 1, 3, -1, 2**70):
        r = await get(version)
        assert (r.status_code, r.json()["code"]) == (404, "NOT_FOUND"), version
    current = await get(2)
    assert current.status_code == 200 and current.json()["segments"] and current.json() == (await get()).json()


async def test_rerun_keeps_published_transcript_until_its_merge_replaces_it(client: httpx.AsyncClient, ctx: AppContext,
                                                                           runner: JobRunner) -> None:
    """手動 STT は公開中の segments を消さない。やり直しの結果は merge が版を上げるときに入れ替える（§12 request_rerun_stt）。"""
    # Arrange
    before = await _merged_two_chunk_meeting(client, runner)
    old_texts = [s["text"] for s in before["segments"]]
    assert all(not t.startswith("base-") for t in old_texts)
    # Act 1: 別のモデルで再実行を受け付ける（まだジョブは走らせない）
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})
    assert r.status_code == 202
    # Assert 1: やり直しの間も、前の版の行を欠かさずに返す
    during = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert during["transcriptVersion"] == 1 and [s["text"] for s in during["segments"]] == old_texts
    assert during["gaps"] == []
    # Act 2: やり直しを最後まで走らせる
    await runner.run_until_idle()
    # Assert 2: 版 2 は新しいモデルの結果だけで、前の行と混ざらない（置き場も空になる）
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        staged = conn.execute("SELECT COUNT(*) AS n FROM staged_segments").fetchone()["n"]
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert after["transcriptVersion"] == 2 and after["segments"]
    assert all(s["text"].startswith("base-") for s in after["segments"])
    assert all(t.startswith("base-") for t in all_texts)
    assert staged == 0 and marks == 0


async def test_rerun_keeps_previous_rows_of_chunk_whose_stt_failed_and_was_excluded(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    runner: JobRunner,
                                                                                    stt_provider: FakeSTTProvider) -> None:
    """やり直しの STT に失敗して除外した Chunk は、前の行を残して merge し、gap にしない（§18 render_lines）。"""
    # Arrange
    before = await _merged_two_chunk_meeting(client, runner)
    old_by_seq: dict[int, list[str]] = {}
    for s in before["segments"]:
        old_by_seq.setdefault(s["chunkSequenceNo"], []).append(s["text"])
    stt_provider.fail_first = InvalidAudioError("corrupt")     # 再試行しない失敗。最初に走る 1 Chunk だけ
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        failed = [c for c in repo.list_chunks(conn, "m-1") if c.stt_status == "failed"]
    assert len(failed) == 1
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert: 失敗した Chunk は前のモデルの行のまま、もう 1 つは新しいモデルの行になり、gap は出ない
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    by_seq: dict[int, list[str]] = {}
    for s in after["segments"]:
        by_seq.setdefault(s["chunkSequenceNo"], []).append(s["text"])
    kept_seq = failed[0].sequence_no
    assert after["transcriptVersion"] == 2 and after["gaps"] == []
    assert len(old_by_seq[kept_seq]) > 1 and by_seq[kept_seq] == old_by_seq[kept_seq]
    assert all(t.startswith("base-") for t in by_seq[1 - kept_seq])


async def test_rerun_drops_previous_rows_of_chunk_that_vad_now_finds_silent(client: httpx.AsyncClient, ctx: AppContext,
                                                                            runner: JobRunner) -> None:
    """やり直しの VAD が無音にした Chunk の前の行は、merge で消える（空の入れ替え。§12 on_vad_completed）。"""
    # Arrange
    await _merged_two_chunk_meeting(client, runner)
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # やり直しの VAD はすべて無音と判定する
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner.run_until_idle()
    # Assert: 前の行は残らず、版 2 は空になる（無音の Chunk は gap ではない）
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        remaining = repo.list_segments(conn, "m-1")
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert after["transcriptVersion"] == 2 and after["segments"] == [] and after["gaps"] == []
    assert remaining == [] and marks == 0


async def test_rerun_before_merge_drops_unmerged_rows_of_chunk_that_vad_now_finds_silent(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """merge 前に再実行すると、どの版にも載っていない前の行は捨て、やり直しの VAD が無音にした Chunk の行を公開しない（§12 request_rerun_stt）。"""
    # Arrange: 1 Chunk は completed（merge を通っていない行）、もう 1 Chunk は failed で merge が止まった会議
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        unmerged = repo.list_segments(conn, "m-1")
    assert unmerged and all(s.merge_reason is None for s in unmerged)
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # やり直しの VAD はすべて無音と判定する
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner.run_until_idle()
    # Assert: 版 1 は空で、前の行は残らない
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        remaining = repo.list_segments(conn, "m-1")
    assert after["transcriptVersion"] == 1 and after["segments"] == [] and after["gaps"] == []
    assert remaining == []


async def test_summary_regeneration_waits_for_an_unfinished_rerun(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """STT の再実行の途中で受け付けた要約の再生成は、再実行の merge が終わるまで始めない。始めると、やり直しが残っているのに会議が completed になり、
    先に終わった要約の行が一意制約で残って、新しい版の要約も作られない（§8 lease_job）。"""
    # Arrange: 再実行を受け付けたが、VAD はまだ走れない
    await _merged_two_chunk_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = ?", (now_ms() + 3_600_000,))
    # Act 1
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    await runner.run_until_idle()
    # Assert 1: 再実行中のまま。前の版の transcript と要約は読める
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "transcribing"
    assert (await client.get("/v1/meetings/m-1/transcript")).json()["transcriptVersion"] == 1
    assert (await client.get("/v1/meetings/m-1/summary")).json()["version"] == 1
    # Act 2: やり直しを最後まで走らせる
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    # Assert 2: 要約は、新しい版の transcript から 1 回だけ作る
    latest = (await client.get("/v1/meetings/m-1/summary")).json()
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "completed"
    assert latest["version"] == 2 and latest["summary"]["transcriptVersion"] == 2
