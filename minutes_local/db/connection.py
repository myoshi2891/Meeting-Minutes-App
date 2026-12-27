# minutes_local/db/connection.py
"""SQLite 接続。書き込みは write() のみ、読み取りは read() を使う。"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

log = logging.getLogger(__name__)

MIN_SQLITE_VERSION = (3, 35, 0)  # RETURNING


class SqliteVersionError(RuntimeError):
    pass


def _apply_pragmas(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA checkpoint_fullfsync = ON")   # macOS のチェックポイントを F_FULLFSYNC で行う（storage/files.py sync_fd と同じ理由。ほかの OS では何も変わらない）
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")


def now_ms() -> int:
    return int(time.time() * 1000)


def is_storage_full(exc: BaseException) -> bool:
    """SQLite の書き込みがディスク満杯（SQLITE_FULL）で失敗した例外か。sqlite_errorcode は SQLite が起こした例外にだけ付く。"""
    return isinstance(exc, sqlite3.Error) and getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL


def flush_commits(conn: sqlite3.Connection) -> None:
    """この DB にコミット済みの書き込み（ほかの接続・前のプロセスの分を含む）を、電源断でも失われないところまで書き出す。
    取り消せない操作（録音の削除）の前に呼ぶ。書き出せなければ sqlite3.OperationalError を送出する。

    synchronous = NORMAL の WAL は、コミットのたびには同期しない（電源断で最後のコミットが消えうる）。チェックポイントは WAL と本体を同期する。
    トランザクションの中では呼べない（SQLite が断る）
    """
    if conn.execute("PRAGMA wal_checkpoint(FULL)").fetchone()[0]:
        raise sqlite3.OperationalError("database is busy; committed writes are not flushed yet")


def _rollback(conn: sqlite3.Connection) -> None:
    """失敗したトランザクションを巻き戻す。呼び出し側は、この後で元の例外を上げ直す。

    ディスク満杯・I/O エラーなどでは SQLite が自分で巻き戻し、トランザクションはもう無い。そこで ROLLBACK を出すと別のエラーになり、
    元の原因（SQLITE_FULL）が消える。後始末そのものの失敗も、記録だけして元の例外を置き換えない
    """
    if not conn.in_transaction:
        return
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        log.exception("rollback failed")


class Database:
    """プロセス内で 1 インスタンス。write() は asyncio.Lock で直列化される。"""

    def __init__(self, path: Path) -> None:
        if sqlite3.sqlite_version_info < MIN_SQLITE_VERSION:
            raise SqliteVersionError(f"SQLite {sqlite3.sqlite_version} < 3.35.0 (RETURNING required)")
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write_conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._write_conn.row_factory = sqlite3.Row
        _apply_pragmas(self._write_conn)
        self._read_conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._read_conn.row_factory = sqlite3.Row
        _apply_pragmas(self._read_conn)
        self._lock = asyncio.Lock()
        self.busy_count = 0  # SQLITE_BUSY の観測回数（基本設計 §6）

    def close(self) -> None:
        self._write_conn.close()
        self._read_conn.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        """読み取り専用。トランザクションを張らない（WAL の読み取りスナップショット）。"""
        yield self._read_conn

    @asynccontextmanager
    async def write(self) -> AsyncIterator[sqlite3.Connection]:
        """BEGIN IMMEDIATE で書き込みロックを先に取る（基本設計 §12.1）。例外時は ROLLBACK。"""
        async with self._lock:
            conn = self._write_conn
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as e:
                if "locked" in str(e) or "busy" in str(e):
                    self.busy_count += 1
                raise
            try:
                yield conn
                conn.execute("COMMIT")   # COMMIT の失敗でも巻き戻す（開いたまま残すと、以後の BEGIN がすべて失敗する）
            except BaseException:
                _rollback(conn)
                raise

    async def flush(self) -> None:
        """flush_commits を、ほかの書き込みと重ねずに行う。"""
        async with self._lock:
            flush_commits(self._write_conn)

    def write_sync(self) -> "SyncWrite":
        """テストとマイグレーション用の同期版。asyncio ループ外でのみ使う。"""
        return SyncWrite(self._write_conn)


class SyncWrite:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def __enter__(self) -> sqlite3.Connection:
        self._conn.execute("BEGIN IMMEDIATE")
        return self._conn

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if exc_type is not None:
            _rollback(self._conn)
            return
        try:
            self._conn.execute("COMMIT")
        except BaseException:
            _rollback(self._conn)
            raise
