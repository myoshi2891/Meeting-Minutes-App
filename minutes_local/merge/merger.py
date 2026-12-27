# minutes_local/merge/merger.py
"""同一 source 内の隣接 Chunk 境界で重複を解決し、merged_version を更新する。決定的・冪等。基本設計 §11。"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from ..config import Thresholds
from ..db import repo
from ..db.models import AudioChunk, Segment
from .dedupe import Candidate, Decision, decide_pair
from .normalize import normalize, normalize_words, segment_refs


@dataclass(frozen=True)
class MergeReport:
    transcript_version: int
    kept: int
    dropped: int


def _candidates(segments: list[Segment], chunks: Mapping[str, AudioChunk]) -> list[Candidate]:
    return [
        Candidate(s.id, s.chunk_id, s.start_ms, s.end_ms, s.normalized_text or normalize(s.text), normalize_words(s.text), s.confidence or 0.0,
                  chunks[s.chunk_id].sequence_no if s.chunk_id in chunks else 0)
        for s in segments
    ]


def _near_shared_boundary(a: Candidate, b: Candidate, chunks: Mapping[str, AudioChunk], window_ms: int) -> bool:
    """2 つの行が、続いた Chunk の境界の前後 window_ms に両方とも掛かるか（基本設計 §11.3）。

    同じ音声が 2 度文字起こしされるのは、Overlap を付けた境界だけ。付けるのは、連番が隣り合い、前の Chunk の終わりが次の Chunk の始まりと
    一致するとき（jobs/handlers.py handle_transcribe）。それ以外の行は、時刻と文面が重なっても別の発話
    """
    first, second = sorted((chunks[a.chunk_id], chunks[b.chunk_id]), key=lambda c: c.sequence_no)
    if second.sequence_no - first.sequence_no != 1 or first.end_offset_ms != second.start_offset_ms:
        return False
    boundary = second.start_offset_ms
    return all(s.start_ms <= boundary + window_ms and s.end_ms >= boundary - window_ms for s in (a, b))


def resolve_source(segments: list[Segment], th: Thresholds, chunks: Mapping[str, AudioChunk] | None = None) -> dict[str, str]:
    """1 source 分。戻り値は segment_id → merge_reason（'kept' または 'dup_of:<id>'）。
    chunks は chunk_id → Chunk。重複とみなすのを続いた Chunk の境界の近くだけにするのと、確信度が同点のとき先行 Chunk を残すのに使う
    （渡さなければ、どの Chunk の間も比べ、先に始まる側を残す）。"""
    cands = sorted(_candidates(segments, chunks or {}), key=lambda c: (c.start_ms, c.end_ms, c.id))
    reason: dict[str, str] = {c.id: "kept" for c in cands}
    dropped: list[tuple[Candidate, Candidate]] = []      # 外した順の（外した行, 代わりに残した行）

    def decide(a: Candidate, b: Candidate) -> Decision:
        if chunks is not None and not _near_shared_boundary(a, b, chunks, th.merge_window_ms):
            return "keep_both"
        return decide_pair(a, b, overlap_ratio=th.merge_time_overlap_ratio, text_similarity=th.merge_text_similarity,
                           containment_min=th.merge_containment_min_ratio, containment_max=th.merge_containment_max_ratio)

    for i, a in enumerate(cands):
        if reason[a.id] != "kept":
            continue
        for j in range(i + 1, len(cands)):      # 残りを複製しない（書き込みトランザクションの中で走る。窓の外に出たら抜ける）
            b = cands[j]
            if b.start_ms > a.end_ms + th.merge_window_ms:
                break
            if reason[b.id] != "kept":
                continue
            d = decide(a, b)
            if d == "keep_a":
                reason[b.id] = f"dup_of:{a.id}"
                dropped.append((b, a))
            elif d == "keep_b":
                reason[a.id] = f"dup_of:{b.id}"
                dropped.append((a, b))
                break
    # 代わりに残した行が、後で別の行に置き換わっていれば、外した行を見直す。置き換えた行の重複とは限らない（同じ Chunk の別の発話など）ので、
    # 外したままにすると、その発話がどの行にも残らない。残っている行のどれかの重複なら外したまま（指す先だけを変える）、どれとも重複しなければ残す。
    # 後に外した行から見る（代わりの行が見直しで戻れば、その重複は外したままでよい）。残した行はもう外さないので、1 回で終わる
    for lost, winner in reversed(dropped):
        if reason[winner.id] == "kept":
            continue
        cover = next((k for k in cands if reason[k.id] == "kept" and decide(lost, k) != "keep_both"), None)
        reason[lost.id] = "kept" if cover is None else f"dup_of:{cover.id}"
    return reason


def run_merge(conn: sqlite3.Connection, meeting_id: str, th: Thresholds) -> MergeReport:
    meeting = repo.get_meeting(conn, meeting_id)
    if meeting is None:
        raise ValueError(f"meeting not found: {meeting_id}")
    new_version = meeting.transcript_version + 1
    # 撮り直した Chunk の結果を入れ替える。版を上げるのと同じトランザクションなので、失敗すれば公開中の版が残る（§12 handle_transcribe）
    repo.promote_replacements(conn, meeting_id)
    all_segments = repo.list_segments(conn, meeting_id)
    chunks = {c.id: c for c in repo.list_chunks(conn, meeting_id)}
    kept = dropped = 0
    for source in ("mic", "system"):
        segs = [s for s in all_segments if s.source == source]
        for s in segs:
            if s.normalized_text is None:
                conn.execute("UPDATE transcript_segments SET normalized_text = ? WHERE id = ?", (normalize(s.text), s.id))
        reasons = resolve_source(segs, th, chunks)
        for sid, r in reasons.items():
            if r == "kept":
                repo.set_merge_result(conn, sid, new_version, "kept")
                kept += 1
            else:
                repo.set_merge_result(conn, sid, None, r)
                dropped += 1
    repo.update_meeting(conn, meeting_id, transcript_version=new_version)
    return MergeReport(new_version, kept, dropped)


@dataclass(frozen=True)
class TranscriptLine:
    segment_id: str
    source: str
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class Gap:
    source: str
    start_ms: int
    end_ms: int


def render_lines(conn: sqlite3.Connection, meeting_id: str, version: int) -> tuple[list[TranscriptLine], list[Gap]]:
    """確定 transcript を時系列に並べ、stt_status='failed' の Chunk を gap として返す。

    STT の再実行で失敗し、前の行を残した Chunk（§12 request_rerun_stt）は gap にしない。行の有無は版を問わずに見る
    （merge で重複として外れた行だけの Chunk も、文字起こしはできている）。数えるのは merge を通った行（merge_reason が付く）だけ。
    merge を通っていない行はどの版にも載らないので、数えると STT に失敗した Chunk の gap を隠す（Phase 3 の Live の行）。
    """
    segs = repo.list_segments(conn, meeting_id, merged_version=version)
    lines = [TranscriptLine(s.id, s.source, s.start_ms, s.end_ms, s.text) for s in segs]
    with_rows = {s.chunk_id for s in repo.list_segments(conn, meeting_id) if s.merge_reason is not None}
    gaps = [Gap(c.source, c.start_offset_ms, c.end_offset_ms)
            for c in repo.list_chunks(conn, meeting_id) if c.stt_status == "failed" and c.id not in with_rows]
    return lines, gaps


def format_for_llm(lines: list[TranscriptLine], gaps: list[Gap]) -> str:
    """基本設計 §11.5 の行形式。gap は失敗区間として明示する（v4.0 §98）。"""
    refs = segment_refs(ln.segment_id for ln in lines)
    rows: list[tuple[int, str]] = []
    for ln in lines:
        rows.append((ln.start_ms, f"[{_mmss(ln.start_ms)}] [{ln.source}] [seg:{refs[ln.segment_id]}] {ln.text}"))
    for g in gaps:
        rows.append((g.start_ms, f"[{_mmss(g.start_ms)}] [{g.source}] [seg:—] （この区間は文字起こしに失敗しました）"))
    rows.sort(key=lambda r: r[0])
    return "\n".join(r[1] for r in rows)


def _mmss(ms: int) -> str:
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"
