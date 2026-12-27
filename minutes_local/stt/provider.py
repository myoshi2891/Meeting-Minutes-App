# minutes_local/stt/provider.py
"""STT Provider 抽象（v4.0 §79 の Provider Adapter）。ワーカープロセスでも import されるため DB に依存しない。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class STTSegment:
    start_s: float
    end_s: float
    text: str
    avg_logprob: float
    no_speech_prob: float


@dataclass(frozen=True)
class STTRequest:
    pcm: bytes                      # PCM16 LE mono 16kHz
    model_name: str
    compute_type: str
    models_dir: str                 # Path は pickle 可能だが文字列で統一
    language: str | None            # None = 自動判定
    beam_size: int = 5
    word_timestamps: bool = True
    initial_prompt: str | None = None
    device: str = "cpu"             # "cuda" | "cpu"。SttCandidate.device をそのまま渡す（§9）


@dataclass(frozen=True)
class STTResult:
    segments: tuple[STTSegment, ...]
    language: str | None
    model_name: str
    model_load_ms: int = 0
    words_available: bool = True
    extra: dict[str, float] = field(default_factory=dict)


class STTProvider(Protocol):
    def transcribe(self, req: STTRequest) -> STTResult: ...
