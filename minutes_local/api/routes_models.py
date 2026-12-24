# minutes_local/api/routes_models.py
from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..jobs.selection import refresh_llm, refresh_stt
from ..storage.models_dir import WHISPER_MODELS, download_file, whisper_files, whisper_model_dir
from .common import error_body, get_ctx

router = APIRouter(prefix="/v1")

# CTranslate2 変換済みモデルの配布元。ファイル名はモデルごとに違う（storage/models_dir.py の whisper_files）
WHISPER_DOWNLOAD_BASE = "https://huggingface.co/Systran/faster-whisper-{name}/resolve/main/"


class DownloadRequest(BaseModel):
    kind: str          # "stt"
    name: str


@router.get("/models")
async def models(request: Request) -> Any:
    ctx = get_ctx(request)
    # 設定画面を開いた時点の状態を返す：後から手で配置したモデル、後から起動した Ollama を拾う（§13.1）
    refresh_stt(ctx)
    await refresh_llm(ctx)
    m = ctx.models
    return {
        "stt": [{"name": n, "installed": n in m.installed_stt, "selected": bool(m.stt and m.stt.name == n),
                 "recommended": bool(m.stt and m.stt.name == n)} for n in WHISPER_MODELS],
        "llm": [{"name": n, "selected": n == m.llm, "recommended": n == m.llm} for n in m.available_llm],
        "ollamaReachable": m.ollama_reachable,
        "downloads": ctx.downloads.view(),      # 取得の進行・結果（失敗の理由を含む）
    }


@router.post("/models/download", status_code=202)
async def download(req: DownloadRequest, request: Request) -> Any:
    """Zero External Data Egress の唯一の例外。明示操作でのみ呼ばれる（基本設計 §7.4）。会議データは送信しない。"""
    ctx = get_ctx(request)
    if req.kind != "stt" or req.name not in WHISPER_MODELS:
        return JSONResponse(error_body("VALIDATION", "unknown model"), status_code=422)
    if ctx.downloads.is_running(req.name):
        return {"accepted": True, "name": req.name}     # 同じモデルを取得中。二重に走らせない（同じ .part へ書き合う）
    dest_dir = whisper_model_dir(ctx.settings.models_dir, req.name)

    async def run() -> None:
        try:
            for fname in whisper_files(req.name):
                await asyncio.to_thread(download_file, WHISPER_DOWNLOAD_BASE.format(name=req.name) + fname, dest_dir / fname,
                                        root=ctx.settings.data_dir)
        except Exception as e:  # noqa: BLE001 - 失敗（許可外のホストを含む）は状態として残し、GET /v1/models で見せる
            ctx.downloads.finish(req.name, str(e) or type(e).__name__)
            return
        refresh_stt(ctx)        # 取得したモデルを選定に入れる。MODEL_MISSING で待っているジョブは次の再試行で進む
        ctx.downloads.finish(req.name, None)

    ctx.downloads.start(req.name, run())
    return {"accepted": True, "name": req.name}
