# tests/test_overlap_and_merge.py
from __future__ import annotations

import httpx
import pytest

from minutes_local.config import Thresholds
from minutes_local.db import repo
from minutes_local.db.models import Segment
from minutes_local.jobs.context import AppContext
from minutes_local.merge.dedupe import Candidate, decide_pair, similarity
from minutes_local.merge.merger import resolve_source, run_merge
from minutes_local.merge.normalize import normalize, normalize_words
from minutes_local.stt.overlap import build_input, to_absolute
from minutes_local.stt.provider import STTSegment
from tests.conftest import create_meeting, put_chunk, sine_pcm


def test_build_input_prepends_tail_and_reports_prefix() -> None:
    prev = bytes(range(256)) * 400       # 102,400 bytes = 3,200 ms
    cur = b"\x01\x00" * 16000
    joined, prefix_ms = build_input(prev, cur, 3000)
    assert prefix_ms == 3000 and len(joined) == 3000 * 32 + len(cur)
    assert joined[:3000 * 32] == prev[-3000 * 32:]
    short_prev = b"\x00\x00" * 8000      # 500 ms
    joined, prefix_ms = build_input(short_prev, cur, 3000)
    assert prefix_ms == 500
    assert build_input(None, cur, 3000) == (cur, 0)


def test_build_input_prefix_is_a_whole_number_of_milliseconds() -> None:
    """付けた Overlap の長さと、返す ms が一致する。前 Chunk の端数（1ms 未満のサンプル）を付けると、切り捨てた分だけ時刻がずれる。"""
    # Arrange: 前 Chunk は 500ms と 15 サンプル（1ms = 16 サンプル）
    prev = b"\x00\x00" * 15 + b"\x02\x00" * 8000
    cur = b"\x01\x00" * 16000
    # Act
    joined, prefix_ms = build_input(prev, cur, 3000)
    # Assert: 端数は先頭（古い側）から落とし、今の Chunk に接する末尾を残す
    assert prefix_ms == 500 and joined == b"\x02\x00" * 8000 + cur
    assert build_input(b"\x00\x00" * 15, cur, 3000) == (cur, 0)      # 1ms に満たなければ付けない


def test_to_absolute_drops_prefix_only_segments_and_shifts() -> None:
    segs = [STTSegment(0.5, 2.5, "前 Chunk 担当", -0.1, 0.0),
            STTSegment(2.0, 4.0, "境界跨ぎ", -0.1, 0.0),
            STTSegment(5.0, 7.0, "本体", -0.1, 0.0)]
    out = to_absolute(segs, chunk_start_ms=30000, prefix_ms=3000)
    assert [s.text for s in out] == ["境界跨ぎ", "本体"]
    assert out[0].start_ms == 29000 and out[0].end_ms == 31000
    assert out[1].start_ms == 32000


def test_to_absolute_uses_actual_prefix_and_keeps_opening_segments_without_overlap() -> None:
    """捨てる範囲とずらす幅は実際に付けた長さ（prefix_ms）。Overlap を付けなかった（0）ときは冒頭のセグメントを捨てず、ずらさない。"""
    # Arrange: 冒頭 0.4 秒で終わるセグメントと、その後のセグメント
    segs = [STTSegment(0.0, 0.4, "冒頭", -0.1, 0.0), STTSegment(0.4, 2.0, "続き", -0.1, 0.0)]
    # Act
    short = to_absolute(segs, chunk_start_ms=30000, prefix_ms=500)
    none = to_absolute(segs, chunk_start_ms=30000, prefix_ms=0)
    # Assert: 前 Chunk が短く 500 ms だけ付けたときは、その中に収まる「冒頭」だけを捨て、500 ms ずらす
    assert [(s.text, s.start_ms, s.end_ms) for s in short] == [("続き", 29900, 31500)]
    # Assert: 付けなかったときは捨てず、Chunk の開始からの時刻のまま
    assert [(s.text, s.start_ms, s.end_ms) for s in none] == [("冒頭", 30000, 30400), ("続き", 30400, 32000)]


