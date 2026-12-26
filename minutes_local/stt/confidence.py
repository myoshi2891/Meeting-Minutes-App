# minutes_local/stt/confidence.py
"""基本設計 §10.4：confidence = clamp(exp(avg_logprob)) × (1 − no_speech_prob)。相対指標であり保証値ではない。"""
from __future__ import annotations

import math


def confidence(avg_logprob: float, no_speech_prob: float) -> float:
    p = math.exp(avg_logprob) if avg_logprob <= 0 else 1.0
    p = min(1.0, max(0.0, p))
    return round(p * (1.0 - min(1.0, max(0.0, no_speech_prob))), 4)
