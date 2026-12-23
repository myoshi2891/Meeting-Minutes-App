# minutes_local/vad/silero_provider.py
"""Silero VAD（ONNX）。基本設計 §13.1。CPU で実行し、モデル未配置なら呼び出し側が skipped 扱いにする。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .provider import VADProvider, VADResult

WINDOW = 512          # Silero v5 の 16kHz 窓
CONTEXT = 64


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
        window_ms = WINDOW * 1000 / 16000
        min_run = max(1, int(self.min_speech_ms / window_ms))
        voiced_windows = 0
        run = 0
        for p in probs:
            if p >= self.threshold:
                run += 1
                if run >= min_run:
                    voiced_windows += 1
            else:
                run = 0
        ratio = voiced_windows / len(probs) if probs else 0.0
        return VADResult(voiced_windows * window_ms >= self.min_voiced_ms, round(ratio, 4))