def test_normalize_and_similarity() -> None:
    assert normalize("仕様について、確認します。") == normalize("仕様について確認します")
    assert normalize("ＡＢＣ 123") == "abc123"
    assert normalize_words("The quick, brown fox.") == ("the", "quick", "brown", "fox")
    assert _sim("仕様について確認します", "仕様について確認しました") > 0.8
    assert _sim("the quick brown fox", "the quick brown dog") == 0.75
    assert _sim("全く別の話", "予算の見直し") < 0.5


def test_similarity_treats_empty_normalized_text_as_different() -> None:
    """正規化で全部落ちた発話同士を「完全一致」にしない（基本設計 §11.3）。

    記号やフィラーだけの発話は normalize 後に空になる。これを 1.0 にすると必ず重複判定され、
    片方が削除される。除算（max(len_a, len_b) == 0）も起きない。
    """
    assert normalize("……") == ""
    assert _sim("……", "……") == 0.0
    assert _sim("……", "予算の見直し") == 0.0
    assert _sim("予算の見直し", "……") == 0.0


def test_empty_candidates_are_kept_both() -> None:
    a = _cand("a", "c1", 0, 2000, "……")
    b = _cand("b", "c2", 1000, 3000, "〜〜")
    assert decide_pair(a, b, overlap_ratio=0.5, text_similarity=0.8,
                       containment_min=0.3, containment_max=0.95) == "keep_both"


def _cand(i: str, chunk: str, s: int, e: int, text: str, conf: float = 0.5) -> Candidate:
    return Candidate(i, chunk, s, e, normalize(text), normalize_words(text), conf)


def _sim(a: str, b: str) -> float:
    return similarity(_cand("a", "c0", 0, 1000, a), _cand("b", "c1", 0, 1000, b))


def test_decide_pair_rules() -> None:
    th = dict(overlap_ratio=0.5, text_similarity=0.8, containment_min=0.3, containment_max=0.95)
    a = _cand("a", "c0", 28000, 30000, "来週までに対応します")
    b = _cand("b", "c1", 28100, 30100, "来週までに対応します。")
    assert decide_pair(a, b, **th) == "keep_a"                                   # ほぼ同一 → 先行側
    b_hi = _cand("b", "c1", 28100, 30100, "来週までに対応します", conf=0.9)
    assert decide_pair(a, b_hi, **th) == "keep_b"                                # confidence が高い方
    part = _cand("a", "c0", 28000, 30000, "来週までに")
    full = _cand("b", "c1", 27500, 31000, "来週までに対応します")
    assert decide_pair(part, full, **th) == "keep_b"                             # 部分重複 → 長い方
    other = _cand("b", "c1", 28100, 30100, "予算は据え置きです")
    assert decide_pair(a, other, **th) == "keep_both"                            # 別発話
    far = _cand("b", "c1", 31000, 33000, "来週までに対応します")
    assert decide_pair(a, far, **th) == "keep_both"                              # 時間が重ならない
    same_chunk = _cand("b", "c0", 28100, 30100, "来週までに対応します")
    assert decide_pair(a, same_chunk, **th) == "keep_both"


def _seg(i: str, chunk: str, s: int, e: int, text: str, conf: float = 0.5) -> Segment:
    return Segment(id=i, meeting_id="m", chunk_id=chunk, source="mic", segment_index=0, start_ms=s, end_ms=e,
                   text=text, normalized_text=normalize(text), confidence=conf, created_at=0)


def test_resolve_source_is_deterministic_and_marks_dups() -> None:
    th = Thresholds()
    segs = [
        _seg("s1", "c0", 0, 5000, "はじめに"),
        _seg("s2", "c0", 27000, 30500, "来週までに対応"),
        _seg("s3", "c1", 27200, 31000, "来週までに対応します"),      # s2 を包含 → s2 が dup
        _seg("s4", "c1", 31000, 36000, "次の議題です"),
        _seg("s5", "c1", 57000, 60000, "以上です"),
        _seg("s6", "c2", 57100, 60100, "以上です。"),                 # ほぼ同一 → 後続が dup
    ]
    r1 = resolve_source(segs, th)
    r2 = resolve_source(list(reversed(segs)), th)
    assert r1 == r2
    assert r1["s2"] == "dup_of:s3" and r1["s3"] == "kept"
    assert r1["s6"] == "dup_of:s5" and r1["s5"] == "kept"
    assert r1["s1"] == "kept" and r1["s4"] == "kept"


