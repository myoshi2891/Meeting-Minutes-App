# minutes_local/vad/provider.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VADResult:
    has_voice: bool
    voiced_ratio: float   # Chunk 内の音声区間の割合（server_vad_score）


class VADProvider(Protocol):
    def detect(self, pcm: bytes) -> VADResult: ...
