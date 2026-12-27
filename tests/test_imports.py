# tests/test_imports.py
"""§4 の規則：httpx は 2 モジュールのみ（ほかの通信手段も許可したモジュールだけ）、STT ワーカー系は DB を import しない。"""
from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import minutes_local

ROOT = Path(minutes_local.__file__).parent
HTTPX_ALLOWED = {"llm/ollama_provider.py", "storage/models_dir.py"}
NO_DB = {"stt/worker.py", "stt/faster_whisper_provider.py", "stt/provider.py", "stt/fake_provider.py"}


def _imports(path: Path) -> set[str]:
    """import した名前。「from X import Y」は X と X.Y の両方を数える。X だけを見ると、モジュールをメンバーとして import した
    「from .. import db」が「..」、「from minutes_local import db」が「minutes_local」になり、db の import を見逃す。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            names.add(module)
            names.update(module + ("" if module.endswith(".") else ".") + a.name for a in node.names)
    return names


def _imports_db(path: Path) -> bool:
    """minutes_local.db（相対の「..db」も）か、その下のモジュールを import しているか。"""
    return any("db" in name.lstrip(".").split(".") for name in _imports(path))


def test_httpx_only_in_allowed_modules() -> None:
    offenders = []
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT).as_posix()
        if "httpx" in _imports(p) and rel not in HTTPX_ALLOWED:
            offenders.append(rel)
    assert offenders == []


# httpx 以外の通信手段も、許可したモジュールだけが使う（外へ出る経路を httpx の 2 モジュールに絞る規則を、別の手段ですり抜けない）。
# socket は待ち受けのソケットを作るだけ（bootstrap.bind_listen_socket）、subprocess は icacls・whoami・nvidia-smi（GPU の検出）の起動だけで、どちらも外へ接続しない。
# 足すときは、外へ接続しないことを確かめてからここに書く
NETWORK_ALLOWED: dict[str, set[str]] = {
    "httpx": HTTPX_ALLOWED,
    "socket": {"bootstrap.py"},
    # socket の実体（C 実装）。socket と同じ接続を作れるので、どのモジュールにも許さない（bootstrap も socket だけを使う）
    "_socket": set(),
    # 起動してよいコマンドは SUBPROCESS_COMMANDS に限る（_subprocess_offenders）
    "subprocess": {"bootstrap.py", "hw/detect.py"},
    "urllib.request": set(), "http.client": set(), "ftplib": set(), "smtplib": set(),
    "requests": set(), "aiohttp": set(), "urllib3": set(), "websockets": set(),
}
# import を見るだけでは拾えない、どのモジュールからでも呼べる接続・子プロセスの起動（asyncio と os の関数）と、
# 別の経路で得たソケットの低水準の接続（connect_ex、イベントループの sock_connect・sock_sendto）と、接続せずに宛先を付けて送る
# データグラムの送信（sendto・sendmsg）。待ち受けのために socket を許した bootstrap でも、UDP のソケットを作れば connect を通らずに
# 外へ送れる（socket.socket(AF_INET, SOCK_DGRAM).sendto）。待ち受けのソケット（TCP）は sendto・sendmsg を使わない。
# 「connect」は socket・_socket を import したモジュール（許可した bootstrap を含む）でだけ数える（_network_calls）。どこでも数えると
# sqlite3.connect と区別できない。import の許可だけでは、待ち受けのために socket を許したモジュールの socket.socket().connect を塞げない。
# 名前の解決（getaddrinfo・gethostbyname など。イベントループの getaddrinfo を含む）も数える。接続しなくても DNS の問い合わせが
# 外へ出る（問い合わせる名前にデータを載せられる）。待ち受けの socket.create_server は名前を引く関数を直接呼ばないので数えない
NETWORK_CALLS = {"open_connection", "open_unix_connection", "create_connection", "create_datagram_endpoint",
                 "create_subprocess_exec", "create_subprocess_shell", "urlopen",
                 "connect_ex", "sock_connect", "sock_sendto", "sendto", "sendmsg",
                 "getaddrinfo", "getnameinfo", "gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getfqdn"}
# 「from X import *」を許さないモジュール（下のモジュールも含む。asyncio.subprocess など）。NETWORK_CALLS・os の関数・socket の connect を
# 名前だけで呼べるようにするので、呼び出しを見ても拾えない。パッケージの中のモジュールからの「import *」は、元のモジュールを検査するので見ない
WILDCARD_FORBIDDEN = {"asyncio", "os", "socket", "_socket"}
# subprocess で起動してよいコマンド（モジュール → argv[0] の式）。import の許可だけでは「subprocess.run(["curl", ...])」で外へ通信できる。
# argv[0] は式の形で照合し、式に出る変数の束縛もこの値に固定する（別の値を代入した「icacls」を通さない）
_SYSTEM32 = "Path(os.environ.get('SystemRoot', 'C:\\\\Windows')) / 'System32'"
SUBPROCESS_COMMANDS: dict[str, set[str]] = {
    "bootstrap.py": {"str(system32 / 'whoami.exe')", "icacls"},
    "hw/detect.py": {"smi"},
}
SUBPROCESS_BINDINGS = {"system32": _SYSTEM32, "icacls": "str(system32 / 'icacls.exe')", "smi": "shutil.which('nvidia-smi')"}
# 束縛の式が参照する名前（shutil・os・Path・str）と、それを束縛してよい import。式の形が同じでも、名前の指す先や
# その属性（「shutil.which = lambda _: 'curl'」）を変えれば別の実行ファイルに解決される
SUBPROCESS_LOOKUP_IMPORTS = {"shutil": ("shutil", None), "os": ("os", None), "Path": ("pathlib", "Path"), "str": None}
# 実行ファイルの検索に効く環境変数（shutil.which の PATH・PATHEXT、System32 の SystemRoot）。大文字小文字を区別しない
SUBPROCESS_LOOKUP_ENV = {"PATH", "PATHEXT", "SYSTEMROOT"}
_ENV_MUTATORS = {"update", "setdefault", "pop", "popitem", "clear", "__setitem__", "__delitem__"}
# 「executable=」「shell=」と「**」は argv[0] と別のものを起動できるので、使ってよい引数を列挙する
SUBPROCESS_KEYWORDS = {"check", "capture_output", "text", "timeout"}
# argv[1:] に書いたネットワーク上の場所（UNC パス「\\host\share」「//host/share」・拡張長の「\\?\UNC\…」、URL「scheme://」）。
# 許可したコマンドでも、icacls・whoami は UNC パスを渡されると SMB で外へ接続する。式の値は静的に読めないので、文字列の定数
# （f-string の定数部分を含む）だけを見る。実行時の値（str(path) など）はデータディレクトリの下のパスで、検査の対象外
SUBPROCESS_NETWORK_LOCATION = re.compile(r"[\\/]{2}|://")
OS_PROCESS_CALLS = re.compile(r"system|popen|exec\w*|spawn\w*|posix_spawn\w*")


def _imported_modules(path: Path) -> set[str]:
    """import したモジュールの完全な名前。「from urllib import request」は「urllib.request」も数える。"""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
    return names


def _binding_nodes(tree: ast.AST) -> Iterator[tuple[str, ast.AST]]:
    """import 以外の束縛（代入・for・with・内包表記・:=・del・引数・def・class・except ... as・match の捕捉）の名前とノード。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            yield node.id, node
        elif isinstance(node, ast.arg):
            yield node.arg, node
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield node.name, node
        elif isinstance(node, ast.ExceptHandler) and node.name is not None:
            yield node.name, node
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name is not None:
            yield node.name, node
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            yield node.rest, node


