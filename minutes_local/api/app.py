# minutes_local/api/app.py
"""FastAPI アプリ。Bearer 認証、CORS、エラー応答の統一、CSP ヘッダ、ブラウザアプリの配信。127.0.0.1 bind は __main__ が行う。"""
from __future__ import annotations

import hmac
import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ..db.connection import is_storage_full
from ..jobs.context import AppContext
from .common import error_body

log = logging.getLogger(__name__)

CSP = (
    "default-src 'self'; connect-src 'self' http://127.0.0.1:43117 http://localhost:43117; "
    "worker-src 'self'; script-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
)

# Vite の開発サーバー（Phase 1 §31.1）。Phase 1 §12 が CORS を許可する唯一の配信元
DEV_ORIGIN = "http://127.0.0.1:5173"
CORS_METHODS = ["GET", "POST", "PUT", "DELETE"]
# Authorization を付ける要求はすべて preflight になる。If-Match はノートの楽観ロック（§21.3）
CORS_HEADERS = ["Authorization", "Content-Type", "X-Chunk-SHA256", "X-Chunk-Meta", "If-Match"]


def create_app(ctx: AppContext, token: str) -> FastAPI:
    from . import routes_jobs, routes_meetings, routes_models, routes_phase1, sse

    # API の仕様書は配らない（確認項目書 LG-09）。/v1/ の外なので認証が掛からず、openapi_url を残すと未認証で読める
    app = FastAPI(title="minutes-local", version=ctx.server_version, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    app.state.token = token

    @app.middleware("http")
    async def auth_and_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # 認証が要るかは、ルータと同じ値で決める。request.url は Host ヘッダから組み立てるので、Host を検証しない版の Starlette では、
        # 細工した Host（「127.0.0.1/x?」）で /v1/ の外に見せられ、トークンなしで通る
        path: str = request.scope["path"]
        request.state.authenticated = _check_token(request, token)
        # OPTIONS（preflight）はトークンを運べないので認証しない（Phase 1 §12）
        if path.startswith("/v1/") and path != "/v1/health" and request.method != "OPTIONS" and not request.state.authenticated:
            return JSONResponse(error_body("UNAUTHORIZED", "invalid or missing token"), status_code=401)
        try:
            response = await call_next(request)
        except Exception as e:
            if is_storage_full(e):
                # DB の書き込みのディスク満杯。ファイルの書き込み（ENOSPC。各ルート）と同じく 507 にする（Phase 1 §12。500 だと満杯と分からない）
                log.error("database is full: %s %r", request.method, path)
                return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
            # ブラウザ側は応答本文を ApiErrorBody として読む（Phase 1 §12）。スタックトレースや既定の HTML を返さない。
            # 原因はサーバーのログにだけ残す。書くのはメソッドとパスまで（クエリ・ヘッダは書かない。パスは %r で改行を無害にする）
            log.exception("unhandled error: %s %r", request.method, path)
            return JSONResponse(error_body("INTERNAL", "internal server error"), status_code=500)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    # 後から足したミドルウェアが外側になる。CORS を最も外側に置き、401・422・500・507 にも CORS ヘッダを付ける。
    # 付いていないと、ブラウザは応答を読めず原因を NETWORK と区別できない
    app.add_middleware(CORSMiddleware, allow_origins=[DEV_ORIGIN], allow_methods=CORS_METHODS, allow_headers=CORS_HEADERS)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # FastAPI 既定の {"detail": [...]} ではなく、他のエラーと同じ形で返す
        return JSONResponse(error_body("VALIDATION", "invalid request"), status_code=422)

    app.include_router(routes_phase1.router)
    app.include_router(routes_meetings.router)
    app.include_router(routes_jobs.router)
    app.include_router(routes_models.router)
    app.include_router(sse.router)
    # ブラウザアプリ（`npm run build` の出力）の配信。ルータより後に置き、/v1/ を覆わない。
    # 認証は /v1/ だけに掛かる（アプリ本体に秘密はなく、トークンは利用者が画面で入力する）
    web = ctx.settings.web_dir
    if web is not None and (web / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


def _same_token(candidate: str, token: str) -> bool:
    """バイト列で比べる。hmac.compare_digest は ASCII でない str に TypeError を投げ、認証の前に 500 になる。"""
    return hmac.compare_digest(candidate.encode("utf-8"), token.encode("utf-8"))


def _check_token(request: Request, token: str) -> bool:
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        return _same_token(header[7:].strip(), token)
    cookie = request.cookies.get("minutes_token")
    return cookie is not None and _same_token(cookie, token)
