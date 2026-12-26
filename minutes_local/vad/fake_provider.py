# minutes_local/vad/fake_provider.py
"""テスト用 VAD。10ms フレームの RMS がしきい値以上なら音声とみなす（決定的）。"""
from __future__ import annotations

import struct

from .provider import VADProvider, VADResult

FRAME_BYTES = 320  # 10ms @ 16kHz PCM16


class FakeVADProvider(VADProvider):
    def __init__(self, rms_threshold: float = 0.01, min_voiced_ms: int = 500) -> None:
        self.rms_threshold = rms_threshold
        self.min_voiced_ms = min_voiced_ms

    def detect(self, pcm: bytes) -> VADResult:
        frames = len(pcm) // FRAME_BYTES
        if frames == 0:
            return VADResult(False, 0.0)
        voiced = 0
        for i in range(frames):
            samples = struct.unpack_from("<160h", pcm, i * FRAME_BYTES)
            rms = (sum(s * s for s in samples) / 160) ** 0.5 / 32768.0
            if rms >= self.rms_threshold:
                voiced += 1
        ratio = voiced / frames
        return VADResult(voiced * 10 >= self.min_voiced_ms, round(ratio, 4))
