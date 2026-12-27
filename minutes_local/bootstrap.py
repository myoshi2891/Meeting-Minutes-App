# minutes_local/bootstrap.py
"""AppContext の組み立て。テストは Provider を差し替えて同じ関数を使う。基本設計 §5.3。"""
from __future__ import annotations

import csv
import os
import re
import secrets
import socket
import subprocess
import sys
from pathlib import Path

from .config import Settings
from .db import repo
from .db.connection import Database
from .db.migrate import migrate
from .hw import tiers
from .hw.detect import Hardware, detect
from .jobs.context import AppContext
from .jobs.selection import select_models
from .llm.provider import SummaryProvider
from .stt.executor import InlineExecutor, PoolExecutor, STTExecutor
from .stt.provider import STTProvider
from .storage.files import sync_directories
from .storage.models_dir import silero_model_path
from .vad.provider import VADProvider


def rotate_token(path: Path) -> str:
    """32 バイトの乱数トークンを作り直して 0600 で書く。`serve` が起動のたびに呼ぶ（Phase 1 §4.3 の短命性）。

    作成時点から 0600 にする（write_text の後で chmod すると、その間だけ他者が読める）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_hex(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        # 既存ファイルの権限が緩かった場合も締める。Windows の Python 3.12 以前には fchmod がないのでパスで行う
        if hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        else:
            os.chmod(path, 0o600)
        rest = token.encode("ascii")
        while rest:      # os.write は途中までしか書かないことがある。全部書けるまで続け、失敗（ディスク満杯など）は送出する
            rest = rest[os.write(fd, rest):]
        os.fsync(fd)
    finally:
        os.close(fd)
    return token


def bind_listen_socket(host: str, port: int) -> socket.socket:
    """待ち受けポートを確保する。`serve` はこれが成功してからトークンを作り直す。

    先にトークンを書くと、ポートが使用中で起動に失敗したとき、動いている既存のサーバーが受け付けるトークンと
    ファイル（`python -m minutes_local token` の表示）が食い違う。確保できなければ OSError（EADDRINUSE など）を送出する。
    """
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    return socket.create_server((host, port), family=family)


def read_token(path: Path) -> str | None:
    """現在のトークン。`token` コマンド用。サーバーを一度も起動していなければ None。"""
    if not path.is_file():
        return None
    return path.read_text(encoding="ascii").strip() or None


class UnsafeWindowsPythonError(RuntimeError):
    """Windows で mkdir(mode=0o700) が新しいディレクトリの ACL を締めない Python の版で起動しようとした（require_windows_mkdir_acl）。"""


def require_windows_mkdir_acl(platform: str | None = None, version: tuple[int, int, int, str, int] | None = None) -> None:
    """Windows では、mkdir(mode=0o700) が新しいディレクトリを作成の瞬間から現在のユーザーと管理者（SYSTEM・Administrators）だけに開く
    ACL にする Python（3.11 は 3.11.10 の正式版から、3.12 は 3.12.4 の正式版から、3.13 は先行版の 3.13.0b1 から。CVE-2024-4030）でなければ
    UnsafeWindowsPythonError を投げる。

    それより前の版は Windows で mode を無視し、データディレクトリは restrict_to_current_user で締めるまで親の ACL を継承して、
    他の利用者から開ける（確認項目書 AU-02）。CLI（__main__.main）がデータディレクトリに触れる前に呼ぶ。
    Windows 以外は mode が効くので確かめない。pyproject.toml の requires-python で版を上げないのは、修正を版を変えずに
    取り込むディストリビューションの Python（Debian 12 の 3.11.2・Ubuntu 24.04 の 3.12.3 など）まで締め出すため。
    version は sys.version_info と同じ (major, minor, micro, releaselevel, serial)。先行版は版の番号が正式版と同じ（3.11.10rc1 は
    (3, 11, 10, "candidate", 1)、3.13.0a1〜a6 は (3, 13, 0, "alpha", …)）なので、リリースレベルまで比べないと通してしまう。境目も
    (3, 11, 10, "final", 0) のように 5 つ組で書く。3 つ組の (3, 11, 10) と比べると、前が同じで短いタプルが小さいとみなされ、
    3.11.10rc1・3.12.4rc1 が境目以上になって通る。releaselevel は文字列の順（"alpha" < "beta" < "candidate"
    < "final"）がそのまま版の順になる。引数を省くと実行中の sys.platform・sys.version_info を使う（テストは明示して渡す）
    """
    platform = sys.platform if platform is None else platform
    if version is None:
        info = sys.version_info
        version = (info.major, info.minor, info.micro, info.releaselevel, info.serial)
    if not platform.startswith("win"):
        return
    if (version < (3, 11, 10, "final", 0) or (3, 12, 0, "alpha", 0) <= version < (3, 12, 4, "final", 0)
            or (3, 13, 0, "alpha", 0) <= version < (3, 13, 0, "beta", 1)):
        major, minor, micro, level, serial = version
        found = f"{major}.{minor}.{micro}" + ("" if level == "final" else f" ({level} {serial})")
        raise UnsafeWindowsPythonError(
            f"Python {found} on Windows does not restrict new directories created with mode 0o700 (CVE-2024-4030). "
            "Use Python 3.11.10 or later, 3.12.4 or later, or 3.13.0b1 or later.")


def restrict_to_current_user(path: Path) -> None:
    """ディレクトリを現在の OS ユーザーだけが使えるようにする（録音・トークン・DB を置く）。

    Unix は 0700。Windows の os.chmod は読み取り専用属性しか変えず ACL に効かないので、icacls で設定する。
    1. 先にルートの継承を外し（/inheritance:r）、現在のユーザーの SID にだけフルコントロールを与える（(OI)(CI) で配下へ継承）。
       ここから後の操作は権限を狭める方向だけになる。
    2. 既存の配下を 1 件ずつ /reset で継承に戻す（ディレクトリは /T で再帰、ファイルは単体）。/inheritance:r は
       継承した ACE しか外さず、他の主体へ明示的に与えた ACE が配下に残るため（Windows は既定で走査チェックを省くので、
       配下のファイルは親を読めなくてもパス指定で開ける）。戻した配下はルートの SID の ACE だけを継承する。
       ルートには /reset も再帰の操作もかけない。かけると親の継承が戻り、失敗・中断したときに前より緩い状態で残る。
    /C（エラーを無視して続行）は付けない。1 つでも設定できなければ例外にする（1 が失敗すれば配下に触らない。2 の途中で
    止まってもルートは締めたまま）。ルート自身に他の主体への明示 ACE が付いていれば残るが、サーバーが作ったディレクトリに
    それを付けられるのは所有者か管理者だけで、その相手には ACL を掃除しても防げない。
    付与先を名前や Administrators でなくトークンのユーザー SID にするのは、管理者として昇格して起動しても
    付与先が変わらず、昇格せずに起動したときに本人が締め出されないため（昇格時の既定の所有者は Administrators になりうる）。
    ACL を設定できなければ例外で起動を止める（緩い権限のまま録音を置かない）。
    """
    if not sys.platform.startswith("win"):
        os.chmod(path, 0o700)
        return
    system32 = Path(os.environ.get("SystemRoot", "C:\\Windows")) / "System32"
    # PATH 上の同名の実行ファイルを拾わないよう、System32 の絶対パスで呼ぶ
    out = subprocess.run([str(system32 / "whoami.exe"), "/user", "/fo", "csv", "/nh"],
                         check=True, capture_output=True, text=True).stdout
    row = next(csv.reader([out.strip()]), [])
    sid = row[1] if len(row) == 2 else ""
    if not re.fullmatch(r"S-1-\d+(-\d+)+", sid):
        raise RuntimeError(f"cannot determine current user SID: {out.strip()!r}")
    icacls = str(system32 / "icacls.exe")
    subprocess.run([icacls, str(path), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                   check=True, capture_output=True, text=True)
    for entry in sorted(os.scandir(path), key=lambda e: e.name):
        recurse = ["/T"] if entry.is_dir(follow_symlinks=False) else []
        subprocess.run([icacls, entry.path, "/reset", *recurse, "/Q"], check=True, capture_output=True, text=True)


def create_data_dir(data_dir: Path) -> None:
    """データディレクトリを（無ければ親ごと）作り、それを載せている親を同期する。

    作成の瞬間から 0700（restrict_to_current_user で締めるまでの間も、umask どおりの権限で開けない。
    確認項目書 AU-02）。Windows では mode=0o700 が、作成したディレクトリを作成の瞬間から現在のユーザーと管理者（SYSTEM・Administrators）
    だけに開く ACL にする（Python 3.11.10・3.12.4・3.13.0b1 から。CVE-2024-4030。それより前の版は mode を無視して親の ACL を継承するので、
    __main__.main が require_windows_mkdir_acl で起動を断る）。既存のディレクトリと、付与先をユーザー SID だけに絞るのは
    restrict_to_current_user。
    録音の書き込み（write_atomic）が同期するのはデータディレクトリまでなので、親を同期しないと、保存の成功を返した録音ごと電源断で消えうる。
    既にあっても毎回同期する（前の起動が、作った後の同期に失敗していることがある）。書き込めない祖先には何も作れないので飛ばす
    （読めない祖先を開こうとすると、起動できなくなる）
    """
    data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for parent in data_dir.resolve().parents:
        if os.access(parent, os.R_OK | os.W_OK):
            sync_directories(parent, parent)


def acquire_data_dir_lock(data_dir: Path) -> int | None:
    """データディレクトリを使う serve を 1 つに限る。取れたらロックを持つ fd、他の serve が持っていれば None。

    ポートの確保だけでは、別のポートで起動した 2 つ目の serve が同じデータディレクトリのトークンを作り直し、
    動いている 1 つ目のサーバーのトークンと `token` の表示が食い違う（DB のジョブも 2 つのプロセスが取り合う）。
    fd はサーバーが動いている間閉じずに持つ。プロセスが終われば OS がロックを外す（ファイルは消さない）。
    """
    create_data_dir(data_dir)
    fd = os.open(data_dir / "serve.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if sys.platform.startswith("win"):
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


async def build_context(settings: Settings, *, stt_provider: STTProvider | None = None,
                        vad_provider: VADProvider | None = None, llm_provider: SummaryProvider | None = None,
                        hardware: Hardware | None = None) -> AppContext:
    create_data_dir(settings.data_dir)
    restrict_to_current_user(settings.data_dir)   # 録音・トークン・DB を置く。他の OS ユーザーに読ませない
    db = Database(settings.db_path)
    migrate(db)
    with db.read() as conn:
        settings = settings.with_overrides(repo.get_settings(conn))

    hw = hardware or detect(settings.data_dir)

    if llm_provider is None:
        from .llm.ollama_provider import OllamaProvider
        th = settings.thresholds
        # 区分は select_models と同じ規則で決める（Provider はモデルの一覧を取るのに要るので、選定より先に作る）
        read_timeout_s = th.llm_read_timeout_cpu_s if tiers.classify(hw) == "cpu_only" else th.llm_read_timeout_s
        llm_provider = OllamaProvider(settings.ollama_base_url, th.llm_connect_timeout_s, read_timeout_s)
    # None = 届かない（Ollama 未起動）、[] = 届くがモデルがない。起動は止めず、後で選び直す（jobs/selection.py）
    listed = await llm_provider.list_models()
    models = select_models(settings, hw, listed or [], listed is not None)

    stt: STTExecutor = InlineExecutor(stt_provider) if stt_provider is not None else PoolExecutor(models.max_concurrent_stt)

    vad: VADProvider | None = vad_provider
    if vad is None:
        p = silero_model_path(settings.models_dir)
        if p is not None:
            th = settings.thresholds
            try:
                from .vad.silero_provider import SileroVADProvider
                vad = SileroVADProvider(p, th.vad_threshold, th.vad_min_speech_ms, th.vad_min_voiced_ms)
            except ImportError:
                # モデルは置いてあるが onnxruntime（extras の stt / cuda）が入っていない。起動を止めず、未配置と同じく
                # ブラウザ側の VAD で進める（doctor の vad 行に NOT INSTALLED と出る）
                vad = None

    return AppContext(settings=settings, db=db, hardware=hw, models=models, stt=stt, vad=vad, llm=llm_provider)
