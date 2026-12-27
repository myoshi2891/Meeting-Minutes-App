# minutes_local/stt/faster_whisper_provider.py
"""faster-whisper の実 Provider。import はメソッド内で行い、extras 未導入環境でもモジュール自体は読み込める。"""
from __future__ import annotations

import gc
import time
from pathlib import Path
from typing import Any

from ..jobs.retry import ModelMissingError, OOMError, is_oom_message
from ..storage.model_lock import model_files_lock
from .provider import STTProvider, STTRequest, STTResult, STTSegment


class FasterWhisperProvider(STTProvider):
    def __init__(self) -> None:
        self._models: dict[tuple[str, str, str], Any] = {}

    def _load(self, req: STTRequest) -> tuple[Any, int]:
        key = (req.model_name, req.compute_type, req.device)
        if key in self._models:
            return self._models[key], 0
        # ワーカー 1 プロセスが持つモデルは 1 つ。OOM で 1 段落とした後に前のモデルを握ったままだと、
        # メモリが空かず小さいモデルもロードできない
        self._models.clear()
        gc.collect()
        model_dir = Path(req.models_dir) / "whisper" / req.model_name
        # 確かめてから読み終わるまで、モデルの取り直しの置き換え（models_dir.publish_whisper_model）を待たせる
        with model_files_lock(Path(req.models_dir), req.model_name, exclusive=False):
            if not (model_dir / "model.bin").exists():
                raise ModelMissingError(f"whisper model not installed: {req.model_name}")
            try:
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]
            except ImportError as e:
                raise ModelMissingError(f"faster-whisper not installed: {e}") from e
            started = time.monotonic()
            try:
                # device は選定（hw/tiers.py）が決めた値をそのまま使う。compute_type から推測しない
                model = WhisperModel(str(model_dir), device=req.device, compute_type=req.compute_type)
            except Exception as e:  # noqa: BLE001 - OOM とその他を分類する
                if is_oom_message(str(e)):
                    raise OOMError(str(e)) from e
                raise
            load_ms = int((time.monotonic() - started) * 1000)
        self._models[key] = model
        return model, load_ms

    def transcribe(self, req: STTRequest) -> STTResult:
        model, load_ms = self._load(req)
        import numpy as np  # type: ignore[import-not-found]
        audio = np.frombuffer(req.pcm, dtype=np.int16).astype(np.float32) / 32768.0
        kwargs: dict[str, Any] = {
            "language": req.language,
            "beam_size": req.beam_size,
            "vad_filter": False,                      # VAD は vad_chunk で済ませている
            "condition_on_previous_text": False,      # Chunk 独立性
            "word_timestamps": req.word_timestamps,
            "initial_prompt": req.initial_prompt,
        }
        words_available = req.word_timestamps
        try:
            segments_iter, info = model.transcribe(audio, **kwargs)
            segments = list(segments_iter)
        except Exception as e:  # noqa: BLE001
            if is_oom_message(str(e)):
                raise OOMError(str(e)) from e
            if req.word_timestamps:
                # アラインメント非対応モデル：word_timestamps なしで 1 回だけ再試行（§3）
                kwargs["word_timestamps"] = False
                words_available = False
                segments_iter, info = model.transcribe(audio, **kwargs)
                segments = list(segments_iter)
            else:
                raise
        out = tuple(
            STTSegment(float(s.start), float(s.end), s.text.strip(), float(s.avg_logprob), float(s.no_speech_prob))
            for s in segments
            if s.text and s.text.strip()
        )
        return STTResult(segments=out, language=getattr(info, "language", None), model_name=req.model_name,
                         model_load_ms=load_ms, words_available=words_available)
