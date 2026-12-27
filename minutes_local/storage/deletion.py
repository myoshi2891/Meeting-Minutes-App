# minutes_local/storage/deletion.py
"""会議の削除で、録音を消し始める前に退けておく場所（recordings/.deleted/{会議の世代}/）。

録音を消す操作は取り消せない。会議の行より先に消し始めると、途中の失敗・中断で、残った会議の録音が欠ける。ブラウザを経ずに届いた録音
（IndexedDB に保存できなかった Chunk。Phase 1 §15）は、送り直して直すこともできない。そこで次の順にする：
(1) 録音のディレクトリを丸ごとここへ移す（rename 1 回なので、全部移るか、何も変わらないか）。(2) 会議の行の削除を確定させる。(3) 録音を消す。
(2) までに失敗すれば元へ戻す。(3) に失敗すれば録音はここに残り、送り直した削除か、次の起動（settle_deletions）が消す
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path

from ..db import repo
from ..db.connection import flush_commits
from ..db.models import Meeting
from .files import sync_directories

log = logging.getLogger(__name__)

# recordings/ の中に置く。外（データディレクトリの直下）だと、recordings が別のボリュームへのリンクのとき rename できず、削除が必ず失敗する。
# 「.」で始まる名前は会議 ID・利用者 ID になりえない（SAFE_ID）
DELETED_DIR = ".deleted"


def _set_aside_entries(recordings_dir: Path) -> list[Path]:
    try:
        return sorted((recordings_dir / DELETED_DIR).iterdir())
    except FileNotFoundError:
        return []


def _entry(recordings_dir: Path, generation: str) -> Path | None:
    """generation の退けた録音。要求のヘッダの値で呼ぶので、パスにつながず、ある名前とちょうど比べる（「..」で外へ出ない）。"""
    return next((p for p in _set_aside_entries(recordings_dir) if p.name == generation), None)


def is_set_aside(recordings_dir: Path, generation: str) -> bool:
    return _entry(recordings_dir, generation) is not None


def set_aside(recordings_dir: Path, directory: Path, generation: str) -> None:
    """会議の録音のディレクトリを、消し始める前に退ける。既に無ければ何もしない。失敗したら元のまま OSError を送出する。

    会議の行の削除をコミットする前に、同じ書き込みロックの中で呼ぶ（Chunk の PUT と重ねない）。コミットに失敗したら put_back で戻す
    """
    try:
        os.lstat(directory)
    except FileNotFoundError:
        return
    if directory.is_symlink():
        # rmtree はリンクを消さない。退けた後に分かっても、会議の行はもう無い
        raise OSError(f"recordings directory is a symbolic link: {directory}")
    target = recordings_dir / DELETED_DIR / generation
    target.parent.mkdir(exist_ok=True)
    directory.rename(target)
    try:
        # 同期しないと、電源断で移動だけが失われ、行の無い会議の録音が元の場所に残る（次の起動の後始末が見つけられない）
        sync_directories(target.parent, recordings_dir)
        sync_directories(directory.parent, recordings_dir)
    except BaseException:
        put_back(recordings_dir, directory, generation)
        raise


def put_back(recordings_dir: Path, directory: Path, generation: str) -> None:
    """退けた録音を元へ戻す。戻せなければ、消さずに退けたまま残して記録する（次の起動でもう一度戻す）。"""
    entry = _entry(recordings_dir, generation)
    if entry is None:
        return
    try:
        entry.rename(directory)
    except OSError:
        log.exception("could not put back the recordings %s", entry)


def discard(recordings_dir: Path, generation: str) -> None:
    """退けた録音を消す。会議の行の削除がディスクに残ってから呼ぶ。無ければ何もしない。消せなければ OSError を送出する。"""
    entry = _entry(recordings_dir, generation)
    if entry is not None:
        shutil.rmtree(entry)


def put_back_kept(conn: sqlite3.Connection, recordings_dir: Path, directory_of: Callable[[Meeting], Path]) -> list[Path]:
    """途中で落ちた削除のうち、会議の行が残っているものの録音を directory_of の場所へ戻す。戻り値は、会議の行が無い残りの録音（消してはいない）。"""
    gone: list[Path] = []
    for entry in _set_aside_entries(recordings_dir):
        meeting = repo.get_meeting_by_generation(conn, entry.name)
        if meeting is None:
            gone.append(entry)
        else:
            put_back(recordings_dir, directory_of(meeting), entry.name)
    return gone


def settle_deletions(conn: sqlite3.Connection, recordings_dir: Path, directory_of: Callable[[Meeting], Path]) -> None:
    """途中で落ちた・消し終えていない削除の後始末。会議の行が残っていれば録音を directory_of の場所へ戻し、無ければ消す。

    データディレクトリのロックを取った後、要求を受け付ける前に、トランザクションの外で呼ぶ（動いているサーバーの削除と重ねない）。
    片付けられないものは記録して残す
    """
    gone = put_back_kept(conn, recordings_dir, directory_of)
    if not gone:
        return
    try:
        # 行が見えないだけでは消さない。前のプロセスがコミットの直後に落ちていれば、行の削除はまだディスクに無く、録音を消した後の電源断で行だけが戻る
        flush_commits(conn)
    except sqlite3.Error:
        log.exception("could not flush the deletion of meetings; keeping their recordings until the next start")
        return
    for entry in gone:
        try:
            shutil.rmtree(entry)
        except OSError:
            log.exception("could not remove the recordings of a deleted meeting: %s", entry)
