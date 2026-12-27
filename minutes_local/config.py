# minutes_local/config.py
"""サーバー設定。既定値 → 環境変数 → settings テーブル の順で上書きする。"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


def _default_data_dir_base() -> str | None:
    """default_data_dir の元にする環境変数の値（Path にする前の文字列）。macOS・未設定・空なら None。"""
    if sys.platform == "darwin":
        return None
    return os.environ.get("LOCALAPPDATA" if sys.platform.startswith("win") else "XDG_DATA_HOME") or None


def default_data_dir() -> Path:
    """OS 別の利用者データディレクトリ（Phase 1 §13）。クラウド同期対象になりやすい場所は避ける。"""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "minutes-local"
    base = _default_data_dir_base()
    if base:
        return Path(base) / "minutes-local"
    if sys.platform.startswith("win"):
        return Path.home() / "minutes-local"
    return Path.home() / ".local" / "share" / "minutes-local"


@dataclass(frozen=True)
class Thresholds:
    """基本設計 §11〜§13 のしきい値。固定仕様ではなく設定値。"""
    vad_threshold: float = 0.5
    vad_min_speech_ms: int = 250
    vad_min_voiced_ms: int = 500
    overlap_ms: int = 3000
    merge_window_ms: int = 3500
    merge_time_overlap_ratio: float = 0.5
    merge_text_similarity: float = 0.8
    merge_containment_min_ratio: float = 0.3
    merge_containment_max_ratio: float = 0.95
    confidence_dim_below: float = 0.4
    stt_timeout_factor_gpu: int = 10
    stt_timeout_factor_cpu: int = 60
    llm_connect_timeout_s: float = 10.0
    llm_read_timeout_s: float = 600.0
    llm_read_timeout_cpu_s: float = 1800.0   # GPU の無い区分（cpu_only）。基本設計 §12.2
    llm_ctx_fill_ratio: float = 0.6


# Runner の本数（max_concurrent_stt）の上限。音声の読み取りの枠（jobs.handlers.CHUNK_READ_MAX_WORKERS = 8）より小さくする。
# 普段同時に読むのは Runner の数までなので、全 Runner が読んでいても、止まった読み取りが占める分の枠が残る。
# 既定の選定（hw.tiers.max_concurrent_stt）は 2 まで。settings テーブルの 1〜上限の外の値は with_overrides が捨てる
MAX_CONCURRENT_STT_LIMIT = 4


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=default_data_dir)
    bind_host: str = "127.0.0.1"
    port: int = 43117
    ollama_base_url: str = "http://127.0.0.1:11434"
    language: str = "ja"              # "ja" | "en" | "auto"
    stt_model: str | None = None      # None = ハードウェア検出の推奨
    llm_model: str | None = None
    max_concurrent_stt: int | None = None
    live_stt_enabled: bool = False    # Phase 3
    vad_sampling_ratio: float = 0.0   # §13.2 無音 Chunk のサンプリング STT（既定オフ）
    web_dir: Path | None = None       # ブラウザアプリのビルド出力（index.html を含む）。None なら配信しない（§21.1）
    thresholds: Thresholds = field(default_factory=Thresholds)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "minutes.sqlite"

    @property
    def recordings_dir(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def token_path(self) -> Path:
        return self.data_dir / "token"

    def with_overrides(self, values: dict[str, Any]) -> "Settings":
        """settings テーブルの値で上書きする。未知キーは無視し、型が合わないもの・範囲外か真偽値の max_concurrent_stt は捨てる。"""
        allowed = {
            "language": str, "stt_model": (str, type(None)), "llm_model": (str, type(None)),
            "max_concurrent_stt": (int, type(None)), "live_stt_enabled": bool,
            "vad_sampling_ratio": float, "ollama_base_url": str,
        }
        kwargs: dict[str, Any] = {}
        for key, expected in allowed.items():
            if key in values and isinstance(values[key], expected):
                kwargs[key] = values[key]
        # 範囲外の Runner の本数は捨てる（MAX_CONCURRENT_STT_LIMIT。0・負は Runner が無くなり、上限超えは読み取りの枠を使い切る）。
        # bool は int の派生型で上の isinstance を通るので、範囲を見る前に捨てる（True を 1 本として受け付けない）
        concurrent = kwargs.get("max_concurrent_stt")
        if isinstance(concurrent, bool) or (isinstance(concurrent, int) and not 1 <= concurrent <= MAX_CONCURRENT_STT_LIMIT):
            del kwargs["max_concurrent_stt"]
        return replace(self, **kwargs)


# ネットワーク上の場所（UNC パス「\\host\share」「//host/share」・拡張長の「\\?\UNC\…」、URL「scheme://」）。
# 拡張長・デバイスの名前空間のローカルのドライブ（「\\?\C:\…」「\\.\C:\…」）は除く。
# URL の scheme は 2 文字以上に限る（1 文字にすると Windows のドライブ文字の「C://minutes」を URL とみなして拒否する。1 文字の scheme は登録されていない）
_NETWORK_DATA_DIR = re.compile(r"^(?:[\\/]{2}(?![?.][\\/][A-Za-z]:)|[A-Za-z][A-Za-z0-9+.-]+://)")


class NetworkDataDirError(ValueError):
    """データディレクトリ（MINUTES_DATA_DIR、無ければ既定）がネットワーク上の場所を指している。"""


def settings_from_env(base: Settings | None = None) -> Settings:
    """環境変数で上書きする。使うデータディレクトリがネットワーク上の場所なら NetworkDataDirError（どのコマンドも起動しない）。

    データディレクトリを作る・開く（mkdir・SQLite）と、Windows の ACL の設定（build_context の restrict_to_current_user が
    icacls に渡す）が、UNC パスなら SMB で外へ接続する（設計書 §4.4 Zero External Data Egress）。build_context より前のここで拒否する。
    MINUTES_DATA_DIR が無いときの既定（default_data_dir。Windows の LOCALAPPDATA・XDG_DATA_HOME から作る）も同じく確かめる
    （リダイレクトされたプロファイルなどで UNC パスになる）。MINUTES_DATA_DIR も既定の元の環境変数も Path にする前の文字列で確かめる
    （POSIX の Path は「smb://host」の「//」を 1 つに縮め、URL の形を見分けられなくなる）。
    ネットワークドライブに割り当てたドライブ文字（「Z:\」）は文字列から見分けられないので対象外
    """
    s = base or Settings()
    data_dir = os.environ.get("MINUTES_DATA_DIR")
    port = os.environ.get("MINUTES_PORT")
    kwargs: dict[str, Any] = {}
    if data_dir:
        if _NETWORK_DATA_DIR.match(data_dir):
            raise NetworkDataDirError(f"MINUTES_DATA_DIR must be a local path, not a network location: {data_dir!r}")
        kwargs["data_dir"] = Path(data_dir)
    else:
        # 既定のままなら、元の環境変数を Path にする前の文字列でも確かめる（XDG_DATA_HOME=smb://host/share は Path で smb:/host/… になる）
        raw = _default_data_dir_base() if s.data_dir == default_data_dir() else None
        shown = raw if raw is not None and _NETWORK_DATA_DIR.match(raw) else str(s.data_dir)
        if _NETWORK_DATA_DIR.match(shown):
            raise NetworkDataDirError(f"the default data directory must be a local path, not a network location: {shown!r}. Set MINUTES_DATA_DIR to a local path")
    if port and port.isdigit():
        kwargs["port"] = int(port)
    web_dir = os.environ.get("MINUTES_WEB_DIR")
    if web_dir:
        kwargs["web_dir"] = Path(web_dir)
    return replace(s, **kwargs)
