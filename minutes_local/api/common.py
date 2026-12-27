# minutes_local/api/common.py
"""ルータが共有するヘルパー。app.py を import しない。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import Request

from ..jobs.context import AppContext
from ..storage.models_dir import WHISPER_MODELS

SETTING_LANGUAGES = ("ja", "en", "auto")
# 確定後（ジョブが作られた後）の会議の状態。STT の再実行はここでだけ受ける
POST_FINALIZE_STATUSES = ("transcribing", "transcribed", "summarizing", "completed", "failed")
# merge が 1 回以上終わっている状態。無音 Chunk の手動 STT はここでだけ受ける
MERGED_STATUSES = ("transcribed", "summarizing", "completed", "failed")


def error_body(code: str, error: str, detail: str | None = None) -> dict[str, str]:
    body = {"error": error, "code": code}
    if detail:
        body["detail"] = detail
    return body


def get_ctx(request: Request) -> AppContext:
    ctx = request.app.state.ctx
    if not isinstance(ctx, AppContext):
        raise RuntimeError("app context not initialised")
    return ctx


def same_directory(a: Path, b: Path) -> bool:
    """2 つのパスが同じディレクトリの実体を指すか。どちらかが無ければ、共有している録音も無いので False。"""
    try:
        return os.path.samefile(a, b)
    except FileNotFoundError:
        return False


def clean_settings(values: dict[str, Any]) -> str | None:
    """PUT /v1/settings の値を検査し、その場で整える。問題があれば理由（422 で返す）、なければ None。

    キーは settings テーブルの名前。stt_model / llm_model の空文字は「指定を外して自動選定に戻す」で、None に直す
    （リクエストの null は「変更しない」なので、外す手段が別に要る）。フェーズ固有のキーは呼び出し側が検査する。
    """
    for key in ("stt_model", "llm_model"):
        if isinstance(values.get(key), str) and values[key] == "":
            values[key] = None
    if "language" in values and values["language"] not in SETTING_LANGUAGES:
        return "language must be one of ja, en, auto"
    if values.get("stt_model") is not None and values["stt_model"] not in WHISPER_MODELS:
        return "sttModel must be one of " + ", ".join(WHISPER_MODELS)
    if values.get("llm_model") is not None and not values["llm_model"].strip():
        return "llmModel must not be blank"
    ratio = values.get("vad_sampling_ratio")
    if ratio is not None and not 0.0 <= ratio <= 1.0:
        return "vadSamplingRatio must be between 0 and 1"
    return None
