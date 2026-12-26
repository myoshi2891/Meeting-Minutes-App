# minutes_local/db/migrate.py
"""schema_version テーブルと番号付き DDL。基本設計 §8 の DDL をそのまま保持する。"""
from __future__ import annotations

import sqlite3

from .connection import Database, now_ms

MIGRATIONS: list[tuple[int, str]] = [
    (1, """
CREATE TABLE IF NOT EXISTS schema_version (
  version    INTEGER PRIMARY KEY,
  applied_at INTEGER NOT NULL
);
"""),
    (2, """
CREATE TABLE IF NOT EXISTS meetings (
  id                     TEXT PRIMARY KEY,
  local_user_id          TEXT NOT NULL DEFAULT 'local',
  title                  TEXT NOT NULL DEFAULT '無題の会議',
  status                 TEXT NOT NULL
                           CHECK (status IN ('created','recording','finalizing','finalized',
                                             'transcribing','transcribed',
                                             'summarizing','completed','failed')),
  session_start_epoch_ms INTEGER NOT NULL,
  native_sample_rate     INTEGER NOT NULL,
  consent_confirmed_at   INTEGER NOT NULL,
  ended_at               INTEGER,
  total_audio_frames     INTEGER,
  stop_reason            TEXT,
  stop_detected_at        INTEGER,
  transcript_version     INTEGER NOT NULL DEFAULT 0,
  stt_model_used         TEXT,
  llm_model_used         TEXT,
  created_at             INTEGER NOT NULL,
  updated_at             INTEGER NOT NULL,
  generation             TEXT NOT NULL DEFAULT ''  -- 会議の行を作るたびに振る乱数。同じ ID で作り直した会議を見分ける（repo.insert_meeting）
);
CREATE INDEX IF NOT EXISTS idx_meetings_status ON meetings(status);
"""),
    (3, """
CREATE TABLE IF NOT EXISTS audio_chunks (
  id               TEXT PRIMARY KEY,
  meeting_id       TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  source           TEXT NOT NULL CHECK (source IN ('mic','system')),
  sequence_no      INTEGER NOT NULL,
  start_offset_ms  INTEGER NOT NULL,
  end_offset_ms    INTEGER NOT NULL,
  duration_ms      INTEGER NOT NULL,
  sample_count     INTEGER NOT NULL,
  local_path       TEXT NOT NULL,
  size_bytes       INTEGER NOT NULL,
  sha256           TEXT NOT NULL,
  vad_score        REAL NOT NULL DEFAULT 0,
  has_voice        INTEGER NOT NULL DEFAULT 1,
  vad_source       TEXT NOT NULL DEFAULT 'browser_rms'
                     CHECK (vad_source IN ('browser_rms','server_silero')),
  server_vad_score REAL,
  save_status      TEXT NOT NULL DEFAULT 'registered'
                     CHECK (save_status IN ('registered','verified','missing')),
  stt_status       TEXT NOT NULL DEFAULT 'pending'
                     CHECK (stt_status IN ('pending','queued','processing','completed','skipped','failed')),
  created_at       INTEGER NOT NULL,
  UNIQUE (meeting_id, source, sequence_no)
);
CREATE INDEX IF NOT EXISTS idx_chunks_meeting_stt ON audio_chunks(meeting_id, stt_status);
"""),
    (4, """
CREATE TABLE IF NOT EXISTS processing_jobs (
  creation_seq  INTEGER PRIMARY KEY AUTOINCREMENT,  -- 作った順の番号。消した行の番号も使い回さない（画面が、作り直したジョブと入れ替えるのに使う）
  id            TEXT NOT NULL UNIQUE,
  meeting_id    TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id      TEXT REFERENCES audio_chunks(id) ON DELETE CASCADE,
  job_type      TEXT NOT NULL
                  CHECK (job_type IN ('vad_chunk','transcribe_chunk','merge_transcript','synthesize_minutes')),
  status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','leased','processing','retrying','completed','failed','cancelled')),
  priority      INTEGER NOT NULL DEFAULT 100,
  attempts      INTEGER NOT NULL DEFAULT 0,
  max_attempts  INTEGER NOT NULL DEFAULT 5,
  lease_until   INTEGER,
  lease_owner   TEXT,
  next_run_at   INTEGER NOT NULL DEFAULT 0,
  model_name    TEXT,
  error_class   TEXT
                  CHECK (error_class IS NULL OR error_class IN
                    ('OOM','MODEL_MISSING','INVALID_AUDIO','PROVIDER_UNREACHABLE',
                     'SCHEMA_VALIDATION','BUSINESS_VALIDATION','TIMEOUT','INTERNAL')),
  last_error    TEXT,
  duration_ms   INTEGER,
  created_at    INTEGER NOT NULL,
  updated_at    INTEGER NOT NULL,
  input_transcript_version INTEGER,  -- 要約の試行が合成に使う transcript の版。handle_summary が控え、lease で消す（sweeper が比べる）
  attempt_stt_model TEXT  -- model_name の無い STT（手動 STT）の試行が使うモデル。handle_transcribe が控え、lease で消す（sweeper が比べる）
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_transcribe_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'transcribe_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_vad_job
  ON processing_jobs(meeting_id, chunk_id) WHERE job_type = 'vad_chunk';
CREATE UNIQUE INDEX IF NOT EXISTS uq_merge_job
  ON processing_jobs(meeting_id) WHERE job_type = 'merge_transcript';
CREATE UNIQUE INDEX IF NOT EXISTS uq_summary_job
  ON processing_jobs(meeting_id) WHERE job_type = 'synthesize_minutes';
CREATE INDEX IF NOT EXISTS idx_jobs_runnable
  ON processing_jobs(status, next_run_at, priority, created_at);
CREATE INDEX IF NOT EXISTS idx_jobs_lease ON processing_jobs(status, lease_until);
"""),
    (5, """
CREATE TABLE IF NOT EXISTS transcript_segments (
  id              TEXT PRIMARY KEY,
  meeting_id      TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id        TEXT NOT NULL REFERENCES audio_chunks(id) ON DELETE CASCADE,
  source          TEXT NOT NULL CHECK (source IN ('mic','system')),
  segment_index   INTEGER NOT NULL,
  start_ms        INTEGER NOT NULL,
  end_ms          INTEGER NOT NULL,
  text            TEXT NOT NULL,
  normalized_text TEXT,
  language        TEXT,
  confidence      REAL,
  no_speech_prob  REAL,
  merged_version  INTEGER,
  merge_reason    TEXT,
  speaker_id         TEXT,
  speaker_confidence REAL,
  created_at      INTEGER NOT NULL,
  UNIQUE (chunk_id, segment_index)
);
CREATE INDEX IF NOT EXISTS idx_segments_meeting_time ON transcript_segments(meeting_id, start_ms);
CREATE INDEX IF NOT EXISTS idx_segments_merged ON transcript_segments(meeting_id, merged_version);
-- 完了済みの Chunk を撮り直した結果の置き場（§12 handle_transcribe）。次の merge が版を上げるのと同じトランザクションで
-- transcript_segments と入れ替える（repo.promote_replacements）。それまで公開中の版の行には触れない。
-- 撮り直しの結果が 0 件（無音）でも入れ替えるので、Chunk ごとの印（segment_replacements）と行（staged_segments）を分ける。
-- staged_during_merge は置いた時点で終わっていなかった merge ジョブの id（無ければ NULL）。その merge が書き込みの後に回数切れで
-- failed になったとき、作り直すかを決める（pipeline.rerun_merge_for_staged。時刻では同じミリ秒の前後が分からない）
CREATE TABLE IF NOT EXISTS segment_replacements (
  chunk_id            TEXT PRIMARY KEY REFERENCES audio_chunks(id) ON DELETE CASCADE,
  meeting_id          TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  created_at          INTEGER NOT NULL,
  staged_during_merge TEXT
);
CREATE TABLE IF NOT EXISTS staged_segments (
  id              TEXT PRIMARY KEY,
  meeting_id      TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  chunk_id        TEXT NOT NULL REFERENCES segment_replacements(chunk_id) ON DELETE CASCADE,
  source          TEXT NOT NULL CHECK (source IN ('mic','system')),
  segment_index   INTEGER NOT NULL,
  start_ms        INTEGER NOT NULL,
  end_ms          INTEGER NOT NULL,
  text            TEXT NOT NULL,
  normalized_text TEXT,
  language        TEXT,
  confidence      REAL,
  no_speech_prob  REAL,
  merged_version  INTEGER,
  merge_reason    TEXT,
  speaker_id         TEXT,
  speaker_confidence REAL,
  created_at      INTEGER NOT NULL,
  UNIQUE (chunk_id, segment_index)
);
"""),
    (6, """
CREATE TABLE IF NOT EXISTS meeting_summary_versions (
  id                    TEXT PRIMARY KEY,
  meeting_id            TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  version               INTEGER NOT NULL,
  transcript_version    INTEGER NOT NULL,
  model_name            TEXT NOT NULL,
  prompt_version        TEXT NOT NULL,
  result_json           TEXT NOT NULL,
  raw_response_json     TEXT,
  validation_json       TEXT NOT NULL,
  generated_at          INTEGER NOT NULL,
  UNIQUE (meeting_id, version)
);
CREATE TABLE IF NOT EXISTS meeting_notes (
  meeting_id            TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
  blocknote_json        TEXT NOT NULL,
  revision              INTEGER NOT NULL DEFAULT 0,
  last_applied_summary_version INTEGER,
  updated_at            INTEGER NOT NULL
);
-- 同じ ID で作り直した会議のノートの最初の revision（会議の ID と番号だけ）。削除した会議の画面が持ちうるどの番号よりも大きい（repo.delete_meeting）。
-- 会議の削除の後も残すので、meetings を参照しない
CREATE TABLE IF NOT EXISTS retired_note_revisions (
  meeting_id            TEXT PRIMARY KEY,
  revision              INTEGER NOT NULL
);
"""),
    (7, """
CREATE TABLE IF NOT EXISTS settings (
  key        TEXT PRIMARY KEY,
  value_json TEXT NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_metrics (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  metric       TEXT NOT NULL,
  model_name   TEXT,
  meeting_id   TEXT,
  amount       REAL NOT NULL,
  recorded_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_metrics_metric_time ON usage_metrics(metric, recorded_at);
"""),
    (8, """
CREATE TABLE IF NOT EXISTS sync_samples (
  id                   INTEGER PRIMARY KEY AUTOINCREMENT,
  meeting_id           TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
  source               TEXT NOT NULL CHECK (source IN ('mic','system')),
  sequence_no          INTEGER NOT NULL,
  sampled_at_epoch_ms  INTEGER NOT NULL,
  frame_clock_drift_ms REAL NOT NULL,
  created_at           INTEGER NOT NULL,
  UNIQUE (meeting_id, source, sequence_no)
);
CREATE INDEX IF NOT EXISTS idx_sync_samples_meeting ON sync_samples(meeting_id, sampled_at_epoch_ms);
"""),
]

