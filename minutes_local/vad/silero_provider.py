# minutes_local/vad/silero_provider.py
"""Silero VAD（ONNX）。基本設計 §13.1。CPU で実行し、モデル未配置なら呼び出し側が skipped 扱いにする。"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from .provider import VADProvider, VADResult

WINDOW = 512          # Silero v5 の 16kHz 窓
CONTEXT = 64
WINDOW_MS = WINDOW * 1000 / 16000


def voiced_windows(probs: list[float], threshold: float, min_speech_ms: int) -> int:
    """threshold 以上が min_speech_ms 以上続いた区間の、窓の数の合計（基本設計 §13.1）。

    区間が min_speech_ms に届いたら、届くまでの窓も含めて全部数える。届いた後の窓だけを数えると、512ms の発話が 320ms になり、
    min_voiced_ms（500ms）に届かず無音と判定される。要る窓の数は切り上げる（切り捨てると、224ms の区間が 250ms 以上とみなされる）
    """
    min_run = max(1, math.ceil(min_speech_ms / WINDOW_MS))
    total = run = 0
    for p in probs:
        run = run + 1 if p >= threshold else 0
        if run == min_run:
            total += min_run
        elif run > min_run:
            total += 1
    return total


class SileroVADProvider(VADProvider):
    def __init__(self, model_path: Path, threshold: float = 0.5, min_speech_ms: int = 250, min_voiced_ms: int = 500) -> None:
        import onnxruntime as ort  # type: ignore[import-not-found]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        self._sess: Any = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.threshold = threshold
        self.min_speech_ms = min_speech_ms
        self.min_voiced_ms = min_voiced_ms

    def detect(self, pcm: bytes) -> VADResult:
        import numpy as np  # type: ignore[import-not-found]
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, CONTEXT), dtype=np.float32)
        sr = np.array(16000, dtype=np.int64)
        probs: list[float] = []
        for start in range(0, len(audio) - WINDOW + 1, WINDOW):
            frame = audio[start:start + WINDOW][None, :]
            x = np.concatenate([context, frame], axis=1)
            out, state = self._sess.run(None, {"input": x, "state": state, "sr": sr})
            context = frame[:, -CONTEXT:]
            probs.append(float(out[0][0]))
        voiced = voiced_windows(probs, self.threshold, self.min_speech_ms)
        ratio = voiced / len(probs) if probs else 0.0
        return VADResult(voiced * WINDOW_MS >= self.min_voiced_ms, round(ratio, 4))
