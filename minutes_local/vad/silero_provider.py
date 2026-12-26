# minutes_local/vad/silero_provider.py
"""Silero VAD（ONNX）。基本設計 §13.1。CPU で実行し、モデル未配置なら呼び出し側が skipped 扱いにする。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .provider import VADProvider, VADResult

WINDOW = 512          # Silero v5 の 16kHz 窓
CONTEXT = 64
WINDOW_MS = WINDOW * 1000 / 16000


def voiced_windows(probs: list[float], threshold: float, min_speech_ms: int, last: float = 1.0) -> float:
    """threshold 以上が min_speech_ms 以上続いた区間の、窓の数の合計（基本設計 §13.1）。last は最後の窓のうち音声が占める割合（0 で埋めた分を除く）。

    区間が min_speech_ms に届いたら、届くまでの窓も含めて全部数える。届いた後の窓だけを数えると、512ms の発話が 320ms になり、
    min_voiced_ms（500ms）に届かず無音と判定される。届いたかは長さで比べる（窓の数で比べると、短い最後の窓を含む 240ms の区間が 256ms とみなされる）
    """
    runs = [0.0]        # 続いた区間ごとの長さ（窓の数）
    for i, p in enumerate(probs):
        if p >= threshold:
            runs[-1] += last if i == len(probs) - 1 else 1.0
        else:
            runs.append(0.0)
    return sum((r for r in runs if r * WINDOW_MS >= min_speech_ms), 0.0)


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
        for start in range(0, len(audio), WINDOW):
            frame = audio[start:start + WINDOW]
            frame = np.pad(frame, (0, WINDOW - len(frame)))[None, :]   # 最後の短い窓は 0 で埋める。捨てると、500ms の発話が 480ms になる
            x = np.concatenate([context, frame], axis=1)
            out, state = self._sess.run(None, {"input": x, "state": state, "sr": sr})
            context = frame[:, -CONTEXT:]
            probs.append(float(out[0][0]))
        voiced = voiced_windows(probs, self.threshold, self.min_speech_ms, last=(len(audio) % WINDOW or WINDOW) / WINDOW)   # 埋めた分は数えない
        ratio = voiced * WINDOW / len(audio) if probs else 0.0
        return VADResult(voiced * WINDOW_MS >= self.min_voiced_ms, round(ratio, 4))
