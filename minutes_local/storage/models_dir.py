# minutes_local/storage/models_dir.py
"""モデルファイルの配置確認と、明示操作によるダウンロード（Zero External Data Egress の唯一の例外）。"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from .files import sync_directories, sync_fd
from .model_lock import model_files_lock

log = logging.getLogger(__name__)

WHISPER_MODELS = ("tiny", "base", "small", "medium", "large-v3")
# faster-whisper の CTranslate2 モデル配布元（Systran/faster-whisper-*）と、そのリダイレクト先。
# 2026-11-13 に確認：huggingface.co の resolve/main/model.bin は us.aws.cdn.hf.co へ 302 する。cdn-lfs* は以前の配布先。
# 配布元が CDN を変えると、取得は「許可外のホスト」として失敗する（黙って通さない）。そのときはここに足す（基本設計 §28）。
DOWNLOAD_ALLOWLIST: frozenset[str] = frozenset({
    "huggingface.co", "us.aws.cdn.hf.co", "cdn-lfs.huggingface.co", "cdn-lfs-us-1.huggingface.co",
})
MAX_REDIRECTS = 5
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class DisallowedHostError(RuntimeError):
    pass


def whisper_model_dir(models_dir: Path, name: str) -> Path:
    return models_dir / "whisper" / name


def whisper_files(name: str) -> tuple[str, ...]:
    """モデルごとの取得ファイル（2026-11-13 に配布元のファイル一覧で確認）。model.bin は必ず最後。

    large-v3 だけ語彙が vocabulary.json で、preprocessor_config.json（メル 128 本）を持つ。これがないと
    faster-whisper は 80 本の既定値で特徴量を作り、モデルと合わない。
    配置済みの判定は model.bin の有無（installed_whisper_models）なので、model.bin を最後に取れば、
    途中で失敗したモデルが配置済みに見えることがない。
    """
    vocabulary = ["vocabulary.json", "preprocessor_config.json"] if name == "large-v3" else ["vocabulary.txt"]
    return ("config.json", "tokenizer.json", *vocabulary, "model.bin")


def installed_whisper_models(models_dir: Path) -> set[str]:
    """model.bin が存在するモデルを配置済みとみなす。"""
    found: set[str] = set()
    for name in WHISPER_MODELS:
        if (whisper_model_dir(models_dir, name) / "model.bin").exists():
            found.add(name)
    return found


def silero_model_path(models_dir: Path) -> Path | None:
    p = models_dir / "vad" / "silero_vad.onnx"
    return p if p.exists() else None


def assert_allowed_host(url: str) -> None:
    """https かつ allowlist のホストだけを通す。"""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or host not in DOWNLOAD_ALLOWLIST:
        raise DisallowedHostError(f"download url not allowed: {parsed.scheme}://{host}")


def download_file(url: str, dest: Path, *, client: httpx.Client | None = None,
                  progress: Callable[[int, int | None], None] | None = None, root: Path | None = None) -> Path:
    """allowlist 検査 → .part にストリーム書き込み → 同期 → rename → ディレクトリの同期。会議データは一切送らない（ヘッダも本文も付けない）。

    戻った時点で、ファイルの内容と名前はディスクに残っている。配置済みの判定は model.bin の有無だけ（whisper_files が最後に置く）なので、
    同期しないと、電源断で先のファイルが欠けたまま model.bin だけが残り、壊れたモデルを配置済みとみなす。
    root は同期するディレクトリの上端（dest の祖先。省略すれば dest の親だけ）。

    リダイレクトは httpx に任せず 1 段ずつたどり、**要求を出す前に**行き先を allowlist で確かめる。
    任せると、許可外のホストへ要求を出した後でしか行き先を検査できない（外向き通信の例外を allowlist の外へ広げる）。
    失敗したら .part を消す。置き換えの後のディレクトリの同期に失敗したときは、新しく置いたファイルも消す（残すと、失敗と知らせた取得の
    model.bin が配置済みに見える）。前からあったファイルを置き換えたときは消さない（配置済みだったモデルまで使えなくなる）。
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    own_client = client is None
    c = client or httpx.Client(timeout=60.0)
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            assert_allowed_host(current)
            with c.stream("GET", current, follow_redirects=False) as r:
                if r.status_code in REDIRECT_STATUSES:
                    location = r.headers.get("location")
                    if not location:
                        raise RuntimeError(f"redirect without Location from {urlparse(current).hostname}")
                    current = urljoin(current, location)
                    continue
                r.raise_for_status()
                total = int(r.headers.get("content-length", "0")) or None
                done = 0
                with part.open("wb") as f:
                    for block in r.iter_bytes(1024 * 1024):
                        f.write(block)
                        done += len(block)
                        if progress is not None:
                            progress(done, total)
                    f.flush()
                    sync_fd(f.fileno())
            existed = dest.exists()
            part.replace(dest)
            try:
                sync_directories(dest.parent, root if root is not None else dest.parent)
            except OSError:
                if not existed:
                    dest.unlink(missing_ok=True)
                raise
            return dest
        raise RuntimeError(f"too many redirects (> {MAX_REDIRECTS})")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        if own_client:
            c.close()