# CREATE TABLE IF NOT EXISTS は既存テーブルの列を検査しない。Phase 1 のスタブが作った
# meetings / audio_chunks に対して 2 / 3 を適用しても列は増えないため、明示的に補う（基本設計 §8.2.1）。
# NOT NULL 列は ALTER TABLE ADD COLUMN の制約上、必ず DEFAULT を持つ。
REQUIRED_COLUMNS: dict[str, dict[str, str]] = {
    "meetings": {
        "local_user_id": "TEXT NOT NULL DEFAULT 'local'",
        "native_sample_rate": "INTEGER NOT NULL DEFAULT 48000",
        "total_audio_frames": "INTEGER",
        "stop_reason": "TEXT",
        "stop_detected_at": "INTEGER",
        "transcript_version": "INTEGER NOT NULL DEFAULT 0",
        "stt_model_used": "TEXT",
        "llm_model_used": "TEXT",
        "generation": "TEXT NOT NULL DEFAULT ''",
    },
    "audio_chunks": {
        "vad_source": "TEXT NOT NULL DEFAULT 'browser_rms'",
        "server_vad_score": "REAL",
        "save_status": "TEXT NOT NULL DEFAULT 'registered'",
        "stt_status": "TEXT NOT NULL DEFAULT 'pending'",
    },
}


