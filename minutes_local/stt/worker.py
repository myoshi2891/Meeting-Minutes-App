# minutes_local/stt/worker.py
"""ProcessPool 側のエントリ。モデルをプロセス内でキャッシュし、OOM を OOMError に正規化する。DB を import しない。"""
from __future__ import annotations

from .faster_whisper_provider import FasterWhisperProvider
from .provider import STTRequest, STTResult

_provider: FasterWhisperProvider | None = None


def transcribe_in_worker(req: STTRequest) -> STTResult:
    global _provider
    if _provider is None:
        _provider = FasterWhisperProvider()
    return _provider.transcribe(req)
