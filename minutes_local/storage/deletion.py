# minutes_local/storage/deletion.py
"""会議の削除で、録音を消し始める前に退けておく場所（recordings/.deleted/{会議の世代}/）。

録音を消す操作は取り消せない。会議の行より先に消し始めると、途中の失敗・中断で、残った会議の録音が欠ける。ブラウザを経ずに届いた録音
（IndexedDB に保存できなかった Chunk。Phase 1 §15）は、送り直して直すこともできない。そこで次の順にする：
(1) 録音のディレクトリを丸ごとここへ移す（rename 1 回なので、全部移るか、何も変わらないか）。(2) 会議の行の削除を確定させる。(3) 録音を消す。
(2) までに失敗すれば元へ戻す。(3) に失敗すれば録音はここに残り、送り直した削除か、次の起動（settle_deletions）が消す
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sqlite3
import threading
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import Future
from pathlib import Path

from ..db import repo
from ..db.connection import flush_commits
from ..db.models import Meeting
from .files import sha256_file, sync_directories

log = logging.getLogger(__name__)

# recordings/ の中に置く。外（データディレクトリの直下）だと、recordings が別のボリュームへのリンクのとき rename できず、削除が必ず失敗する。
# 「.」で始まる名前は会議 ID・利用者 ID になりえない（SAFE_ID）
DELETED_DIR = ".deleted"

# 会議の世代の形：repo.insert_meeting が振る UUID か、移行（db/migrate.py）が振る 16 進 32 桁。控えは外部入力で、世代は .deleted/ の下の
# パスになるので、この形のものだけを使う
_GENERATION = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32}")
_SNAPSHOT_READ_BYTES = 4 * 1024 * 1024      # 控えを読む上限。書くのは大きくても数百 KB。超えるものは途中で切れて JSON にならず、読めない控えになる
_AUDIO = (".wav", ".flac", ".fake")         # 録音の拡張子（圧縮は Phase 3）。名前が連番のものだけを録音とみなす（書きかけの .part・.DS_Store などは違う）
_SPARE = ".aside"                           # 合わせるときに、同じ名前の録音と内容が違った方に付ける拡張子（_move_back）。録音とはみなさない
# 照合・比較で録音を読む上限（秒。1 件ごと。全体に付けると、録音の多い会議が終わらない）と枠。書き込みロックの中で読むので、止まった読み取り（取り外し中の
# 記憶装置など）を待ち続けると、ほかの書き込みがすべて止まる。打ち切ったスレッドは止められないので、終わるまで枠を返さず、枠が無ければ読み始めない
AUDIO_READ_TIMEOUT_S = 10.0
_audio_read_slots = threading.BoundedSemaphore(2)

# 会議の行に登録済みの録音：(source, 連番) → ファイルの sha256。連番は数で比べる（Phase 3 の rebuild は、mic/0.wav も連番 0 として登録する）
RegisteredAudio = Mapping[tuple[str, int], Collection[str | None]]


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


def generation_of(directory: Path, meeting_id: str | None = None) -> str | None:
    """directory の録音がどの世代の会議のものか。控え（meeting.json）に書いてある世代を返す。

    分からなければ None：控えが無い・読めない、世代が書かれていない（Phase 1 が書いた）、別の会議の控え（手で写したディレクトリ）。
    meeting_id は、ディレクトリの名前が会議 ID でないとき（退けた録音。名前は世代）に渡す
    """
    try:
        with (directory / "meeting.json").open("rb") as f:
            snapshot = json.loads(f.read(_SNAPSHOT_READ_BYTES))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(snapshot, dict) or snapshot.get("meetingId") != (meeting_id or directory.name):
        return None
    generation = snapshot.get("generation")
    return generation if isinstance(generation, str) and _GENERATION.fullmatch(generation) else None


def registered_audio(conn: sqlite3.Connection, meeting_id: str) -> RegisteredAudio:
    """会議の行に登録済みの録音。put_back・set_aside に渡す（会議の行を消す前に読む）。"""
    # sha256_flac は Phase 3 が足す列（圧縮後のファイルの sha256。sha256 は元の WAV の値）
    return {(c.source, c.sequence_no): (c.sha256, getattr(c, "sha256_flac", None)) for c in repo.list_chunks(conn, meeting_id)}


def _listed(directory: Path) -> list[Path]:
    """directory の中身。無ければ空。読めなければ OSError（glob は読めないときも空を返し、録音が無いことと区別できない）。"""
    try:
        return list(directory.iterdir())
    except FileNotFoundError:
        return []


def _read_sha256(path: Path) -> str:
    """録音 1 件の sha256。AUDIO_READ_TIMEOUT_S で打ち切り、TimeoutError（OSError の子。読めない録音と同じ扱いになる）を送出する。

    デーモンのスレッドで読む（サーバーの終了が、止まった読み取りを待たない）。読むだけなので、打ち切った後に終わっても、結果を捨てるだけで済む
    """
    if not _audio_read_slots.acquire(blocking=False):
        raise TimeoutError(f"recording read skipped: all read workers are busy ({path})")
    digest: Future[str] = Future()

    def read() -> None:
        try:
            try:
                value = sha256_file(path)
            finally:
                _audio_read_slots.release()      # 結果より先に返す（次の 1 件が、終わった読み取りの枠を待たない）
        except BaseException as e:
            digest.set_exception(e)
        else:
            digest.set_result(value)
    try:
        threading.Thread(target=read, name="recording-check", daemon=True).start()
    except BaseException:
        _audio_read_slots.release()
        raise
    try:
        return digest.result(timeout=AUDIO_READ_TIMEOUT_S)
    except TimeoutError as e:
        raise TimeoutError(f"recording read timed out: {path}") from e


def _are_registered(directory: Path, registered: RegisteredAudio) -> list[bool]:
    """directory の録音の 1 つずつが、会議の行に登録済みの内容か。一覧・録音を読めなければ（打ち切りを含む）OSError を送出する。"""
    audio = [p for source in ("mic", "system") for p in _listed(directory / source)
             if p.suffix in _AUDIO and p.stem.isascii() and p.stem.isdigit()]
    return [_read_sha256(p) in registered.get((p.parent.name, int(p.stem)), ()) for p in audio]


def _belongs_to(directory: Path, generation: str, registered: RegisteredAudio, ours: list[bool] | None) -> bool:
    """既にある directory の録音が、generation の会議のものだと確かめられるか。確かめられなければ False。

    控えに世代があれば、それで決める。無いとき（退けている間に Chunk の PUT だけが作り直したディレクトリには、控えが無い）は、録音がすべて
    会議の行に登録済みの内容かで決める。古いバックアップから DB を戻すと、行は前の世代に戻るのに、同じ ID で録り直した録音が場所を占めている。
    ours は照合済みの結果（check_before_set_aside）。None なら、要るときにここで照合する
    """
    found = generation_of(directory)
    if found is not None:
        return found == generation
    return all(_are_registered(directory, registered) if ours is None else ours)


def may_write_snapshot(directory: Path, generation: str, registered: RegisteredAudio) -> bool:
    """directory に、generation の会議の控え（meeting.json）を書いてよいか。読めずに確かめられないときも False（記録する）。

    put_back・set_aside と rebuild は、控えの世代を信じて、録音を合わせる・消す・登録する。別の世代の録音がある場所に書くと、その録音をこの会議の
    ものにしてしまう。書いてよいのは、控えが既にこの世代のものか、そこにある録音がすべてこの会議に登録済みの内容のときだけ。後者は控えの世代が違っても
    よい（DB の行だけを失い、ブラウザが登録からやり直して送り直した会議。書かないと、その録音がいつまでも別の世代のものとみなされる）
    """
    try:
        allowed = generation_of(directory) == generation or all(_are_registered(directory, registered))
    except OSError:
        log.exception("could not check the recordings in %s", directory)
        allowed = False
    if not allowed:
        log.warning("meeting.json of generation %r is not written: %s is not known to hold only its recordings", generation, directory)
    return allowed


def check_before_set_aside(recordings_dir: Path, directory: Path, generation: str, registered: RegisteredAudio) -> list[bool] | None:
    """set_aside の判断に要る、directory の録音の照合（_are_registered）。要らなければ、録音を読まずに None。読めなければ OSError を送出する。

    録音をすべて読むので、イベントループの外で、会議の行を消す前に呼ぶ（set_aside と同じ書き込みロックの中）。要るのは、控えが別の世代を示すときと、
    控えから世代が分からず、退けた録音が残っているとき（put_back が合わせてよいかを決める）だけ。ほかのときも読むと、読めない録音のある会議を消せない
    """
    found = generation_of(directory)
    if found == generation or (found is None and not is_set_aside(recordings_dir, generation)):
        return None
    return _are_registered(directory, registered)


def set_aside(recordings_dir: Path, directory: Path, generation: str, registered: RegisteredAudio | None = None,
              ours: list[bool] | None = None) -> None:
    """会議の録音のディレクトリを、消し始める前に退ける。既に無ければ何もしない。失敗したら元のまま OSError を送出する。

    会議の行の削除をコミットする前に、同じ書き込みロックの中で呼ぶ（Chunk の PUT と重ねない）。コミットに失敗したら put_back で戻す。
    directory にあるのが別の世代の録音だけなら、動かさない（この会議の録音ではないので、消さずに残す。退けてあった分だけを discard が消す）。
    ours は check_before_set_aside の結果。None なら、要るときにここで照合する
    """
    try:
        os.lstat(directory)
    except FileNotFoundError:
        return
    if directory.is_symlink():
        # rmtree はリンクを消さない。退けた後に分かっても、会議の行はもう無い
        raise OSError(f"recordings directory is a symbolic link: {directory}")
    if generation_of(directory) not in (None, generation):
        if ours is None:
            ours = _are_registered(directory, registered or {})
        if not any(ours):
            log.warning("%s holds a recording of another generation than %r; it is not deleted", directory, generation)
            return
        if not all(ours):
            # この会議の録音を残したまま、削除に成功したことにはしない。登録していない録音を巻き込んで消すこともしない
            raise OSError(f"recordings directory mixes registered and unknown recordings: {directory}")
    # 前の削除が退けたまま戻せなかった録音が残っていれば、先に合わせる（残したままだと、下の rename が中身のある場所に当たって必ず失敗する）
    # 内容は比べない：書き込みロックの中・イベントループの上で録音を読むことになり、読めない録音のある会議も消せなくなる。重なった録音はどちらも一緒に退ける
    put_back(recordings_dir, directory, generation, registered, ours, compare=False)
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


def put_back(recordings_dir: Path, directory: Path, generation: str, registered: RegisteredAudio | None = None,
             ours: list[bool] | None = None, compare: bool = True) -> None:
    """退けた録音を元へ戻す。戻せなければ、消さずに退けたまま残して記録する（次の起動でもう一度戻す）。

    directory が既にあれば、同じ世代の録音だと確かめられたときだけ合わせる（_belongs_to）。確かめられなければ、どちらも動かさない。
    混ぜると、DB を元に戻しても分けられない。compare は、重なった録音の内容を読んで比べるか（_move_back）
    """
    try:
        entry = _entry(recordings_dir, generation)
        if entry is None:
            return
        if directory.is_dir() and not _belongs_to(directory, generation, registered or {}, ours):
            log.error("recordings of generation %r stay in %s: %s is not known to hold the same recording", generation, entry, directory)
            return
        # 親が無いことがある：Phase 3 への移行は録音の場所を利用者ごと（recordings/local/…）に変えるので、移行の前に落ちた削除を戻す時点では、まだ無い
        directory.parent.mkdir(parents=True, exist_ok=True)
        _move_back(entry, directory, recordings_dir, compare)
    except OSError:
        log.exception("could not put back the recordings of generation %r", generation)


def _same_content(a: Path, b: Path) -> bool:
    """2 つの録音が同じ内容だと確かめられたか。読めなければ（打ち切りを含む）False（記録する）。"""
    try:
        return _read_sha256(a) == _read_sha256(b)
    except OSError:
        log.exception("could not compare %s with %s", a, b)
        return False


def _spare_path(path: Path) -> Path:
    """path の隣の、録音とみなさない、まだ使っていない名前（rename は、あるファイルを黙って上書きする）。"""
    n = 1
    while os.path.lexists(spare := path.with_name(f"{path.name}.{n}{_SPARE}")):
        n += 1
    return spare


def _move_back(source: Path, target: Path, recordings_dir: Path, compare: bool) -> None:
    """source を target へ移す。target が既にあれば、target に無いものを移す。同じ世代の録音だと確かめてから呼ぶ（_belongs_to）。

    退けたまま戻せなかった間に、Chunk の再送（書き戻し）や会議の登録の再送・確定（meeting.json）が、同じ場所を作り直していることがある。
    そのファイルは、受け取った内容を登録済みの sha256 と照合して書いたもの（meeting.json は今の行の内容）なので、退けた方で上書きしない。
    ただし録音は、書いた後に壊れていると、退けた方が無事な唯一の写しになる。同じ内容だと確かめられたときだけ退けた方を消し、違う・読めない・
    比べない（compare が False）ときは、録音とみなさない名前（_spare_path）で隣に残す。meeting.json などは比べずに退けた方を消す。
    ただし、行き先の控えから世代が分からず（壊れているなど）、退けた控えがこの世代のものなら、退けた控えで置き換える
    """
    if not target.is_dir():
        source.rename(target)
        return
    children = sorted(source.iterdir())
    if any(not child.is_dir() and (target / child.name).exists() for child in children):
        # 下で退けた方を消す前に、残す方を同期する。書き込みが rename の後の同期に失敗していると（write_atomic。PUT は 500）、見えていても電源断で
        # 失われうるので、先に消すと両方を失う。同期できなければ OSError で抜け、退けた方は残る（put_back）
        sync_directories(target, recordings_dir)
    for child in children:
        kept = target / child.name
        if child.is_dir():
            _move_back(child, kept, recordings_dir, compare)
        elif not kept.exists():
            child.rename(kept)
        elif child.name == "meeting.json" and generation_of(target) is None and generation_of(source, target.name) == source.name:
            child.replace(kept)      # rename は、Windows では既にあるファイルを置き換えられない
        elif child.suffix not in (*_AUDIO, _SPARE) or (compare and _same_content(child, kept)):
            child.unlink()
        else:
            spare = _spare_path(kept)
            child.rename(spare)
            if compare:
                log.warning("a set-aside recording is not known to be the same as %s; it is kept as %s", kept, spare)
    # 移した先を同期する前に退けた側を消すと、電源断で移動だけが失われ、録音がどちらからも見えなくなりうる。この回に移したものが無くても同期する：
    # 前の回が、移した後の同期に失敗していることがある（退けた側は空で残る）
    sync_directories(target, recordings_dir)
    source.rmdir()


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
            put_back(recordings_dir, directory_of(meeting), entry.name, registered_audio(conn, meeting.id))
    return gone


def settle_deletions(conn: sqlite3.Connection, recordings_dir: Path, directory_of: Callable[[Meeting], Path]) -> None:
    """途中で落ちた・消し終えていない削除の後始末。会議の行が残っていれば録音を directory_of の場所へ戻し、無ければ消す。

    データディレクトリのロックを取った後、要求を受け付ける前に、トランザクションの外で呼ぶ（動いているサーバーの削除と重ねない）。
    片付けられないもの・一覧を読めないとき（権限など）は、記録して残す（起動は止めない）
    """
    try:
        gone = put_back_kept(conn, recordings_dir, directory_of)
    except OSError:
        log.exception("could not list the set-aside recordings; keeping them until the next start")
        return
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
