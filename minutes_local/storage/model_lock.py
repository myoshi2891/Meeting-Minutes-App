# minutes_local/storage/model_lock.py
"""モデルの読み込みと置き換えの順番を付けるファイルロック。STT のワーカープロセスも import するので、標準ライブラリだけを使う。"""
from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_WINDOWS_POLL_S = 0.1


@contextmanager
def model_files_lock(models_dir: Path, name: str, *, exclusive: bool) -> Iterator[None]:
    """モデル name のファイルを読む間（exclusive=False）と、置き換える間（True）に持つ。取れるまで待つ。

    読み込みはファイルを 1 つずつパスで開くので、途中でディレクトリが入れ替わると、前のモデルの設定と新しいモデルの重みが混ざるか、ファイルが
    見つからない。読み込みは別のプロセス（STT のワーカー）で走るので、プロセス内のロックでは順番を付けられない。
    ロックは開いたファイルごとに付き（flock。lockf はプロセスごとなので、同じプロセスのスレッドの間では効かない）、持ったままワーカーが
    止められても OS が外す。ロックのファイルは消さない（消すと、別のファイルを開いた相手と順番が付かない）。
    Windows の msvcrt には共有のロックが無いので、読み込み同士も 1 つずつになる
    """
    models_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(models_dir / f".whisper-{name}.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform.startswith("win"):
            import msvcrt
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(_WINDOWS_POLL_S)      # LK_LOCK は約 10 秒で諦めるので、取れるまで自分で繰り返す
            try:
                yield
            finally:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield
    finally:
        os.close(fd)
