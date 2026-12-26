# tests/test_migrate_and_fencing.py
from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from minutes_local.db import repo
from minutes_local.db.connection import Database, now_ms
from minutes_local.db.migrate import current_version, ensure_all_columns, migrate, MIGRATIONS
from minutes_local.db.models import Segment
from minutes_local.jobs.context import AppContext


def test_phase1_db_gains_missing_columns_and_keeps_rows(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """CREATE TABLE IF NOT EXISTS は既存テーブルを変えない。列補完が効くことを確かめる。"""
    path = tmp_path / "minutes.sqlite"
    raw = sqlite3.connect(path)
    # Phase 1 スタブ相当：transcript_version も stt_status も無い
    raw.execute("""CREATE TABLE meetings (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
        session_start_epoch_ms INTEGER NOT NULL, consent_confirmed_at INTEGER NOT NULL,
        ended_at INTEGER, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL)""")
    raw.execute("""CREATE TABLE audio_chunks (
        id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL, source TEXT NOT NULL, sequence_no INTEGER NOT NULL,
        start_offset_ms INTEGER NOT NULL, end_offset_ms INTEGER NOT NULL, duration_ms INTEGER NOT NULL,
        sample_count INTEGER NOT NULL, local_path TEXT NOT NULL, size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL, vad_score REAL NOT NULL DEFAULT 0, has_voice INTEGER NOT NULL DEFAULT 1,
        created_at INTEGER NOT NULL)""")
    raw.execute("INSERT INTO meetings VALUES ('m-old','旧会議','finalized',0,1,2,3,4)")
    raw.execute("INSERT INTO audio_chunks VALUES ('c-old','m-old','mic',0,0,30000,30000,480000,'p',10,'sha',0.5,1,5)")
    raw.commit()
    raw.close()

    db = Database(path)
    migrate(db)

    with db.read() as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(meetings)")}
        assert {"transcript_version", "native_sample_rate", "stt_model_used", "local_user_id"} <= cols
        chunk_cols = {r[1] for r in conn.execute("PRAGMA table_info(audio_chunks)")}
        assert {"stt_status", "vad_source", "save_status", "server_vad_score"} <= chunk_cols
        # 既存行は残り、新しい列には DEFAULT が入る
        m = conn.execute("SELECT * FROM meetings WHERE id='m-old'").fetchone()
        assert m["title"] == "旧会議" and m["transcript_version"] == 0
        c = conn.execute("SELECT * FROM audio_chunks WHERE id='c-old'").fetchone()
        assert c["stt_status"] == "pending" and c["vad_source"] == "browser_rms"
        assert current_version(conn) == MIGRATIONS[-1][0]


def test_existing_meetings_get_distinct_generations_that_migrate_keeps(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """世代の列を足す前からある会議にも、行ごとに違う世代を振る。起動のたびに振り直さない（画面が持つ世代が無効になる）。"""
    # Arrange: 世代の列が無い DB
    db = Database(tmp_path / "minutes.sqlite")
    migrate(db)
    with db.write_sync() as conn:
        conn.execute("ALTER TABLE meetings DROP COLUMN generation")
        for mid in ("m-1", "m-2"):
            conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                         "VALUES (?,'t','recording',0,48000,1,1,1)", (mid,))
    # Act
    migrate(db)
    with db.read() as conn:
        first = [m.generation for m in repo.list_meetings(conn)]
    migrate(db)
    with db.read() as conn:
        second = [m.generation for m in repo.list_meetings(conn)]
    # Assert
    assert len(set(first)) == 2 and "" not in first
    assert second == first


def test_migrate_is_idempotent(tmp_path) -> None:  # type: ignore[no-untyped-def]
    db = Database(tmp_path / "minutes.sqlite")
    assert migrate(db) == len(MIGRATIONS)
    assert migrate(db) == 0                      # 2 回目は何も適用しない
    with db.write_sync() as conn:
        assert ensure_all_columns(conn) == []    # 差分なしなら no-op


async def test_expired_worker_cannot_write_segments(ctx: AppContext) -> None:
    """lease 失効後の旧ワーカーの結果が UNIQUE 行を先取りしないこと（基本設計 §9.3、Invariant 5）。"""
    async with ctx.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','transcribing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO audio_chunks (id,meeting_id,source,sequence_no,start_offset_ms,end_offset_ms,duration_ms,sample_count,local_path,size_bytes,sha256,created_at) VALUES ('c','m','mic',0,0,30000,30000,480000,'p',10,'sha',?)", (t,))
        repo.insert_job(conn, "m", "transcribe_chunk", chunk_id="c")

    with ctx.db.read() as conn:
        job_id = conn.execute("SELECT id FROM processing_jobs").fetchone()["id"]

    async with ctx.db.write() as conn:
        old = repo.lease_job(conn, "worker-old", ["transcribe_chunk"], now_ms())
    assert old is not None and old.attempts == 1

    # Sweeper が回収し、別ワーカーが lease し直す → attempts が進む
    async with ctx.db.write() as conn:
        repo.sweep_expired(conn, now_ms() + 10**7)
        new = repo.lease_job(conn, "worker-new", ["transcribe_chunk"], now_ms())
    assert new is not None and new.attempts == 2

    seg = Segment(id=repo.new_id(), meeting_id="m", chunk_id="c", source="mic", segment_index=0,
                  start_ms=0, end_ms=1000, text="旧ワーカーの結果", normalized_text="旧ワーカーの結果",
                  language="ja", confidence=0.9, no_speech_prob=0.0, created_at=now_ms())
    async with ctx.db.write() as conn:
        # 旧ワーカーは書けない。書けてしまうと UNIQUE (chunk_id, segment_index) を占有し、
        # 正規の再試行の結果が INSERT OR IGNORE で黙って捨てられる。
        assert repo.insert_segments(conn, [seg], job_id=job_id, owner="worker-old", attempts=1) == 0
        assert repo.finish_job(conn, job_id, "worker-old", 1, "completed") is False
        # 現行ワーカーは書ける
        assert repo.insert_segments(conn, [seg], job_id=job_id, owner="worker-new", attempts=2) == 1
        assert repo.finish_job(conn, job_id, "worker-new", 2, "completed") is True

    with ctx.db.read() as conn:
        rows = conn.execute("SELECT text FROM transcript_segments WHERE chunk_id='c'").fetchall()
    assert len(rows) == 1


async def _write(db: Database, sync: bool, *statements: tuple[str, tuple[object, ...]]) -> None:
    """write() か write_sync() の 1 トランザクションで文を実行する。"""
    if sync:
        with db.write_sync() as conn:
            for sql, args in statements:
                conn.execute(sql, args)
        return
    async with db.write() as conn:
        for sql, args in statements:
            conn.execute(sql, args)


_PUT_SETTING = "INSERT INTO settings (key, value_json, updated_at) VALUES (?, ?, 0)"


@pytest.mark.parametrize("sync", [False, True], ids=["write", "write_sync"])
async def test_storage_full_is_not_replaced_by_the_rollback_failure(ctx: AppContext, sync: bool) -> None:
    """SQLite はディスク満杯でトランザクションを自分で巻き戻す。続けて ROLLBACK を出すと「no transaction is active」になり、元の原因が消える。"""
    # Arrange: いまの大きさから増やせない DB（本物の SQLITE_FULL を起こす）
    pages = ctx.db._write_conn.execute("PRAGMA max_page_count").fetchone()[0]
    ctx.db._write_conn.execute("PRAGMA max_page_count = 1")
    # Act
    with pytest.raises(sqlite3.OperationalError) as raised:
        await _write(ctx.db, sync, (_PUT_SETTING, ("big", "x" * 1_000_000)))
    # Assert: 元のエラーが残り、空きができれば同じ接続で書ける
    assert raised.value.sqlite_errorcode == sqlite3.SQLITE_FULL
    ctx.db._write_conn.execute(f"PRAGMA max_page_count = {pages}")
    await _write(ctx.db, sync, (_PUT_SETTING, ("small", "1")))
    with ctx.db.read() as conn:
        assert repo.get_settings(conn) == {"small": 1}


class _RollbackFails:
    """ROLLBACK だけが失敗する接続。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def __getattr__(self, name: str) -> Any:
        return getattr(self._conn, name)

    def execute(self, sql: str, *args: Any) -> sqlite3.Cursor:
        if sql == "ROLLBACK":
            raise sqlite3.OperationalError("disk I/O error")
        return self._conn.execute(sql, *args)


@pytest.mark.parametrize("sync", [False, True], ids=["write", "write_sync"])
async def test_rollback_failure_does_not_replace_the_original_error(ctx: AppContext, monkeypatch: pytest.MonkeyPatch, sync: bool) -> None:
    """後始末の失敗で、呼び出し側へ上げる元の例外を置き換えない。"""
    # Arrange
    monkeypatch.setattr(ctx.db, "_write_conn", _RollbackFails(ctx.db._write_conn))
    # Act / Assert: 一意制約の違反（元の例外）がそのまま上がる
    with pytest.raises(sqlite3.IntegrityError):
        await _write(ctx.db, sync, (_PUT_SETTING, ("k", "1")), (_PUT_SETTING, ("k", "2")))


@pytest.mark.parametrize("sync", [False, True], ids=["write", "write_sync"])
async def test_failed_commit_does_not_leave_the_transaction_open(ctx: AppContext, sync: bool) -> None:
    """COMMIT が失敗したときも巻き戻す。開いたまま残すと、以後の書き込みがすべて BEGIN で失敗する。"""
    # Arrange / Act: 外部キーの検査を COMMIT まで遅らせ、COMMIT を失敗させる
    with pytest.raises(sqlite3.IntegrityError):
        await _write(ctx.db, sync, ("PRAGMA defer_foreign_keys = ON", ()),
                     ("INSERT INTO meeting_notes (meeting_id, blocknote_json, updated_at) VALUES ('no-meeting', '[]', 0)", ()))
    # Assert
    await _write(ctx.db, sync, (_PUT_SETTING, ("k", "1")))
    with ctx.db.read() as conn:
        assert repo.get_settings(conn) == {"k": 1} and repo.get_notes(conn, "no-meeting") is None