@pytest.mark.parametrize("separate_start_ms", [27100, 26900], ids=["starts-after", "starts-before"])
def test_rows_dropped_for_a_replaced_row_are_reconsidered(separate_start_ms: int) -> None:
    """重複として残した行（a）が、後で別の行（c）に置き換わったら、a の重複として外した行（x）を見直す。x と c は同じ Chunk の別の発話なので、
    x を外したままにすると、どの行にも残らない。x が a より先に始まる（x の番で a に負けた）ときも同じ。"""
    # Arrange: 前の Chunk の a は、後の Chunk の x（a の前半）と c（言い直した全文。確信度が高い）の両方に重なる
    th = Thresholds()
    segs = [_seg("a", "c0", 27000, 31000, "来週までに仕様書を更新して共有します", 0.6),
            _seg("x", "c1", separate_start_ms, 28500, "来週までに仕様書", 0.5),
            _seg("c", "c1", 28500, 31500, "来週までに仕様書を更新して共有します", 0.9)]
    # Act / Assert
    expected = {"a": "dup_of:c", "x": "kept", "c": "kept"}
    assert resolve_source(segs, th) == expected
    assert resolve_source(list(reversed(segs)), th) == expected


def test_reconsidered_row_stays_dropped_when_another_kept_row_covers_it() -> None:
    """見直した行が、残っている別の行の重複なら外したままにする（指すのは残っている行）。どちらも残さない・どちらも外す、にはしない。"""
    # Arrange: x と y は同じ発話（続いた 2 つの Chunk）。どちらも a の重複として外れ、a は c に置き換わる
    th = Thresholds()
    segs = [_seg("a", "c1", 27000, 31000, "来週までに仕様書を更新して共有します", 0.6),
            _seg("x", "c0", 27100, 28500, "来週までに仕様書", 0.5),
            _seg("y", "c2", 27200, 28500, "来週までに仕様書", 0.5),
            _seg("c", "c0", 28500, 31500, "来週までに仕様書を更新して共有します", 0.9)]
    # Act
    result = resolve_source(segs, th)
    # Assert
    assert (result["a"], result["c"]) == ("dup_of:c", "kept")
    assert sorted((result["x"], result["y"])) in (["dup_of:y", "kept"], ["dup_of:x", "kept"])
    assert result["x"] != "dup_of:x" and result["y"] != "dup_of:y"


async def test_separate_utterance_survives_the_merge_when_its_cover_is_replaced(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """上の見直しは、続いた Chunk の境界だけを比べる本番の経路（run_merge）でも効く。外れた行はどの版にも載らず、transcript から発話が消える。"""
    # Arrange
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, end_offset_ms=second.start_offset_ms)      # 続いた Chunk
        for index, (sid, chunk, start, end, text, conf) in enumerate((
                ("a", first, 27000, 31000, "来週までに仕様書を更新して共有します", 0.6), ("x", second, 27100, 28500, "来週までに仕様書", 0.5),
                ("c", second, 28500, 31500, "来週までに仕様書を更新して共有します", 0.9))):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',?,?,?,?,?,0)", (sid, chunk.id, index, start, end, text, conf))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == ["x", "c"]


def test_english_overlap_is_deduplicated_by_words() -> None:
    """英語の重複は単語単位の類似度で見つける。保存する normalized_text には空白が無く、それを分けると全文が 1 語になって、1 語違うだけで 0 になる。"""
    # Arrange: normalized_text は本番と同じ normalize の結果。8 語のうち 1 語だけ違う組と、別の発話の組
    th = Thresholds()
    same = [_seg("a", "c0", 27000, 30000, "We should ship the new release on Friday."),
            _seg("b", "c1", 27100, 30100, "we should ship this new release on Friday")]
    different = [_seg("a", "c0", 27000, 30000, "We should ship the new release on Friday."),
                 _seg("b", "c1", 27100, 30100, "Please review the budget before the next meeting")]
    # Act / Assert
    assert resolve_source(same, th) == {"a": "kept", "b": "dup_of:a"}
    assert resolve_source(different, th) == {"a": "kept", "b": "kept"}