def ensure_all_columns(conn: sqlite3.Connection) -> list[str]:
    """不足列を ALTER TABLE ADD COLUMN で補う。既存行には DEFAULT が入る（会議の世代だけは行ごとに振る）。差分がなければ no-op。"""
    added: list[str] = []
    for table, required in REQUIRED_COLUMNS.items():
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if exists is None:
            continue
        present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, ddl in required.items():
            if name in present:
                continue
            # 列名と DDL は上の定数だけを出所とする（外部入力を SQL に連結しない）。
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
            added.append(f"{table}.{name}")
        if table == "meetings":
            # 列を足す前からある会議にも世代を振る。空のままだと、どの会議も同じ世代になる
            conn.execute("UPDATE meetings SET generation = lower(hex(randomblob(16))) WHERE generation = ''")
    return added


def current_version(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_version'"
    ).fetchone()
    if row is None:
        return 0
    v = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
    return int(v["v"]) if v is not None and v["v"] is not None else 0


def migrate(db: Database) -> int:
    """未適用のマイグレーションを番号順に、それぞれ 1 トランザクションで適用する。"""
    applied = 0
    for version, ddl in MIGRATIONS:
        with db.write_sync() as conn:
            if current_version(conn) >= version:
                continue
            _exec_multi(conn, ddl)
            # DDL 適用と列補完を同じトランザクションでコミットしてから schema_version を記録する。
            # 列補完だけが先に確定した中途半端な状態を作らない。
            ensure_all_columns(conn)
            conn.execute("INSERT INTO schema_version(version, applied_at) VALUES (?, ?)", (version, now_ms()))
            applied += 1
    # schema_version が最新でも毎回実行する（手動で触られた DB や中断されたアップグレードからの復帰）。
    with db.write_sync() as conn:
        ensure_all_columns(conn)
    return applied


def _exec_multi(conn: sqlite3.Connection, ddl: str) -> None:
    """executescript は暗黙 COMMIT を発行するため、文単位で execute する。"""
    for stmt in ddl.split(";"):
        s = stmt.strip()
        if s:
            conn.execute(s)
