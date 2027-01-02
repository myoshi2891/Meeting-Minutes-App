# minutes_local/stt/fake_provider.py
"""テスト用 STT。決定的で、PCM のエネルギーに基づいて 5 秒ごとのセグメントを返す。"""
from __future__ import annotations

import struct
from collections.abc import Callable

from ..jobs.retry import JobError
from .provider import STTProvider, STTRequest, STTResult, STTSegment

SegmentScript = Callable[[STTRequest], list[STTSegment]]


def rms_of(pcm: bytes, start: int, end: int) -> float:
    n = (end - start) // 2
    if n <= 0:
        return 0.0
    samples = struct.unpack_from(f"<{n}h", pcm, start)
    return (sum(s * s for s in samples) / n) ** 0.5 / 32768.0


class FakeSTTProvider(STTProvider):
    def __init__(self, script: SegmentScript | None = None, fail_first: JobError | None = None,
                 segment_s: float = 5.0) -> None:
        self.script = script
        self.fail_first = fail_first
        self.segment_s = segment_s
        self.calls: list[STTRequest] = []

    def transcribe(self, req: STTRequest) -> STTResult:
        self.calls.append(req)
        if self.fail_first is not None:
            err, self.fail_first = self.fail_first, None
            raise err
        if self.script is not None:
            segs = self.script(req)
        else:
            segs = self._energy_segments(req)
        return STTResult(segments=tuple(segs), language=req.language or "ja", model_name=req.model_name)

    def _energy_segments(self, req: STTRequest) -> list[STTSegment]:
        step = int(self.segment_s * 16000) * 2
        out: list[STTSegment] = []
        for i, start in enumerate(range(0, len(req.pcm), step)):
            end = min(start + step, len(req.pcm))
            if rms_of(req.pcm, start, end) < 0.01:
                continue
            out.append(STTSegment(start / 32000, end / 32000, f"{req.model_name}-seg{i}", -0.2, 0.05))
        return out


def probe_in_worker(req: STTRequest) -> STTResult:
    """PoolExecutor のテスト用のワーカー関数（§23.8.2）。model_name で挙動を選ぶ。

    spawn したプロセスが import できるよう、テストファイルではなくパッケージ内のトップレベルに置く。
    """
    import os
    import time
    if req.model_name == "hang":
        time.sleep(60)          # 固まった推論
    if req.model_name == "slow":
        time.sleep(3)           # 無事に終わるが、並行した要求の失敗より後まで走る
    if req.model_name == "die":
        os._exit(1)             # OS に殺された・ネイティブ層で落ちた
    if req.model_name == "fail":
        raise RuntimeError("inference failed")      # ワーカーは落ちずに、この要求だけが失敗する
    return STTResult(segments=(), language=None, model_name=req.model_name)