async def test_only_adjacent_chunks_are_deduplicated(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """重複を解決するのは連番が隣り合う Chunk の間だけ（基本設計 §11）。Overlap は直前の Chunk からしか付けないので、離れた Chunk の行は
    時刻と文面が重なっても別の発話。"""
    # Arrange: 連番 0・1・2 に同じ文面の行を置く。0 と 2 は時刻が重なり、1 はどちらとも重ならない
    await create_meeting(client)
    for seq in range(3):
        await put_chunk(client, "m-1", seq, sine_pcm(1))

    async def merged(starts: dict[int, int]) -> list[str]:
        async with ctx.db.write() as conn:
            conn.execute("DELETE FROM transcript_segments")
            chunks = repo.list_chunks(conn, "m-1")
            for c in chunks:      # 30 秒の続いた Chunk
                repo.update_chunk(conn, c.id, end_offset_ms=c.start_offset_ms + 30000)
            for seq, start in starts.items():
                conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                             "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',0.5,0)", (f"s{seq}", chunks[seq].id, start, start + 3000))
            version = run_merge(conn, "m-1", ctx.settings.thresholds).transcript_version
            return [s.id for s in repo.list_segments(conn, "m-1", merged_version=version)]
    # Act / Assert
    assert await merged({0: 27000, 1: 90000, 2: 27200}) == ["s0", "s2", "s1"]
    assert await merged({0: 27000, 1: 27200, 2: 90000}) == ["s0", "s2"]             # 隣り合う組は従来どおり


@pytest.mark.parametrize(("later_confidence", "kept"), [(0.5, "from-chunk-0"), (0.9, "from-chunk-1")])
async def test_equal_confidence_keeps_the_preceding_chunk_even_if_it_starts_later(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  later_confidence: float, kept: str) -> None:
    """同点なら先行 Chunk を残す（基本設計 §11.3）。境界の時刻は揺れるので、後の Chunk の行が先に始まることがある。開始時刻の順では決めない。"""
    # Arrange: 後の Chunk（連番 1）の行の方が 200ms 早く始まる
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, end_offset_ms=second.start_offset_ms)      # 続いた Chunk
        for chunk, sid, start, conf in ((first, "from-chunk-0", 27200, 0.5), (second, "from-chunk-1", 27000, later_confidence)):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',?,0)", (sid, chunk.id, start, start + 3000, conf))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert: 確信度が違えば、従来どおり高い方
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == [kept]


@pytest.mark.parametrize(("second_start_ms", "rows", "kept"), [
    # 続いた Chunk の境界（30 秒）の重複は、境界をまたぐ長い行も含めて従来どおり 1 つにする
    (30000, ((28000, 30000), (28100, 30100)), ["s1"]),
    (30000, ((18000, 30000), (27000, 31000)), ["s1"]),
    # 続いていない Chunk には Overlap を付けない（handle_transcribe）。時刻が重なっていても別の発話
    (29000, ((28000, 30000), (28100, 30100)), ["s1", "s2"]),
    (31000, ((28000, 30000), (28100, 30100)), ["s1", "s2"]),
    # 続いていても、境界から離れた行は Overlap の音声ではない（STT の時刻が Chunk の外まで伸びたとき）
    (30000, ((36000, 40000), (36500, 40000)), ["s1", "s2"]),
    (30000, ((20000, 24000), (20500, 24000)), ["s1", "s2"]),
], ids=["contiguous", "long-segment", "overlapping-chunks", "gap", "after-the-window", "before-the-window"])
async def test_only_rows_near_a_contiguous_boundary_are_deduplicated(client: httpx.AsyncClient, ctx: AppContext, second_start_ms: int,
                                                                     rows: tuple[tuple[int, int], tuple[int, int]], kept: list[str]) -> None:
    """重複を解決するのは、続いた Chunk の境界の前後（merge_window_ms）に両方の行が掛かる組だけ（基本設計 §11.3）。"""
    # Arrange: 0〜30 秒の Chunk と、second_start_ms から始まる Chunk に、同じ文面の行を 1 つずつ置く
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, start_offset_ms=0, end_offset_ms=30000)
        repo.update_chunk(conn, second.id, start_offset_ms=second_start_ms, end_offset_ms=second_start_ms + 30000)
        for sid, chunk, (start, end) in zip(("s1", "s2"), (first, second), rows, strict=True):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',0.5,0)", (sid, chunk.id, start, end))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == kept
