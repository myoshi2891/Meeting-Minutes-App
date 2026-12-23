# minutes_local/db/connection.py
"""SQLite 接続。書き込みは write() のみ、読み取りは read() を使う。"""
from __future__ import annotations

import asyncio
import sqlite3
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

MIN_SQLITE_VERSION = (3, 35, 0)  # RETURNING


class SqliteVersionError(RuntimeError):
    pass


def _apply_pragmas(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")


def now_ms() -> int:
    return int(time.time() * 1000)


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
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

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
        if exc_type is None:
            self._conn.execute("COMMIT")
        else:
            self._conn.execute("ROLLBACK")