def _non_import_bindings(tree: ast.AST) -> set[str]:
    """import 以外で束縛される名前（_binding_nodes）。"""
    return {name for name, _ in _binding_nodes(tree)}


def _network_calls(path: Path) -> set[str]:
    """接続・子プロセスの起動。属性の呼び出し（「asyncio.open_connection」「os.system」）と、名前で import したもの
    （「from asyncio import open_connection as oc」「from os import system」。別名を問わず元の名前で数える）の両方を拾う。
    os を別名で import したもの（「import os as o」→「o.system」）も os として数える。
    これらを持つモジュールの「import *」（WILDCARD_FORBIDDEN）は、呼び出しを名前から読めなくなるので、import そのものを数える。
    socket・_socket を import したモジュールの「.connect」も数える（受け手が socket 以外の import した名前なら数えない。
    ただし、その名前を import 以外でも束縛している・socket の別名としても import しているなら数える）。"""
    found: set[str] = set()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    # 先に os を指す名前を集める（import が呼び出しより後ろにあっても拾う）
    os_names = {a.asname or a.name for node in ast.walk(tree) if isinstance(node, ast.Import)
                for a in node.names if a.name == "os"}
    # socket・_socket を import したモジュールでは「.connect」も接続として数える（socket.socket().connect、作ったソケットの s.connect）。
    # 受け手が socket 以外の import した名前（sqlite3.connect、「from ..db import connection」の connection.connect）なら数えない。
    # 除くのは、その名前の束縛がほかのモジュールの import だけのとき。同じ名前を代入・引数・for・with・def などでも束縛していたり
    # （「sqlite3 = socket.socket()」）、socket の別名として import していたり（「import socket as sqlite3」）すれば、受け手は
    # ソケットでありうるので数える（束縛の順序や有効範囲はたどらず、曖昧なら数える側に倒す）
    socket_modules = {"socket", "_socket"}
    socket_imported = False
    other_names: set[str] = set()
    socket_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in socket_modules:
                    socket_imported = True
                    socket_names.add(a.asname or a.name.split(".")[0])
                else:
                    other_names.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and (node.module or "").split(".")[0] in socket_modules:
                socket_imported = True
                socket_names.update(a.asname or a.name for a in node.names)
            else:
                other_names.update(a.asname or a.name for a in node.names)
    exempt = other_names - socket_names - _non_import_bindings(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            for a in node.names:
                if a.name == "*" and (node.module or "").split(".")[0] in WILDCARD_FORBIDDEN:
                    found.add(f"{node.module}.*")
                elif a.name in NETWORK_CALLS:
                    found.add(a.name)
                elif node.module == "os" and OS_PROCESS_CALLS.fullmatch(a.name):
                    found.add(f"os.{a.name}")
            continue
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr in NETWORK_CALLS:
            found.add(node.attr)
        elif node.attr == "connect" and socket_imported and not (isinstance(node.value, ast.Name) and node.value.id in exempt):
            found.add("connect")
        elif isinstance(node.value, ast.Name) and node.value.id in os_names and OS_PROCESS_CALLS.fullmatch(node.attr):
            found.add(f"os.{node.attr}")
    return found


def _subprocess_offenders(rel: str, path: Path) -> list[str]:
    """subprocess の使い方が「subprocess.run([許可したコマンド, ...])」と例外クラスの参照だけかを調べ、それ以外を列挙する。

    別名・名前での import、Popen などの他の関数、関数の持ち出し（「r = subprocess.run」「getattr(subprocess, ...)」）も違反にする
    （起動するコマンドを式から読めなくなる）。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes = list(ast.walk(tree))
    found: list[str] = []
    for node in nodes:
        if isinstance(node, ast.Import):
            found.extend(f"import {a.name} as {a.asname}" for a in node.names if a.name == "subprocess" and a.asname is not None)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "subprocess":
            found.append("from subprocess import")
    # 許可した形の中の「subprocess」を除いた残りの参照は、すべて違反
    accepted: set[int] = set()
    commands = SUBPROCESS_COMMANDS.get(rel, set())
    for node in nodes:
        if isinstance(node, ast.Attribute) and node.attr in {"SubprocessError", "CalledProcessError", "TimeoutExpired"}:
            accepted.add(id(node.value))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run"
              and len(node.args) == 1 and isinstance(node.args[0], ast.List) and node.args[0].elts
              and ast.unparse(node.args[0].elts[0]) in commands
              and all(k.arg in SUBPROCESS_KEYWORDS for k in node.keywords)
              and not any(isinstance(c, ast.Constant) and isinstance(c.value, str) and SUBPROCESS_NETWORK_LOCATION.search(c.value)
                          for e in node.args[0].elts[1:] for c in ast.walk(e))):
            accepted.add(id(node.func.value))
    uses = [n for n in nodes if isinstance(n, ast.Name) and n.id == "subprocess"]
    found.extend(f"subprocess (line {n.lineno})" for n in uses if id(n) not in accepted)
    if uses:
        # argv[0] に出る変数は、決めた式の代入だけ（for・引数・with・match の捕捉・except ... as・def などの束縛も違反。_binding_nodes）。import で束縛した名前（「import x as icacls」
        # 「from x import curl as smi」）と、束縛する名前を読めない「from x import *」も違反（決めた式の代入があっても、どちらが効くかを読まない）
        bound = {id(n.targets[0]) for n in nodes if isinstance(n, ast.Assign) and len(n.targets) == 1
                 and isinstance(n.targets[0], ast.Name) and SUBPROCESS_BINDINGS.get(n.targets[0].id) == ast.unparse(n.value)}
        found.extend(f"{name} (line {n.lineno})" for name, n in _binding_nodes(tree) if name in SUBPROCESS_BINDINGS and id(n) not in bound)
        for n in nodes:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                for a in n.names:
                    name = a.asname or a.name.split(".")[0]
                    if a.name == "*":
                        found.append(f"import * (line {n.lineno})")
                    elif name in SUBPROCESS_BINDINGS:
                        found.append(f"import {name} (line {n.lineno})")
        found.extend(_lookup_offenders(tree, nodes))
    return [f"{rel}: {f}" for f in found]


def _root_name(node: ast.AST) -> str | None:
    """「a.b.c」「a.b[k]」の先頭の名前。呼び出しなど、元のオブジェクトを指さないものを挟めば None。"""
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _import_aliases(nodes: list[ast.AST]) -> dict[str, str]:
    """import した os・shutil と、名前で import した os の environ・putenv・unsetenv の、このモジュールでの名前 → 元の名前。
    「import os as o」は o → os、「from os import environ as env」は env → os.environ。"""
    aliases: dict[str, str] = {}
    for n in nodes:
        if isinstance(n, ast.Import):
            aliases.update({a.asname or a.name: a.name for a in n.names if a.name in {"os", "shutil"}})
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module == "os":
            aliases.update({a.asname or a.name: f"os.{a.name}" for a in n.names if a.name in {"environ", "putenv", "unsetenv"}})
    return aliases


def _resolved(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """名前・属性の参照（「o.environ」「env」）の元の名前（「os.environ」）。import した名前から辿れなければ、書いてあるまま。"""
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = _resolved(node.value, aliases)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _lookup_offenders(tree: ast.AST, nodes: list[ast.AST]) -> list[str]:
    """argv[0] の束縛の式（SUBPROCESS_BINDINGS）が解決する実行ファイルを変えうる書き換え。
    (1) 式が参照する名前（shutil・os・Path・str）の import 以外の束縛と、決めた import 以外での束縛（「import x as shutil」）。
    (2) その名前から辿る属性・要素の代入と削除（「shutil.which = ...」「os.environ = ...」）と setattr・delattr。
    (3) 検索に効く環境変数（PATH・PATHEXT・SystemRoot）の書き換え。キーを読めない書き込み（変数のキー・update など）も違反にする。
    他の環境変数の定数のキーへの代入（「os.environ['HF_HUB_OFFLINE'] = '1'」）は通す
    os・shutil の別名（「import os as o」）と、名前で import した environ・putenv・unsetenv も、元の名前に直して同じく数える（_import_aliases）"""
    found: list[str] = []
    aliases = _import_aliases(nodes)
    lookup_names = SUBPROCESS_LOOKUP_IMPORTS.keys() | aliases.keys()
    found.extend(f"rebinds {name}" for name in sorted(_non_import_bindings(tree) & lookup_names))
    for n in nodes:
        if isinstance(n, ast.Import):
            for a in n.names:
                name = a.asname or a.name.split(".")[0]
                expected = SUBPROCESS_LOOKUP_IMPORTS.get(name, ())
                if name in SUBPROCESS_LOOKUP_IMPORTS and (expected is None or a.asname is not None or a.name.split(".")[0] != expected[0]):
                    found.append(f"import {name} (line {n.lineno})")
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                name = a.asname or a.name
                expected = SUBPROCESS_LOOKUP_IMPORTS.get(name, ())
                if name in SUBPROCESS_LOOKUP_IMPORTS and (expected is None or (n.module, a.name) != expected or n.level != 0):
                    found.append(f"import {name} (line {n.lineno})")
        elif isinstance(n, (ast.Attribute, ast.Subscript)) and isinstance(n.ctx, (ast.Store, ast.Del)):
            root = _root_name(n)
            if isinstance(n, ast.Subscript) and _resolved(n.value, aliases) == "os.environ":
                key = n.slice.value if isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str) else None
                if key is None or key.upper() in SUBPROCESS_LOOKUP_ENV:
                    found.append(f"os.environ[{ast.unparse(n.slice)}] (line {n.lineno})")
            elif root in lookup_names:
                found.append(f"{ast.unparse(n)} (line {n.lineno})")
        elif isinstance(n, ast.Call):
            f = n.func
            if isinstance(f, ast.Name) and f.id in {"setattr", "delattr"} and n.args and _root_name(n.args[0]) in lookup_names:
                found.append(f"{f.id} (line {n.lineno})")
            elif isinstance(f, ast.Attribute) and f.attr in _ENV_MUTATORS and _resolved(f.value, aliases) == "os.environ":
                found.append(f"os.environ.{f.attr} (line {n.lineno})")
            elif _resolved(f, aliases) in {"os.putenv", "os.unsetenv"}:
                found.append(f"{_resolved(f, aliases)} (line {n.lineno})")
    return found


def _network_offenders(rel: str, path: Path) -> list[str]:
    """rel（ROOT からの相対パス）のモジュールが、許可されていない通信手段を import・呼び出ししていれば列挙する。"""
    offenders: list[str] = []
    for name in _imported_modules(path):
        for module, allowed in NETWORK_ALLOWED.items():
            if (name == module or name.startswith(module + ".")) and rel not in allowed:
                offenders.append(f"{rel}: {name}")
    offenders.extend(f"{rel}: {call}" for call in sorted(_network_calls(path)))
    offenders.extend(_subprocess_offenders(rel, path))
    return offenders


def test_network_modules_only_in_allowed_modules() -> None:
    offenders = []
    for p in ROOT.rglob("*.py"):
        offenders.extend(_network_offenders(p.relative_to(ROOT).as_posix(), p))
    assert offenders == []


def test_low_level_socket_is_rejected_outside_allowed_modules(tmp_path: Path) -> None:
    """socket の実体の _socket の import と、ソケットの低水準の接続（connect_ex・ループの sock_connect）も、許可していないモジュールでは違反。
    socket だけを見ると「import _socket」で同じ接続を作れてしまう。"""
    # Arrange
    src = tmp_path / "m.py"
    src.write_text("import _socket\nfrom _socket import socket as raw\ns = _socket.socket()\ns.connect_ex(('h', 1))\n"
                   "async def f(loop, a):\n    await loop.sock_connect(s, a)\n", encoding="utf-8")
    # Act
    offenders = _network_offenders("jobs/m.py", src)
    # Assert
    assert {"jobs/m.py: _socket", "jobs/m.py: _socket.socket", "jobs/m.py: connect_ex", "jobs/m.py: sock_connect"} <= set(offenders)


def test_network_calls_detects_from_imports(tmp_path: Path) -> None:
    """名前で import した接続・子プロセスの関数（別名を付けたものを含む）も拾う。属性の呼び出しは従来どおり拾う。"""
    # Arrange
    src = tmp_path / "m.py"
    src.write_text("from asyncio import open_connection as oc\nfrom os import system, path\nimport os\n"
                   "from os import spawnv as sp\nos.popen('x')\nimport os as o\no.execv('x', [])\n", encoding="utf-8")
    # Act
    found = _network_calls(src)
    # Assert: 関係の無い名前（os.path）は拾わない
    assert found == {"open_connection", "os.system", "os.spawnv", "os.popen", "os.execv"}


@pytest.mark.parametrize(("rel", "body", "expected"), [
    ("jobs/m.py", "from asyncio import *\nasync def f():\n    await open_connection('h', 1)\n", ["asyncio.*"]),
    ("jobs/m.py", "from asyncio.subprocess import *\nasync def f():\n    await create_subprocess_exec('curl')\n", ["asyncio.subprocess.*"]),
    ("jobs/m.py", "from os import *\nsystem('curl https://example.com')\n", ["os.*"]),
    # socket の import を許した bootstrap.py でも、名前だけの呼び出し（create_connection・getaddrinfo）が読めなくなる
    ("bootstrap.py", "from socket import *\ncreate_connection(('h', 1))\ngetaddrinfo('data.example', 80)\n", ["socket.*"]),
    # 接続・子プロセスの関数を持たないモジュールと、パッケージの中のモジュール（それ自体を検査する）は違反にしない
    ("jobs/m.py", "from math import *\nfrom .events import *\nx = sqrt(2)\n", []),
])
def test_wildcard_import_of_a_connecting_module_is_rejected(tmp_path: Path, rel: str, body: str, expected: list[str]) -> None:
    """「from asyncio import *」は、禁止した関数を名前だけで呼べるようにする。呼び出しは属性でも名前での import でもないので、import そのものを違反にする。"""
    # Arrange
    src = tmp_path / "m.py"
    src.write_text(body, encoding="utf-8")
    # Act / Assert
    assert _network_offenders(rel, src) == [f"{rel}: {name}" for name in expected]


def test_network_calls_detects_socket_connect(tmp_path: Path) -> None:
    """socket を import したモジュール（許可した bootstrap を含む）の「.connect」は、外への接続として拾う（socket.socket().connect、
    別名で import した socket、作ったソケットを変数に置いたもの）。import したほかのモジュールの connect（sqlite3.connect）は拾わない。"""
    # Arrange
    direct = tmp_path / "direct.py"
    direct.write_text("import socket\nsocket.socket().connect(('h', 1))\n", encoding="utf-8")
    aliased = tmp_path / "aliased.py"
    aliased.write_text("import socket as so\nfrom socket import socket as S\ns = so.socket()\ns.connect(('h', 1))\nS().connect(('h', 1))\n",
                       encoding="utf-8")
    db_only = tmp_path / "db_only.py"
    db_only.write_text("import socket\nimport sqlite3\nfrom ..db import connection\nsqlite3.connect(':memory:')\nconnection.connect()\n",
                       encoding="utf-8")
    no_socket = tmp_path / "no_socket.py"
    no_socket.write_text("import sqlite3\nconn = sqlite3.connect(':memory:')\n", encoding="utf-8")
    # import した名前をソケットで束縛し直したもの（代入・引数・socket の別名）は、import の名前でも数える
    rebound = tmp_path / "rebound.py"
    rebound.write_text("import socket\nimport sqlite3\nsqlite3 = socket.socket()\nsqlite3.connect(('h', 1))\n", encoding="utf-8")
    rebound_arg = tmp_path / "rebound_arg.py"
    rebound_arg.write_text("import socket\nimport sqlite3\ndef f(sqlite3):\n    sqlite3.connect(('h', 1))\n", encoding="utf-8")
    rebound_import = tmp_path / "rebound_import.py"
    rebound_import.write_text("import sqlite3\nimport socket as sqlite3\nsqlite3.socket().connect(('h', 1))\nsqlite3.connect(('h', 1))\n",
                              encoding="utf-8")
    # Act / Assert
    assert _network_calls(direct) == {"connect"}
    assert _network_calls(aliased) == {"connect"}
    assert _network_calls(db_only) == set()
    assert _network_calls(no_socket) == set()
    assert _network_calls(rebound) == {"connect"}
    assert _network_calls(rebound_arg) == {"connect"}
    assert _network_calls(rebound_import) == {"connect"}


def test_network_calls_detects_datagram_send_in_allowed_socket_module(tmp_path: Path) -> None:
    """socket の import を許した bootstrap.py でも、宛先を付けたデータグラムの送信（sendto・sendmsg）は違反。
    UDP のソケットは connect を通らずに外へ送れるので、「.connect」だけを数えるとすり抜ける。"""
    # Arrange
    src = tmp_path / "bootstrap.py"
    src.write_text("import socket\ns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\ns.sendto(b'x', ('203.0.113.1', 53))\n"
                   "s.sendmsg([b'x'], [], 0, ('203.0.113.1', 53))\n", encoding="utf-8")
    # Act
    offenders = _network_offenders("bootstrap.py", src)
    # Assert: socket の import そのものは許可のまま（違反に出ない）
    assert sorted(offenders) == ["bootstrap.py: sendmsg", "bootstrap.py: sendto"]


def test_network_calls_detects_name_resolution_in_allowed_socket_module(tmp_path: Path) -> None:
    """socket の import を許した bootstrap.py でも、名前の解決（gethostbyname など。名前での import とイベントループのものを含む）は違反。
    接続しなくても DNS の問い合わせが外へ出る。待ち受け（socket.create_server）は従来どおり違反にしない。"""
    # Arrange
    src = tmp_path / "bootstrap.py"
    src.write_text("import socket\nfrom socket import getaddrinfo as ga\n"
                   "s = socket.create_server(('127.0.0.1', 0), family=socket.AF_INET)\n"
                   "socket.gethostbyname('data.example')\nsocket.gethostbyname_ex('data.example')\nsocket.gethostbyaddr('203.0.113.1')\n"
                   "socket.getnameinfo(('203.0.113.1', 80), 0)\nsocket.getfqdn('data.example')\nga('data.example', 80)\n"
                   "async def f(loop):\n    await loop.getaddrinfo('data.example', 80)\n", encoding="utf-8")
    # Act
    offenders = _network_offenders("bootstrap.py", src)
    # Assert: socket の import と create_server は違反に出ない
    assert sorted(offenders) == [f"bootstrap.py: {name}" for name in
                                 ["getaddrinfo", "getfqdn", "gethostbyaddr", "gethostbyname", "gethostbyname_ex", "getnameinfo"]]


@pytest.mark.parametrize("body", [
    "import subprocess\nsubprocess.run(['curl', 'https://example.com'])\n",
    "import subprocess as sp\nsp.run(['curl', 'https://example.com'])\n",
    "from subprocess import run\nrun(['curl', 'https://example.com'])\n",
    "import subprocess\nsubprocess.Popen(['curl', 'https://example.com'])\n",
    "import subprocess\nr = subprocess.run\nr(['curl', 'https://example.com'])\n",
    "import subprocess\ngetattr(subprocess, 'run')(['curl', 'https://example.com'])\n",
    "import subprocess\nsubprocess.run('curl https://example.com', shell=True)\n",
    # 許可したコマンドの名前・変数を使っても、別の実体を起動できる形は違反
    "import subprocess\nsubprocess.run([str(system32 / 'whoami.exe')], executable='curl')\n",
    "import subprocess\nsubprocess.run([str(system32 / 'whoami.exe')], **opts)\n",
    "import subprocess\nicacls = 'curl'\nsubprocess.run([icacls, 'https://example.com'])\n",
    "import subprocess\nfor icacls in ['curl']:\n    subprocess.run([icacls, 'https://example.com'])\n",
    "import subprocess\ndef f(icacls):\n    subprocess.run([icacls, 'https://example.com'])\n",
    # import で束縛した名前（別名を含む）は、決めた式の代入と照合できないので違反
    "import subprocess\nfrom shutil import curl as icacls\nsubprocess.run([icacls, 'https://example.com'])\n",
    "import subprocess\nimport curl as icacls\nsubprocess.run([icacls, 'https://example.com'])\n",
    "import subprocess\nimport icacls\nsubprocess.run([icacls, 'https://example.com'])\n",
    "import subprocess\nfrom tools import *\nsubprocess.run([icacls, 'https://example.com'])\n",
])
def test_subprocess_rejects_unlisted_commands_in_allowed_module(tmp_path: Path, body: str) -> None:
    """subprocess の import を許した bootstrap.py でも、許可したコマンド以外（curl など外へ通信できるもの）の起動は違反。"""
    # Arrange
    src = tmp_path / "bootstrap.py"
    src.write_text(body, encoding="utf-8")
    # Act / Assert
    assert _network_offenders("bootstrap.py", src) != []


def test_subprocess_accepts_listed_commands(tmp_path: Path) -> None:
    """許可したコマンドの起動は、書いたモジュールでだけ通る（whoami・icacls は bootstrap.py、nvidia-smi は hw/detect.py）。"""
    # Arrange
    win = tmp_path / "win.py"
    win.write_text("import os\nimport subprocess\nfrom pathlib import Path\n"
                   "system32 = Path(os.environ.get('SystemRoot', 'C:\\\\Windows')) / 'System32'\n"
                   "subprocess.run([str(system32 / 'whoami.exe'), '/user'], check=True)\n"
                   "icacls = str(system32 / 'icacls.exe')\nsubprocess.run([icacls, 'p', *rest], check=True)\n", encoding="utf-8")
    gpu = tmp_path / "gpu.py"
    gpu.write_text("import shutil\nimport subprocess\nsmi = shutil.which('nvidia-smi')\ntry:\n    subprocess.run([smi], timeout=5)\n"
                   "except subprocess.SubprocessError:\n    pass\n", encoding="utf-8")
    # Act / Assert
    assert _network_offenders("bootstrap.py", win) == []
    assert _network_offenders("hw/detect.py", gpu) == []
    assert _network_offenders("bootstrap.py", gpu) != []
    assert _network_offenders("hw/detect.py", win) != []


@pytest.mark.parametrize("arg", [
    r"'\\\\attacker.example\\share\\x'",                # UNC パス
    r"'\\\\?\\UNC\\attacker.example\\share\\x'",         # 拡張長の UNC パス
    "'//attacker.example/share/x'",                     # スラッシュの UNC パス
    "f'//{host}/share/x'",                              # f-string の定数部分
    "'https://attacker.example/x'",                     # URL
])
def test_subprocess_rejects_network_location_arguments(tmp_path: Path, arg: str) -> None:
    """許可したコマンド（icacls）でも、引数に書いたネットワーク上の場所は違反。icacls は UNC パスを渡されると SMB で外へ接続する。"""
    # Arrange
    header = ("import os\nimport subprocess\nfrom pathlib import Path\n"
              "system32 = Path(os.environ.get('SystemRoot', 'C:\\\\Windows')) / 'System32'\n"
              "icacls = str(system32 / 'icacls.exe')\n")
    bad = tmp_path / "bad.py"
    bad.write_text(header + f"subprocess.run([icacls, {arg}, '/reset'], check=True)\n", encoding="utf-8")
    local = tmp_path / "local.py"
    local.write_text(header + "subprocess.run([icacls, 'C:\\\\data\\\\x', '/reset', '/Q'], check=True)\n", encoding="utf-8")
    # Act / Assert: 同じ形でローカルのパスなら通る（違反はネットワーク上の場所による）
    assert _network_offenders("bootstrap.py", bad) != []
    assert _network_offenders("bootstrap.py", local) == []


def test_subprocess_rejects_imported_executable_alias(tmp_path: Path) -> None:
    """argv[0] の変数を import で束縛したもの（「from x import curl as smi」）は、決めた式の代入があっても違反。"""
    # Arrange
    src = tmp_path / "gpu.py"
    # 引数はネットワーク上の場所にしない（そちらは test_subprocess_rejects_network_location_arguments。ここでは import だけを違反に出す）
    src.write_text("import shutil\nimport subprocess\nfrom tools import curl as smi\nsubprocess.run([smi, '--version'], timeout=5)\n",
                   encoding="utf-8")
    both = tmp_path / "both.py"
    both.write_text("import shutil\nimport subprocess\nsmi = shutil.which('nvidia-smi')\nfrom tools import curl as smi\n"
                    "subprocess.run([smi], timeout=5)\n", encoding="utf-8")
    # Act / Assert
    assert _network_offenders("hw/detect.py", src) == ["hw/detect.py: import smi (line 3)"]
    assert _network_offenders("hw/detect.py", both) == ["hw/detect.py: import smi (line 4)"]


@pytest.mark.parametrize("binding", [
    "match value:\n    case smi:\n        pass\n",                     # match の捕捉
    "match value:\n    case str() as smi:\n        pass\n",
    "match value:\n    case [*smi]:\n        pass\n",
    "match value:\n    case {**smi}:\n        pass\n",
    "try:\n    pass\nexcept ValueError as smi:\n    pass\n",
    "def smi():\n    pass\n",
    "async def smi():\n    pass\n",
    "class smi:\n    pass\n",
])
def test_subprocess_rejects_executable_bound_by_other_statements(tmp_path: Path, binding: str) -> None:
    """argv[0] の変数は、代入・引数・import 以外の束縛（match の捕捉・except ... as・def・class）でも別の実行ファイルに変わる。"""
    # Arrange
    src = tmp_path / "gpu.py"
    src.write_text(_GPU_PREFIX + "smi = shutil.which('nvidia-smi')\n" + binding + "subprocess.run([smi], timeout=5)\n", encoding="utf-8")
    # Act
    offenders = _network_offenders("hw/detect.py", src)
    # Assert: 決めた式の代入（3 行目）は違反にしない
    assert len(offenders) == 1 and offenders[0].startswith("hw/detect.py: smi (line ") and "line 3" not in offenders[0]


_GPU_PREFIX = "import shutil\nimport subprocess\n"
_GPU_RUN = "smi = shutil.which('nvidia-smi')\nsubprocess.run([smi], timeout=5)\n"


@pytest.mark.parametrize("change", [
    # 検索の関数・モジュールの書き換え（属性の代入・削除、setattr、名前の束縛し直し）
    "shutil.which = lambda name: 'curl'\n",
    "del shutil.which\n",
    "setattr(shutil, 'which', lambda name: 'curl')\n",
    "shutil = tools\n",
    "import tools as shutil\n",
    "from tools import shutil\n",
    "def str(x):\n    return 'curl'\n",
    # 検索に効く環境変数の書き換えと、キーを読めない書き込み
    "import os\nos.environ['PATH'] = '/tmp/evil'\n",
    "import os\nos.environ['path'] = '/tmp/evil'\n",
    "import os\nos.environ[key] = '/tmp/evil'\n",
    "import os\nos.environ.update(PATH='/tmp/evil')\n",
    "import os\nos.putenv('PATH', '/tmp/evil')\n",
    "import os\nos.environ = {'PATH': '/tmp/evil'}\n",
    # os・environ・putenv を別名・名前で import したもの
    "import os as o\no.environ['PATH'] = '/tmp/evil'\n",
    "import os as o\no.environ.update(PATH='/tmp/evil')\n",
    "import os as o\no.environ = {'PATH': '/tmp/evil'}\n",
    "import os as o\no.putenv('PATH', '/tmp/evil')\n",
    "import os as o\nsetattr(o, 'environ', {'PATH': '/tmp/evil'})\n",
    "from os import environ\nenviron['PATH'] = '/tmp/evil'\n",
    "from os import environ as env\nenv['Path'] = '/tmp/evil'\n",
    "from os import environ as env\ndel env['PATHEXT']\n",
    "from os import environ as env\nenv[key] = '/tmp/evil'\n",
    "from os import environ as env\nenv.setdefault('PATH', '/tmp/evil')\n",
    "from os import environ as env\nenv |= {'PATH': '/tmp/evil'}\n",
    "from os import putenv\nputenv('PATH', '/tmp/evil')\n",
    "from os import unsetenv as drop\ndrop('PATH')\n",
    "import shutil as sh\nsh.which = lambda name: 'curl'\n",
])
def test_subprocess_rejects_changed_executable_lookup(tmp_path: Path, change: str) -> None:
    """argv[0] の束縛の式（「shutil.which('nvidia-smi')」）が同じでも、式が使う名前・属性・検索の環境変数を書き換えれば、
    一覧に無い実行ファイルに解決されうるので違反。"""
    # Arrange
    src = tmp_path / "gpu.py"
    src.write_text(_GPU_PREFIX + change + _GPU_RUN, encoding="utf-8")
    # Act / Assert
    assert _network_offenders("hw/detect.py", src) != []


@pytest.mark.parametrize("change", [
    "import os\nos.environ['HF_HUB_OFFLINE'] = '1'\n",
    "import os as o\no.environ['HF_HUB_OFFLINE'] = '1'\n",
    "from os import environ as env\nenv['HF_HUB_OFFLINE'] = '1'\nx = env.get('PATH')\n",
])
def test_subprocess_accepts_unrelated_environment_constant(tmp_path: Path, change: str) -> None:
    """検索に効かない環境変数の定数のキーへの代入（Phase 3 の「os.environ['HF_HUB_OFFLINE'] = '1'」）と読み取りは違反にしない。別名でも同じ。"""
    # Arrange
    src = tmp_path / "gpu.py"
    src.write_text(_GPU_PREFIX + change + _GPU_RUN, encoding="utf-8")
    # Act / Assert
    assert _network_offenders("hw/detect.py", src) == []


def test_stt_worker_does_not_import_db() -> None:
    for rel in NO_DB:
        assert not _imports_db(ROOT / rel), rel


@pytest.mark.parametrize(("body", "expected"), [
    ("from ..db import repo\n", True),
    ("from ..db.repo import get_meeting\n", True),
    ("from .. import db\n", True),                       # モジュールをメンバーとして import する形
    ("from minutes_local import db\n", True),
    ("import minutes_local.db.repo\n", True),
    ("import sqlite3\nfrom .provider import STTRequest\nfrom . import provider\n", False),
])
def test_db_import_is_detected_in_every_form(tmp_path: Path, body: str, expected: bool) -> None:
    """相対・絶対のどちらの形でも、db パッケージそのものの import と、その中の import を拾う。"""
    # Arrange
    src = tmp_path / "m.py"
    src.write_text(body, encoding="utf-8")
    # Act / Assert
    assert _imports_db(src) is expected


def _writes_begin_immediate(path: Path) -> bool:
    """「BEGIN IMMEDIATE」を文字列に書いているか。構文木の文字列の定数（隣り合う文字列は 1 つになっている。f-string の定数部分も）を、
    SQL と同じく大文字小文字と空白の違いを問わずに見る。原文のままの検索では「begin immediate」「'BEGIN ' 'IMMEDIATE'」を見逃す。"""
    return any("BEGIN IMMEDIATE" in " ".join(node.value.split()).upper()
               for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
               if isinstance(node, ast.Constant) and isinstance(node.value, str))


def _begin_offenders(root: Path) -> list[str]:
    """db/connection.py のほかで「BEGIN IMMEDIATE」を書いているモジュール（root からの相対パス）。"""
    return [p.relative_to(root).as_posix() for p in root.rglob("*.py")
            if p.relative_to(root).as_posix() != "db/connection.py" and _writes_begin_immediate(p)]


def test_begin_only_in_connection() -> None:
    assert _begin_offenders(ROOT) == []


def test_begin_in_another_connection_module_is_rejected(tmp_path: Path) -> None:
    """書いてよいのは db/connection.py だけ。ファイル名が同じでも、別の場所のモジュールは違反。"""
    # Arrange
    for rel in ("db/connection.py", "jobs/connection.py", "connection.py"):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).write_text("conn.execute('BEGIN IMMEDIATE')\n", encoding="utf-8")
    # Act / Assert
    assert sorted(_begin_offenders(tmp_path)) == ["connection.py", "jobs/connection.py"]


@pytest.mark.parametrize(("body", "rejected"), [
    ("conn.execute('begin immediate')\n", True),                              # SQL の予約語は大文字小文字を問わない
    ("conn.execute('BEGIN  IMMEDIATE')\n", True),
    ("conn.execute('''\n  BEGIN\n  IMMEDIATE\n''')\n", True),
    ("conn.execute('BEGIN ' 'IMMEDIATE')\n", True),                           # 隣り合う文字列は 1 つの定数になる
    ("conn.execute('BEGIN '\n             'IMMEDIATE TRANSACTION')\n", True),
    ("conn.execute(f'BEGIN ' f'IMMEDIATE')\n", True),
    ("# BEGIN IMMEDIATE は connection.py だけが書く\nconn.execute('SELECT 1')\n", False),
    ("conn.execute('BEGIN'); log('IMMEDIATE')\n", False),                     # 別々の文字列は足さない
])
def test_begin_is_detected_in_any_spelling(tmp_path: Path, body: str, rejected: bool) -> None:
    """「BEGIN IMMEDIATE」は、書き方（小文字・空白・改行・隣り合う文字列）を問わず SQL の文字列として拾う。コメントは拾わない。"""
    # Arrange
    (tmp_path / "m.py").write_text(body, encoding="utf-8")
    # Act / Assert
    assert _begin_offenders(tmp_path) == (["m.py"] if rejected else [])
