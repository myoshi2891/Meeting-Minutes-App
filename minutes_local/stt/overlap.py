# minutes_local/stt/overlap.py
"""Overlap 連結と時刻補正。純関数。"""
from __future__ import annotations

from dataclasses import dataclass

from .provider import STTSegment

BYTES_PER_MS = 32  # 16kHz × 2 bytes / 1000


@dataclass(frozen=True)
class AbsoluteSegment:
    start_ms: int
    end_ms: int
    text: str
    avg_logprob: float
    no_speech_prob: float


def build_input(prev_pcm: bytes | None, cur_pcm: bytes, overlap_ms: int) -> tuple[bytes, int]:
    """(STT 入力 PCM, 先頭に付いた Overlap の長さ ms)。前 Chunk が短ければあるだけ付ける。1ms 未満の端数は付けない（返す長さと付けた長さをそろえる）。"""
    if prev_pcm is None or overlap_ms <= 0:
        return cur_pcm, 0
    tail_bytes = min(len(prev_pcm), overlap_ms * BYTES_PER_MS)
    tail_bytes -= tail_bytes % BYTES_PER_MS
    return prev_pcm[len(prev_pcm) - tail_bytes:] + cur_pcm, tail_bytes // BYTES_PER_MS


def to_absolute(segments: tuple[STTSegment, ...] | list[STTSegment], chunk_start_ms: int,
                prefix_ms: int) -> list[AbsoluteSegment]:
    """prefix_ms に完全に収まるセグメントは捨て、残りを Session Clock 上の絶対 ms に変換する。"""
    out: list[AbsoluteSegment] = []
    for s in segments:
        start_ms = int(round(s.start_s * 1000))
        end_ms = int(round(s.end_s * 1000))
        if end_ms <= prefix_ms:
            continue  # 前 Chunk が担当済み（基本設計 §10.3）
        out.append(AbsoluteSegment(
            start_ms=chunk_start_ms - prefix_ms + start_ms,
            end_ms=chunk_start_ms - prefix_ms + end_ms,
            text=s.text, avg_logprob=s.avg_logprob, no_speech_prob=s.no_speech_prob,
        ))
    return out