def _whisper_staging_dir(models_dir: Path, name: str) -> Path:
    """取得の作業場所。モデルの一覧（WHISPER_MODELS）に無い名前なので、配置済みには見えない。置き換えは rename なので同じ親に置く。"""
    return models_dir / "whisper" / f".{name}.staging"


def _whisper_previous_dir(models_dir: Path, name: str) -> Path:
    """置き換えの間だけ、前のモデルを退けておく場所。"""
    return models_dir / "whisper" / f".{name}.previous"


def _discard(path: Path) -> None:
    """ディレクトリを丸ごと消す（利用者が置いたリンクなら、リンクだけ）。無ければ何もしない。"""
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _settle_whisper_download(models_dir: Path, name: str) -> None:
    final, previous = whisper_model_dir(models_dir, name), _whisper_previous_dir(models_dir, name)
    if os.path.lexists(previous) and not os.path.lexists(final):
        previous.rename(final)      # 前のモデルを退けた後、新しいモデルを置く前に落ちた
    _discard(previous)
    _discard(_whisper_staging_dir(models_dir, name))


def settle_whisper_downloads(models_dir: Path) -> None:
    """途中で落ちた取得の後始末：退けたままの前のモデルを戻し、作業場所を消す。`serve` がデータディレクトリのロックを取った後に呼ぶ
    （ほかのコマンドから呼ぶと、動いているサーバーが取得中のファイルを消す）。"""
    for name in WHISPER_MODELS:
        try:
            _settle_whisper_download(models_dir, name)
        except OSError:
            log.exception("could not settle the interrupted download of %s", name)   # 起動は止めない。次の取得でもう一度片付ける


def prepare_whisper_download(models_dir: Path, name: str) -> Path:
    """モデル 1 つの取得を始める。前の取得の残りを片付け、ファイルを置く作業場所を返す（ディレクトリは download_file が作る）。"""
    _settle_whisper_download(models_dir, name)
    return _whisper_staging_dir(models_dir, name)


def publish_whisper_model(models_dir: Path, name: str, root: Path) -> None:
    """作業場所にそろったモデルを、ディレクトリごと配置済みの場所へ移す。全ファイルの取得（download_file。同期を含む）が成功した後に呼ぶ。

    ファイルを 1 つずつ置き換えると、途中で失敗した取り直しで新しい設定と古い重みが混ざり、model.bin があるので配置済みに見える。
    中身のあるディレクトリは rename で上書きできないので、前のモデルを退けてから置く。失敗したら前のモデルを戻して例外を上げ直す
    （戻す前に落ちたときは settle_whisper_downloads が戻す）。root は同期するディレクトリの上端（download_file と同じ）。
    同じモデルを読み込んでいる間は待ち、置き換えの間は読み込みを待たせる（model_files_lock）。
    """
    final, staging, previous = whisper_model_dir(models_dir, name), _whisper_staging_dir(models_dir, name), _whisper_previous_dir(models_dir, name)
    with model_files_lock(models_dir, name, exclusive=True):
        replaced = os.path.lexists(final)
        if replaced:
            final.rename(previous)
        try:
            staging.rename(final)
            sync_directories(final.parent, root)
        except BaseException:
            if os.path.lexists(final):
                final.rename(staging)
            if replaced:
                previous.rename(final)
            raise
    try:
        _discard(previous)
    except OSError:
        # 新しいモデルはそろって置けている。取得を失敗にせず、残りは次の取得か起動のときに消す
        log.exception("could not remove the previous model %s", previous)


@dataclass
class DownloadState:
    name: str
    status: str                 # "running" | "completed" | "failed"
    error: str | None = None


class ModelDownloads:
    """明示操作で始めたモデル取得の状態（AppContext.downloads）。GET /v1/models が返す。

    SSE は会議単位の購読しかなく、取得の結果を届ける先がない。状態として持ち、設定画面が GET /v1/models を
    取り直して見る。タスクの参照もここで持つ（asyncio は実行中のタスクを弱参照でしか持たず、参照がないと途中で消えうる）。
    """

    def __init__(self) -> None:
        self._states: dict[str, DownloadState] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def is_running(self, name: str) -> bool:
        return name in self._tasks

    def start(self, name: str, work: Coroutine[Any, Any, None]) -> None:
        """work は自分で finish() を呼んで終わること（例外を外へ出さない）。"""
        self._states[name] = DownloadState(name, "running")
        task = asyncio.create_task(work)
        self._tasks[name] = task
        task.add_done_callback(lambda _t: self._tasks.pop(name, None))

    def finish(self, name: str, error: str | None) -> None:
        self._states[name] = DownloadState(name, "failed" if error is not None else "completed", error)

    def view(self) -> list[dict[str, Any]]:
        return [{"name": s.name, "status": s.status, "error": s.error} for _, s in sorted(self._states.items())]

    async def wait(self) -> None:
        """進行中の取得がすべて終わるまで待つ（テスト・終了処理用）。"""
        await asyncio.gather(*list(self._tasks.values()))
