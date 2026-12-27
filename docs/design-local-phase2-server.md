# 議事録Webアプリケーション Phase 2 詳細設計書 ── サーバー側（Python）

**対象:** 常駐サーバー `minutes-local`（FastAPI + SQLite + faster-whisper + Silero VAD + Ollama HTTP）の実装コードとテストコード。
**上位文書:** Phase 2 基本設計書（`docs/design-local-phase2.md`）。本書は基本設計の §7〜§15 を実装粒度に展開する。基本設計の DDL（§8）・API 契約（§14）・状態遷移（§9）は変更せず再掲する。
**対となる文書:** Phase 2 詳細設計書 ── ブラウザ側（`docs/design-local-phase2-client.md`）。
**配置:** `docs/design-local-phase2-server.md`（2026-11-12 にリポジトリ直下から `docs/` 配下へ移行）。
**設計方針:** Local-First / Zero External Data Egress / Recording-First / Fault-Tolerant / At-Least-Once / Hardware-Aware Degradation。v4.0 の Recording is Source of Truth と Invariant 1〜10 を継承する。
**実装状態:** 2026-12-23 に `__main__.py` 以外を `minutes_local/`・`tests/` へ並置した（§1.2 の 1・2）。動いているサーバーは今も Phase 1 の `phase1.py`。本書のコードブロックを変えたらリポジトリのファイルにも同じ変更を当てる（照合は `design-doc-sync` スキルのスクリプトに本書を渡す）。
**検証状態:** 本書のコードブロック（62 ファイル：`pyproject.toml`・実装 48・テスト 13）はパッケージとして抽出でき、Fake Provider による pytest 1,081 件が Python 3.11.17・3.12・3.14.7 + FastAPI + pydantic v2 で全件通過し、pyflakes の指摘もないことを確認している（2026-12-28、§23。numpy の無い環境では、Silero の呼び出しの 5 件を skip する）。再現は、3.12 が `scripts/verify-design-docs.sh server`、3.11.17 と 3.14.7 が §23.1「ほかの Python の版で確かめる」の手順。実モデル（faster-whisper / Silero / Ollama）は実行していない。Fake Provider のテストが通らない経路（実行デバイスの選定、faster-whisper の呼び出し、プロセスプールの作り直し、起動後のモデルの選び直し、モデルの取得、Silero の集計、Ollama の HTTP、SSE の keepalive）は §23.8.2 がスタブと実プロセスで確かめる。本書のコードを変えたら同じスクリプトを通す。Phase 3 サーバー設計書は本書のファイルを全文で差し替えているので、**本書を変えたら Phase 3 側の同じファイルにも同じ変更を当てる**（スクリプトが Phase 3 も続けて検証する）。

---

停止理由の追加契約（Phase 1 §12）を継承する。`stopReason` / `stopDetectedAtEpochMs` は対で省略可能、既存会議は未記録のまま保持し、最初の確定値を上書きしない。`mic_ended` は音声トラック終了の観測であり物理切断の断定ではない。

# 1. 目的と範囲

基本設計 §1 のゴール「finalize 済み会議が、外部への通信なしに、利用者のマシン上だけで確定 transcript と AI 議事録になる」を、サーバー側で実装着手可能な粒度に落とす。

| 範囲 | 内容 |
| --- | --- |
| 含む | `minutes_local` パッケージ全体：設定、DB 接続とマイグレーション、リポジトリ、ハードウェア検出、ファイル入出力、ジョブ実行基盤、STT / VAD / Merger / LLM の各パイプライン、API、CLI、テスト |
| 含む | Phase 1 §12 の API 契約の本実装（Phase 1 では最小スタブだった） |
| 含まない | ブラウザ側コード（対となる文書）、Phase 3（Live STT / 話者分離 / FLAC / LAN 共有） |
| 含まない | 実モデルの精度・速度の評価（基本設計 §6 の実測項目） |

## 1.1 本書が確定するもの

* Python モジュールごとの公開インターフェース（関数シグネチャ・pydantic モデル）
* SQLite への読み書きの経路（書き込みは 1 接続、ワーカーは DB を触らない）
* ジョブ実行のループ・lease・heartbeat・Sweeper の具体的なコード
* Provider 抽象と Fake Provider（テストの決定性を担保する）
* 7 段の要約検証のコード
* pytest による受入テスト

## 1.2 既存の Phase 1 サーバー実装からの移行

リポジトリには Phase 1 の実機確認用サーバーが既にある（`minutes_local/phase1.py` 1 ファイル、`minutes_local/__main__.py`、`server_tests/test_phase1_api.py` 12 件、`pyproject.toml` の名前は `minutes-local-phase1`）。本書の実装はこれを**置き換える**。Step 2-a（§25）で次の順に行う。

**進み具合（2026-12-23）：** 1・2 は済み。3 以降は既定の起動方法とデータの場所が変わるので、利用者の承認を得てから行う。

| # | 作業 | 完了の確かめ方 |
| --- | --- | --- |
| 1 | 本書のパッケージ構成（`minutes_local/api/` ほか）を `phase1.py` と並べて追加する。この時点では `phase1.py` と `__main__.py` を変えない | 既存の `server_tests` 12 件が通ったまま |
| 2 | `tests/`（本書 §23）を追加し、`pyproject.toml` を §2 の内容にする（依存に `httpx`・`psutil`、dev に `pytest-asyncio`）。3 までの間は `testpaths = ["server_tests", "tests"]` とし、3 を前提にする 5 件（下の注）を `addopts` の `--deselect` で除く | 除いた 5 件（12 ケース）のほかは `tests/` が全件通る。`server_tests` 12 件も通ったまま |
| 3 | `__main__.py` を §22 の CLI に差し替え、`phase1.py` と `server_tests/` を削除し、`minutes_local/__init__.py` を空にする。`pyproject.toml` の `testpaths` を `["tests"]` にして `addopts` を消す | `server_tests` の 12 件の内容は `tests/test_phase1_server_compat.py` に移してある（§23.3.1 の対応表）。削除後に `pytest` が全件通る |
| 4 | 実データでの確認。**データディレクトリの既定値が変わる**：Phase 1 は `private/phase1-data/`（リポジトリ内）、本書は OS の利用者データディレクトリ（§5）。既存の録音を引き継ぐには `MINUTES_DATA_DIR=private/phase1-data` を付けて起動する。**先に控えを取る**：初回の `serve` は DB を移行し、`resume_finalized`（§14）が確定済みの会議をすべて `transcribing` に進めるので、起動しただけで状態が変わる | 既存会議が `GET /v1/meetings` に出る。`doctor` が `sqlite` の場所を表示する。既存 DB は §7 の列補完で上がり、行は保たれる |
| 5 | 起動コマンドの変更を README に反映する：`python -m minutes_local` → `python -m minutes_local serve`。`minutes-local` というコマンドは作らない（2026-12-28 に `pyproject.toml` の `[project.scripts]` を消した）：uv は `[build-system]` の無いプロジェクトの `[project.scripts]` を入れない（`uv sync` の後の `.venv/bin` に無い。uv 0.13.4 で確認）。コマンドとして入れるなら、`[build-system]`（ビルド用の依存が増える）と合わせて足す | README の手順どおりに起動してブラウザから PUT が届く |

**注：3 までの間は通らないテスト（5 件・12 ケース）。** `test_imports.py` の `test_begin_only_in_connection`（`phase1.py` が `BEGIN IMMEDIATE` を持つ）と、`test_phase1_server_compat.py` の、新しい CLI の `main([...])` を呼ぶ 4 件（`test_serve_refuses_non_loopback_bind_before_touching_anything`・`test_serve_accepts_loopback_bind`・`test_serve_refuses_network_data_dir_before_touching_anything`・`test_cli_refuses_windows_python_without_mkdir_acl_before_touching_data_dir`）。テストは弱めず、`addopts` で除いて 3 で戻す。

**4 の事前確認（2026-12-23）：** `private/phase1-data` の複製で、移行・録音の照合・`resume_finalized` を実行した。会議 11 件・Chunk 85 件の行と元の列の値は保たれ、`meetings` に `stop_reason`・`stop_detected_at` が増えた。11 件とも録音の照合が通り、VAD ジョブ 85 件ができて全会議が `transcribing` に進んだ。原本では実行していない。

**切り替えた後に Phase 1 へ戻すときは、4 の控えに戻す。** Phase 2 が一度でも起動したデータディレクトリを、そのまま Phase 1 のサーバー（切り替え前のコミット）で開くことはしない。DB は開けるが、会議の登録の再送に、Phase 1 は行の状態をそのまま返す（Phase 2 は `finalized` に直して返す。§21.2）。`transcribing` などはブラウザが壊れた応答として扱うので、確定の応答を受け取れなかった会議が「確定待ち」のまま止まる。Phase 1 が作った会議には世代（`generation`）も入らない。控えより後の録音は控えに無いので、戻す前に `recordings/` を別に残しておく。

ブラウザ側から見た挙動は変えない：CORS の許可元（`http://127.0.0.1:5173`）、起動のたびのトークン再生成、各エンドポイントの検証規則（§21.1・§21.2）。ここが緩むと Phase 1 の実機確認（T4）の前提が崩れるので、§23.3.1 のテストで固定する。

---

# 2. 依存ライブラリと `pyproject.toml`

```toml
# pyproject.toml
[project]
name = "minutes-local"
version = "0.2.0"
description = "議事録アプリ ローカル常駐サーバー（Phase 2）"
requires-python = ">=3.11"
# FastAPI は pydantic v1 も許すが、model_validator と Field(strict=) を使うので v2 を明示する。版そのものは uv.lock で固定する
dependencies = [
  "fastapi>=0.115,<1",
  "uvicorn>=0.30,<1",
  "httpx>=0.27,<1",
  "pydantic>=2.7,<3",
  "psutil>=5.9,<8",
]

[project.optional-dependencies]
stt = ["faster-whisper>=1.0", "onnxruntime>=1.17"]
cuda = ["faster-whisper>=1.0", "onnxruntime-gpu>=1.17"]
dev = ["pytest>=8,<10", "pytest-asyncio>=0.23,<2", "anyio>=4,<5"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
testpaths = ["tests"]
```

| 依存 | 用途 | 外部通信 |
| --- | --- | --- |
| fastapi / uvicorn | API サーバー（`127.0.0.1` bind） | なし |
| httpx | Ollama（`127.0.0.1:11434`）とモデルダウンロード（§10.2、明示操作のみ） | **この 2 モジュールに限定** |
| pydantic v2 | リクエスト／レスポンス／LLM 出力の検証 | なし |
| psutil | メモリ・CPU 検出 | なし |
| faster-whisper | STT（extras。テストでは import しない） | なし（モデルは事前配置） |
| onnxruntime | Silero VAD（extras） | なし |

`uvicorn` に `[standard]` は付けない。連れてくる uvloop は使われず（`_cmd_serve` は `asyncio.run` で自前のループを作る、§22）、WebSocket（§23.2 の検査で import を禁じている）・`.env` の読み込み・自動リロードも使わない。上限は Phase 1 の `pyproject.toml` から引き継いだ（確認項目書 DP-04）。版そのものは `uv.lock` で固定する。

---

# 3. 断定してはいけない箇所と実測・監視で担保する箇所

基本設計 §6 に加え、実装固有の事項。

| 事項 | 断定しない理由 | 担保 |
| --- | --- | --- |
| `ProcessPoolExecutor` の spawn とモデルロードの所要時間 | OS・モデルサイズ・ディスク速度で数秒〜数十秒 | プールは起動時に生成しモデルは初回ジョブで遅延ロード。ロード時間を `usage_metrics(stt_model_load_ms)` に記録 |
| SQLite の `RETURNING` | 3.35.0 以降でのみ使える | 起動時に `sqlite3.sqlite_version_info >= (3, 35, 0)` を検査し、未満なら起動失敗（`doctor` が案内） |
| 同期 `sqlite3` を asyncio ループ内で呼ぶことによるブロッキング | 1 トランザクションは数 ms だが、`VACUUM INTO` 等は長い | 書き込みは短いトランザクションに限定。長い処理（バックアップ）は `asyncio.to_thread` |
| Ollama の `format` パラメータに JSON Schema を渡せる | Ollama のバージョンに依存（0.5 以降） | `GET /api/version` を起動時に記録。古い場合は `format: "json"` にフォールバックし、Schema Validation で吸収 |
| faster-whisper の `word_timestamps=True` が全モデルで動く | CTranslate2 のアラインメントヘッドに依存 | 例外時は `word_timestamps=False` で再試行（同一ジョブ内） |
| CUDA OOM が `RuntimeError` として捕捉できる | CTranslate2 / torch のバージョンで例外型が異なる | メッセージがメモリ不足・確保の失敗を名指しする例外（`out of memory`、cuBLAS の `CUBLAS_STATUS_ALLOC_FAILED`、CPU の `std::bad_alloc` など）と、Python の `MemoryError`（PCM の変換の確保の失敗など。文言が空のことが多いので型で見る）だけを `OOMError` に正規化（§11 `is_oom_message`・`normalize_exception`）。文言は CTranslate2 のソースで確認した（2026-12-26）。cuDNN の文言は cuDNN 側にあり未確認。`CUDA`・`cuBLAS` という語だけでは OOM にしない（非対応ビルド・ドライバや cuBLAS のライブラリが無い・GPU の異常は、モデルを落としても直らない） |
| `WhisperModel` のコンストラクタが、使うファイルをすべて読み終えて戻る | faster-whisper / CTranslate2 の実装による。実機では確かめていない | 読み込みの間だけロックを持つ（§10.3）。後から読むファイルがあれば、取り直しの置き換えと重なりうる。モデルの配置後に、読み込んだワーカーが `model.bin` などを開き直さないことを確かめる |
| 固まった・落ちた STT ワーカーを止められる | `ProcessPoolExecutor` は実行中のタスクを cancel できず、ワーカーを止める公開 API は Python 3.14 の `kill_workers()` から。それより前は非公開の `_processes` を使う | タイムアウトとワーカーの異常終了でプールを作り直す（§16.2）。§23.8.2 が実プロセスで確かめるので、Python の版を上げて動かなくなればテストが落ちる |
| ワーカーの突然死の原因がメモリ不足である | OS の kill とネイティブ層のクラッシュを親プロセスから区別できない | 自分のワーカーが落ちたジョブを `OOM` として 1 段落とす（ワーカーごとにプールを分けるので、並行したジョブは巻き込まない。§16.2）。待機中に落ちたワーカーは、次のジョブのせいにせず作り直す。別の原因なら最小モデルまで落ちた後に `failed` になり、`last_error` に残る |
| モデル配布元のファイル構成とリダイレクト先 | 配布元（Hugging Face）の都合で変わる。2026-11-13 に確認した内容を §10.2 に固定している | 変わると取得は失敗として `GET /v1/models` の `downloads` に理由つきで出る（許可外のホストへは要求を出さない）。黙って別のホストへ通信することはない |
| 起動後に Ollama・モデルが使えるようになる時期 | 利用者の操作順による（サーバーを先に起動する・後から `ollama pull` する） | 選定を起動時に固定せず、必要な時点で選び直す（§13.1 `jobs/selection.py`） |

---

# 4. 設計原則（コードに反映する規則）

| 原則 | 実装上の規則 | 検査方法 |
| --- | --- | --- |
| SQLite 書き込みは 1 接続 | `Database.write()` のみが `BEGIN IMMEDIATE` を発行。`asyncio.Lock` で直列化 | `test_begin_only_in_connection`（構文木の文字列を、大文字小文字・空白・隣り合う文字列の書き方を問わずに見る。`test_begin_is_detected_in_any_spelling`） |
| ワーカーは DB を触らない | `stt/worker.py` は `minutes_local.db` を import しない。結果は dataclass で返す | import 検査テスト（§23.1） |
| Provider 抽象 + Fake | STT / VAD / LLM は `Protocol` で定義し、実 Provider と Fake Provider を差し替え可能にする | テストは Fake のみ使う |
| 外部通信は 2 モジュールのみ | `httpx` の import は `llm/ollama_provider.py` と `storage/models_dir.py` に限定。ほかの通信手段（`urllib.request`・`http.client`・`socket`・`subprocess`・asyncio の接続と子プロセス・`os.system` など）も許可したモジュールだけ（`socket` は待ち受けの `bootstrap.py`、`subprocess` は `bootstrap.py`・`hw/detect.py` で、起動するコマンドも `whoami.exe`・`icacls.exe`・`nvidia-smi` に限り、引数の文字列にネットワーク上の場所（UNC パス・URL）を書かない。どちらも外へ接続しない）。Ollama への要求は transcript を載せるので、環境変数・OS のプロキシも通さない（§19.1） | import 検査テスト（§23.2）。プロキシは §23.8.2 の実サーバーのテスト |
| 例外を握りつぶさない | ジョブハンドラの例外は `JobError` 階層に正規化して `processing_jobs.error_class` に記録。`except Exception: pass` を書かない | コードレビュー |
| 早期リターン | 判定の入れ子を避ける | — |

---

# 5. 設定 `config.py`

```python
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
```

---

# 6. DB 接続 `db/connection.py`

基本設計 §8.1 の PRAGMA を適用し、書き込みを 1 接続 + `asyncio.Lock` に直列化する。

トランザクションの失敗（中の例外と `COMMIT` の失敗）は、まだ開いているときだけ `ROLLBACK` し、元の例外をそのまま上げる（`_rollback`）。ディスク満杯では SQLite が自分で巻き戻すので、続けて `ROLLBACK` を出すと「no transaction is active」になり、元の `SQLITE_FULL` が消えて `507` を返せない（§21.1）。`ROLLBACK` そのものの失敗は記録だけする。

取り消せない操作（録音の削除）の前には、`flush_commits` でコミット済みの書き込みをディスクに残す。`synchronous = NORMAL` の WAL では、コミットが見えることと電源断でも残ることは別である。要求の処理は `Database.flush`（書き込みと重ねない）、起動時の後始末は `settle_deletions` が使う（§10.4）。macOS では `checkpoint_fullfsync` で、チェックポイントも記憶装置の書き込みキャッシュの先まで書き出す（§10.1 `sync_fd` と同じ理由）。

```python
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
```

---

# 7. マイグレーション `db/migrate.py`

基本設計 §8 の DDL を番号付きの文字列定数として保持する。基本設計では `migrations/*.sql` としていたが、パッケージ配布時のファイル同梱を単純にするため Python 定数に変更する（**基本設計 §8.2 からの変更**。DDL の内容は同一）。

`CREATE TABLE IF NOT EXISTS` は既存テーブルの列を検査しないため、Phase 1 のスタブが作った `meetings` / `audio_chunks` を持つ DB では列が増えない。`ensure_all_columns` で不足列を補う（基本設計 §8.2.1）。既存列の CHECK 制約変更（Phase 1 の `meetings.status` に `transcribing` 以降を加える等）は `ADD COLUMN` で表現できないため、その場合だけ基本設計 §8.2.1 の再構築手順（`CREATE TABLE ... _new` → `INSERT ... SELECT` → `DROP` → `RENAME` → インデックス再作成）を踏む。会議の世代（`meetings.generation`）だけは、列を足した後に既存の行へ乱数を振る（`DEFAULT` の空文字のままだと、どの会議も同じ世代になる）。空でない世代は振り直さないので、起動のたびに変わらない。

```python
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
```

`executescript` を使わない理由は、`sqlite3` モジュールの `executescript` が実行前に暗黙 `COMMIT` を発行し、`BEGIN IMMEDIATE` で開いたトランザクションを壊すためである。DDL は `;` で分割しても安全な文だけで構成している（トリガーや文字列内の `;` を含まない）。

---

# 8. リポジトリ `db/models.py` と `db/repo.py`

テーブルごとの pydantic モデルと、`sqlite3.Connection` を受け取る関数群。API 層とジョブ層はこの関数だけを通して SQL に触れる。

**会議の世代（`Meeting.generation`）。** 会議 ID はブラウザが決めるので、削除した会議と同じ ID で作り直せる。`insert_meeting` は行を作るたびに乱数を振り、渡された値を使わない（控えた行をそのまま入れ直しても別の世代になる）。「さっき見た会議のままか」は、ID でも作成時刻でもなく世代で比べる（作成時刻は、同じミリ秒の作り直しや時計の巻き戻しで同じ値になる）。使うのは PUT・確定の確かめ直し（§21.2）と `DELETE` の `If-Match`（§21.3）。

```python
# minutes_local/db/models.py
"""SQLite 行に対応する pydantic モデル。"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Source = Literal["mic", "system"]
MeetingStatus = Literal[
    "created", "recording", "finalizing", "finalized",
    "transcribing", "transcribed", "summarizing", "completed", "failed",
]
SttStatus = Literal["pending", "queued", "processing", "completed", "skipped", "failed"]
JobType = Literal["vad_chunk", "transcribe_chunk", "merge_transcript", "synthesize_minutes"]
JobStatus = Literal["pending", "leased", "processing", "retrying", "completed", "failed", "cancelled"]
ErrorClass = Literal[
    "OOM", "MODEL_MISSING", "INVALID_AUDIO", "PROVIDER_UNREACHABLE",
    "SCHEMA_VALIDATION", "BUSINESS_VALIDATION", "TIMEOUT", "INTERNAL",
]

JOB_PRIORITY: dict[str, int] = {
    "vad_chunk": 50, "transcribe_chunk": 100, "merge_transcript": 200, "synthesize_minutes": 300,
}


class Meeting(BaseModel):
    id: str
    local_user_id: str = "local"
    title: str
    status: MeetingStatus
    session_start_epoch_ms: int
    native_sample_rate: int
    consent_confirmed_at: int
    ended_at: int | None = None
    total_audio_frames: int | None = None
    stop_reason: Literal["manual", "mic_ended"] | None = None
    stop_detected_at: int | None = None
    transcript_version: int = 0
    stt_model_used: str | None = None
    llm_model_used: str | None = None
    created_at: int
    updated_at: int
    generation: str = ""     # 行ごとの乱数（repo.insert_meeting が振る）。同じ ID で作り直した会議を見分ける


class AudioChunk(BaseModel):
    id: str
    meeting_id: str
    source: Source
    sequence_no: int
    start_offset_ms: int
    end_offset_ms: int
    duration_ms: int
    sample_count: int
    local_path: str
    size_bytes: int
    sha256: str
    vad_score: float = 0.0
    has_voice: bool = True
    vad_source: Literal["browser_rms", "server_silero"] = "browser_rms"
    server_vad_score: float | None = None
    save_status: Literal["registered", "verified", "missing"] = "registered"
    stt_status: SttStatus = "pending"
    created_at: int


class Job(BaseModel):
    creation_seq: int        # 作った順の番号（DB が振る）。作り直したジョブの番号は、消した前のジョブより必ず大きい
    id: str
    meeting_id: str
    chunk_id: str | None
    job_type: JobType
    status: JobStatus
    priority: int
    attempts: int
    max_attempts: int
    lease_until: int | None = None
    lease_owner: str | None = None
    next_run_at: int = 0
    model_name: str | None = None
    error_class: ErrorClass | None = None
    last_error: str | None = None
    duration_ms: int | None = None
    created_at: int
    updated_at: int


class Segment(BaseModel):
    id: str
    meeting_id: str
    chunk_id: str
    source: Source
    segment_index: int
    start_ms: int
    end_ms: int
    text: str
    normalized_text: str | None = None
    language: str | None = None
    confidence: float | None = None
    no_speech_prob: float | None = None
    merged_version: int | None = None
    merge_reason: str | None = None
    speaker_id: str | None = None
    speaker_confidence: float | None = None
    created_at: int


class SummaryVersion(BaseModel):
    id: str
    meeting_id: str
    version: int
    transcript_version: int
    model_name: str
    prompt_version: str
    result_json: str
    raw_response_json: str | None = None
    validation_json: str
    generated_at: int


class Notes(BaseModel):
    meeting_id: str
    blocknote_json: str
    revision: int
    last_applied_summary_version: int | None = None
    updated_at: int
```

```python
# minutes_local/db/repo.py
"""テーブルごとのクエリ関数。すべて conn を引数に取り、トランザクション管理は呼び出し側（Database.write/read）が行う。"""
from __future__ import annotations

import json
import math
import sqlite3
import uuid
from typing import Any

from .connection import now_ms
from .models import (
    JOB_PRIORITY, AudioChunk, Job, JobStatus, JobType, Meeting, MeetingStatus, Notes, Segment, Source,
    SummaryVersion,
)


def new_id() -> str:
    return str(uuid.uuid4())


def _row(model: type, row: sqlite3.Row | None) -> Any:
    if row is None:
        return None
    d = dict(row)
    if "has_voice" in d:
        d["has_voice"] = bool(d["has_voice"])
    return model.model_validate(d)


# ---- meetings ----

def insert_meeting(conn: sqlite3.Connection, m: Meeting) -> bool:
    """既存なら False（冪等）。

    世代（generation）は行を作るたびにここで振り、渡された値は使わない。同じ ID で作り直した会議は、控えた行をそのまま入れ直しても
    別の世代になる。作成時刻では見分けられない（同じミリ秒の作り直し・時計の巻き戻しで同じ値になる）
    """
    cur = conn.execute(
        """INSERT OR IGNORE INTO meetings
           (id, local_user_id, title, status, session_start_epoch_ms, native_sample_rate,
            consent_confirmed_at, ended_at, total_audio_frames, stop_reason, stop_detected_at, transcript_version,
            stt_model_used, llm_model_used, created_at, updated_at, generation)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (m.id, m.local_user_id, m.title, m.status, m.session_start_epoch_ms, m.native_sample_rate,
         m.consent_confirmed_at, m.ended_at, m.total_audio_frames, m.stop_reason, m.stop_detected_at, m.transcript_version,
         m.stt_model_used, m.llm_model_used, m.created_at, m.updated_at, new_id()),
    )
    return cur.rowcount == 1


def get_meeting(conn: sqlite3.Connection, meeting_id: str) -> Meeting | None:
    return _row(Meeting, conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone())


def get_meeting_by_generation(conn: sqlite3.Connection, generation: str) -> Meeting | None:
    return _row(Meeting, conn.execute("SELECT * FROM meetings WHERE generation = ?", (generation,)).fetchone())


def list_meetings(conn: sqlite3.Connection) -> list[Meeting]:
    rows = conn.execute("SELECT * FROM meetings ORDER BY created_at DESC").fetchall()
    return [_row(Meeting, r) for r in rows]


def set_meeting_status(conn: sqlite3.Connection, meeting_id: str, status: MeetingStatus) -> None:
    conn.execute("UPDATE meetings SET status = ?, updated_at = ? WHERE id = ?", (status, now_ms(), meeting_id))


def update_meeting(conn: sqlite3.Connection, meeting_id: str, **fields: Any) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE meetings SET {cols}, updated_at = ? WHERE id = ?", (*fields.values(), now_ms(), meeting_id))


def list_case_variants(conn: sqlite3.Connection, meeting_id: str) -> list[Meeting]:
    """大文字小文字だけが違う ID の会議（ID は ASCII だけ。SAFE_ID）。区別しないファイルシステムでは録音のディレクトリが同じになる。"""
    rows = conn.execute("SELECT * FROM meetings WHERE id = ? COLLATE NOCASE AND id != ?", (meeting_id, meeting_id)).fetchall()
    return [_row(Meeting, r) for r in rows]


def delete_meeting(conn: sqlite3.Connection, meeting_id: str) -> None:
    """会議の行を消す。同じ ID で作り直した会議のノートの最初の revision だけは控える（notes_revision）。

    控えるのは、消す会議の画面が If-Match に使いうるどの番号よりも大きい番号。ノートを一度も保存していなくても控える
    （控えないと、消した会議で待っていた最初の保存（If-Match: 0）が、作り直した会議のまだ空のノートに入る）
    """
    conn.execute(
        """INSERT INTO retired_note_revisions (meeting_id, revision) VALUES (?,?)
           ON CONFLICT(meeting_id) DO UPDATE SET revision = excluded.revision""",
        (meeting_id, notes_revision(conn, meeting_id) + 1),
    )
    conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))


# ---- audio_chunks ----

def upsert_chunk(conn: sqlite3.Connection, c: AudioChunk) -> AudioChunk:
    """同一 (meeting, source, seq) が既にあればその行を返す（冪等 PUT、基本設計 §11）。"""
    existing = get_chunk_by_key(conn, c.meeting_id, c.source, c.sequence_no)
    if existing is not None:
        return existing
    conn.execute(
        """INSERT INTO audio_chunks
           (id, meeting_id, source, sequence_no, start_offset_ms, end_offset_ms, duration_ms, sample_count,
            local_path, size_bytes, sha256, vad_score, has_voice, vad_source, server_vad_score,
            save_status, stt_status, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (c.id, c.meeting_id, c.source, c.sequence_no, c.start_offset_ms, c.end_offset_ms, c.duration_ms,
         c.sample_count, c.local_path, c.size_bytes, c.sha256, c.vad_score, int(c.has_voice), c.vad_source,
         c.server_vad_score, c.save_status, c.stt_status, c.created_at),
    )
    return c


def get_chunk(conn: sqlite3.Connection, chunk_id: str) -> AudioChunk | None:
    return _row(AudioChunk, conn.execute("SELECT * FROM audio_chunks WHERE id = ?", (chunk_id,)).fetchone())


def get_chunk_by_key(conn: sqlite3.Connection, meeting_id: str, source: str, seq: int) -> AudioChunk | None:
    row = conn.execute(
        "SELECT * FROM audio_chunks WHERE meeting_id = ? AND source = ? AND sequence_no = ?",
        (meeting_id, source, seq),
    ).fetchone()
    return _row(AudioChunk, row)


def list_chunks(conn: sqlite3.Connection, meeting_id: str, source: Source | None = None) -> list[AudioChunk]:
    if source is None:
        rows = conn.execute(
            "SELECT * FROM audio_chunks WHERE meeting_id = ? ORDER BY source, sequence_no", (meeting_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audio_chunks WHERE meeting_id = ? AND source = ? ORDER BY sequence_no",
            (meeting_id, source),
        ).fetchall()
    return [_row(AudioChunk, r) for r in rows]


def update_chunk(conn: sqlite3.Connection, chunk_id: str, **fields: Any) -> None:
    if not fields:
        return
    if "has_voice" in fields:
        fields["has_voice"] = int(bool(fields["has_voice"]))
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE audio_chunks SET {cols} WHERE id = ?", (*fields.values(), chunk_id))


def count_chunks_by_stt(conn: sqlite3.Connection, meeting_id: str) -> dict[str, int]:
    rows = conn.execute(
        "SELECT stt_status, COUNT(*) AS n FROM audio_chunks WHERE meeting_id = ? GROUP BY stt_status", (meeting_id,)
    ).fetchall()
    counts = dict.fromkeys(("pending", "queued", "processing", "completed", "skipped", "failed"), 0)
    for r in rows:
        counts[r["stt_status"]] = int(r["n"])
    return counts


# ---- processing_jobs ----

# 状態を変える UPDATE と heartbeat は、updated_at を MAX(updated_at + 1, 今) にして必ず進める。画面は、同じジョブの updatedAt の古い行を捨てる
# （client §11）。今の時刻をそのまま書くと、時計が戻った後の遷移が古い行とみなされ、画面が前の状態のまま止まる

def insert_job(conn: sqlite3.Connection, meeting_id: str, job_type: JobType, chunk_id: str | None = None,
               model_name: str | None = None, max_attempts: int = 5) -> str | None:
    """部分一意インデックスにより既存なら None（冪等）。"""
    jid = new_id()
    t = now_ms()
    cur = conn.execute(
        """INSERT OR IGNORE INTO processing_jobs
           (id, meeting_id, chunk_id, job_type, status, priority, attempts, max_attempts, next_run_at,
            model_name, created_at, updated_at)
           VALUES (?,?,?,?,'pending',?,0,?,0,?,?,?)""",
        (jid, meeting_id, chunk_id, job_type, JOB_PRIORITY[job_type], max_attempts, model_name, t, t),
    )
    return jid if cur.rowcount == 1 else None


def get_job(conn: sqlite3.Connection, job_id: str) -> Job | None:
    return _row(Job, conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone())


def list_jobs(conn: sqlite3.Connection, meeting_id: str) -> list[Job]:
    rows = conn.execute(
        "SELECT * FROM processing_jobs WHERE meeting_id = ? ORDER BY priority, created_at", (meeting_id,)
    ).fetchall()
    return [_row(Job, r) for r in rows]


def merge_blocked_sql(job: str) -> str:
    """ジョブ（表名か別名 job の行）の会議に、まだ終わっていない Chunk があるかの条件：STT 待ち・実行中か、STT が failed で除外もされていない。

    pipeline.ensure_merge_job が merge を作る前に見る条件のうち、作った後に変わりうるもの。待機中の merge は、手動 STT（transcribe_silent_chunk）が
    後から Chunk を queued に戻しても残る
    """
    return f"""EXISTS (SELECT 1 FROM audio_chunks c WHERE c.meeting_id = {job}.meeting_id
        AND (c.stt_status IN ('pending','queued','processing')
             OR (c.stt_status = 'failed' AND EXISTS (SELECT 1 FROM processing_jobs t
                 WHERE t.chunk_id = c.id AND t.job_type = 'transcribe_chunk' AND t.status = 'failed'))))"""


def merge_is_blocked(conn: sqlite3.Connection, job_id: str) -> bool:
    """merge のジョブの会議に、まだ終わっていない Chunk があるか（merge_blocked_sql）。lease の後に受け付けた手動 STT を、書き込みの前に見る。"""
    return conn.execute(f"SELECT 1 FROM processing_jobs j WHERE j.id = ? AND {merge_blocked_sql('j')}", (job_id,)).fetchone() is not None


def lease_job(conn: sqlite3.Connection, owner: str, allowed_types: list[str], now: int,
              lease_ms: int = 300_000) -> Job | None:
    """基本設計 §9.2。RETURNING で 1 件取得。0 件なら None。

    要約は、会議が transcribing の間は取らない。その間に要約ジョブがあるのは、STT の再実行（pipeline.request_rerun_stt）の途中で再生成を
    受け付けたとき。始めると、やり直しが残っているのに会議を completed にし、終わった行が一意制約で残って、再実行の merge の後の要約も作られない。
    待たせておけば、merge が会議を transcribed にした後、新しい版の要約として 1 回だけ走る。
    merge は、終わっていない Chunk がある間は取らない（merge_blocked_sql）。取ると、その Chunk を欠いた版を公開する
    """
    if not allowed_types:
        return None
    placeholders = ",".join("?" for _ in allowed_types)
    row = conn.execute(
        f"""UPDATE processing_jobs
            SET status = 'leased', lease_until = ?, lease_owner = ?, attempts = attempts + 1, updated_at = MAX(updated_at + 1, ?),
                input_transcript_version = NULL, attempt_stt_model = NULL
            WHERE id = (
              SELECT id FROM processing_jobs
              WHERE status IN ('pending','retrying') AND next_run_at <= ? AND job_type IN ({placeholders})
                AND NOT (job_type = 'synthesize_minutes'
                         AND EXISTS (SELECT 1 FROM meetings m WHERE m.id = processing_jobs.meeting_id AND m.status = 'transcribing'))
                AND NOT (job_type = 'merge_transcript' AND {merge_blocked_sql('processing_jobs')})
              ORDER BY priority ASC, created_at ASC LIMIT 1
            )
            RETURNING *""",
        (now + lease_ms, owner, now, now, *allowed_types),
    ).fetchone()
    return _row(Job, row)


def heartbeat_job(conn: sqlite3.Connection, job_id: str, owner: str, now: int, lease_ms: int = 300_000) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET lease_until = ?, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND status IN ('leased','processing')",
        (now + lease_ms, now, job_id, owner),
    )
    return cur.rowcount == 1


def mark_processing(conn: sqlite3.Connection, job_id: str, owner: str, model_name: str | None) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'processing', model_name = COALESCE(?, model_name), updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND status = 'leased'",
        (model_name, now_ms(), job_id, owner),
    )
    return cur.rowcount == 1


def lease_is_current(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """lease_owner と attempts（fencing token）が一致するか。基本設計 §9.3。

    lease_owner だけでは不十分で、Sweeper が pending に戻し別ワーカーが lease し直すと
    attempts が進む。attempts まで見ることで、失効した旧ワーカーを確実に識別できる。
    """
    row = conn.execute(
        "SELECT 1 FROM processing_jobs WHERE id = ? AND lease_owner = ? AND attempts = ? AND status IN ('leased','processing')",
        (job_id, owner, attempts),
    ).fetchone()
    return row is not None


def finish_job(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, status: JobStatus, *,
               error_class: str | None = None, last_error: str | None = None,
               next_run_at: int | None = None, duration_ms: int | None = None) -> bool:
    """lease_owner と attempts が一致する場合だけ更新する（Sweeper で回収済みの旧ワーカー報告を無視、基本設計 §9.3）。

    除外された（cancelled）ジョブも更新しない。読めなかった STT はハンドラが先に failed にする（mark_job_unreadable）ので、Runner の記録より前に
    利用者が除外していることがある。failed に戻すと、後の merge がまた止まる
    """
    cur = conn.execute(
        """UPDATE processing_jobs
           SET status = ?, error_class = ?, last_error = ?, next_run_at = COALESCE(?, next_run_at),
               duration_ms = COALESCE(?, duration_ms), lease_until = NULL, lease_owner = NULL, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ? AND status != 'cancelled'""",
        (status, error_class, last_error, next_run_at, duration_ms, now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def fail_exhausted_expired(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れたジョブのうち、試行回数を使い切ったものを failed にして返す。sweep_expired() より先に呼ぶ。

    lease 切れは、ワーカーがジョブを抱えたまま落ちた・固まったことを意味し、Runner の失敗処理（回数の判定）を通らない。
    回数を見ずに pending へ戻すと、実行するたびにプロセスを落とすジョブ（メモリ不足で OS に止められる等）が、
    サーバーを起動し直すたびに永久に実行される。attempts は lease のたびに進む（lease_job）ので、ここで上限と比べる。
    後続の処理（Chunk を failed にする等）は呼び出し側が pipeline.on_job_failed() で行う。
    """
    rows = conn.execute(
        """UPDATE processing_jobs
           SET status = 'failed', error_class = 'INTERNAL', last_error = 'lease expired; attempts exhausted',
               lease_until = NULL, lease_owner = NULL, updated_at = MAX(updated_at + 1, ?)
           WHERE status IN ('leased','processing') AND lease_until IS NOT NULL AND lease_until < ? AND attempts >= max_attempts
           RETURNING *""",
        (now, now),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def sweep_expired(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れたジョブを pending に戻して返す。返したジョブは呼び出し側がコミット後に配信する（§14）。"""
    rows = conn.execute(
        """UPDATE processing_jobs
           SET status = 'pending', lease_until = NULL, lease_owner = NULL, last_error = 'lease expired', updated_at = MAX(updated_at + 1, ?)
           WHERE status IN ('leased','processing') AND lease_until IS NOT NULL AND lease_until < ?
           RETURNING *""",
        (now, now),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def count_jobs(conn: sqlite3.Connection, meeting_id: str | None, job_type: str, statuses: list[str]) -> int:
    ph = ",".join("?" for _ in statuses)
    if meeting_id is None:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM processing_jobs WHERE job_type = ? AND status IN ({ph})", (job_type, *statuses)
        ).fetchone()
    else:
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM processing_jobs WHERE meeting_id = ? AND job_type = ? AND status IN ({ph})",
            (meeting_id, job_type, *statuses),
        ).fetchone()
    return int(row["n"])


def active_stt_models(conn: sqlite3.Connection, now: int, job_types: tuple[str, ...] = ("transcribe_chunk",)) -> set[str | None]:
    """実行中か、いま lease できる STT のジョブ（job_types）が使う STT モデル（ジョブの指定、無ければ会議に記録したモデル）。
    どちらも無いジョブは選定中のモデルで走るので None を入れる。モデルの決め方は handlers.handle_transcribe と同じ。"""
    placeholders = ",".join("?" for _ in job_types)
    rows = conn.execute(
        f"""SELECT DISTINCT COALESCE(j.model_name, m.stt_model_used) AS name
           FROM processing_jobs j JOIN meetings m ON m.id = j.meeting_id
           WHERE j.job_type IN ({placeholders})
             AND (j.status IN ('leased','processing') OR (j.status IN ('pending','retrying') AND j.next_run_at <= ?))""",
        (*job_types, now),
    ).fetchall()
    return {r["name"] for r in rows}


def retry_job(conn: sqlite3.Connection, job_id: str) -> bool:
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'pending', attempts = 0, error_class = NULL, last_error = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND status = 'failed'",
        (now_ms(), job_id),
    )
    return cur.rowcount == 1


def delete_finished_job(conn: sqlite3.Connection, meeting_id: str, job_type: JobType) -> bool:
    """会議単位のジョブ（merge / summary）のうち終端のものを消す。次の insert_job が作り直せるようにする。消したら True。

    会議単位のジョブは一意制約で 1 行しか持てない。完了済みの行が残っていると、後から Chunk が増減しても
    ensure_merge_job の insert_job が「既存」で何もせず、transcript が作り直されない。
    消した後に作り直さなかったら、呼び出し側が今のジョブの全件を流す（events.jobs_event。消えた行は job イベントでは伝わらない）
    """
    cur = conn.execute(
        "DELETE FROM processing_jobs WHERE meeting_id = ? AND job_type = ? AND status IN ('completed','failed','cancelled')",
        (meeting_id, job_type),
    )
    return cur.rowcount > 0


def record_input_transcript_version(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, version: int) -> bool:
    """要約の試行が合成に使う transcript の版を控える（lease の現行の所有者だけ）。

    ワーカーが合成の途中で落ちると失敗は報告されず、Sweeper は lease 切れでしか知らない。控えた版を今の版と比べ、
    進んでいれば古い版に対する試行として回数に数えずに戻す（list_expired_stale_summaries）。lease_job が消すので、
    控える前に落ちた試行は前の試行の版で比べられない（比べると、落ち続ける試行を回数を戻して際限なく繰り返す）
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET input_transcript_version = ? WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (version, job_id, owner, attempts),
    )
    return cur.rowcount == 1


def record_attempt_stt_model(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, model_name: str) -> bool:
    """model_name の無い STT のジョブ（手動 STT）の試行が使うモデルを控える（lease の現行の所有者だけ）。

    ワーカーごと落ちた試行は失敗を報告しないので、Sweeper は控えたモデルでしか、会議のモデルの方が小さいかを決められない
    （pipeline.retry_on_smaller_model）。model_name には書かない。書くと次の試行の指定になり、試行の間に利用者が設定のモデルを変えても、
    前のモデルのまま走る。lease_job が消すので、控える前に落ちた試行を前の試行のモデルで比べない
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET attempt_stt_model = ? WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (model_name, job_id, owner, attempts),
    )
    return cur.rowcount == 1


def attempt_stt_model(conn: sqlite3.Connection, job_id: str) -> str | None:
    """最後の試行が控えたモデル（record_attempt_stt_model）。控えていなければ None。"""
    row = conn.execute("SELECT attempt_stt_model AS name FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
    return None if row is None else row["name"]


def mark_job_committed(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """ハンドラが結果をコミットするトランザクションの中で、実行中の試行を completed にする（lease の現行の所有者だけ）。

    lease は外さない。続く Runner の finish_job（lease_owner と attempts の条件）がそのまま当たり、所要時間とモデル名を記録して
    lease を外す。finish_job の前にワーカーが落ちても、Sweeper（leased / processing だけを見る）はこの行を拾わないので、
    コミット済みの結果を作り直さず、failed にもしない。使うのは STT（handle_transcribe。failed のジョブは merge を止める）・
    merge（handle_merge。戻すと版だけが進み、要約まで終えた会議が transcribed に戻る）・要約（handle_summary）。
    結果をコミットした merge は completed なので、その後に終わった撮り直し・手動 STT は、Runner の記録を待たずに
    この行を消して merge を作り直せる（delete_finished_job）。要約では、その後に transcript の版が進んでも
    list_expired_stale_summaries が戻さない（戻すと、§12.7 で利用者の操作に限る「進んだ後の再生成」が自動で走る）
    """
    cur = conn.execute(
        "UPDATE processing_jobs SET status = 'completed', updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND lease_owner = ? AND attempts = ?",
        (now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def mark_job_unreadable(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int, message: str) -> bool:
    """録音を読めなかった試行を、Chunk を missing にするトランザクションの中で failed（INVALID_AUDIO）にする（lease の現行の所有者だけ）。

    lease は外さない（mark_job_committed と同じ。続く Runner の finish_job がそのまま当たる）。別のトランザクションにすると、その間に入った修復の
    再 PUT は戻すジョブを見つけられず、その間に落ちると Sweeper が lease 切れ（INTERNAL）として failed にするので、後の再 PUT でも戻らない
    （pipeline.restart_unreadable_jobs は INVALID_AUDIO だけを戻す）。一緒に記録すれば、録音が欠けている間は必ず戻せるジョブがある。
    記録した後に再 PUT が待機に戻したジョブは、試行回数が変わっているので、Runner の finish_job は当たらない
    """
    cur = conn.execute(
        """UPDATE processing_jobs SET status = 'failed', error_class = 'INVALID_AUDIO', last_error = ?, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ?""",
        (message[:2000], now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def list_expired_stale_summaries(conn: sqlite3.Connection, now: int) -> list[Job]:
    """lease が切れた要約ジョブのうち、控えた版（record_input_transcript_version）が今の会議の版と違うもの。控えていなければ含めない。

    要約をコミットした試行は含めない。handle_summary は要約と同じトランザクションでジョブを completed にする（mark_job_committed）ので、
    leased / processing だけを見るこの条件に当たらない。版の比較は、まだ要約をコミットしていない試行だけに掛かる
    """
    rows = conn.execute(
        """SELECT j.* FROM processing_jobs j JOIN meetings m ON m.id = j.meeting_id
           WHERE j.job_type = 'synthesize_minutes' AND j.status IN ('leased','processing')
             AND j.lease_until IS NOT NULL AND j.lease_until < ?
             AND j.input_transcript_version IS NOT NULL AND j.input_transcript_version != m.transcript_version""",
        (now,),
    ).fetchall()
    return [_row(Job, r) for r in rows]


def requeue_job(conn: sqlite3.Connection, job_id: str, owner: str, attempts: int) -> bool:
    """実行中の試行を取り消し、同じ行を pending に戻す（lease の現行の所有者だけ。試行回数は戻す）。

    ハンドラが結果を捨ててやり直すときに使う（handle_summary：合成の間に transcript の版が進んだ）。Sweeper も、合成の途中で
    落ちた要約の試行の版が古いときに使う（sweeper.sweep_once。lease を外す前に呼ぶ）。lease を外すので、
    戻った後の Runner の finish_job（lease_owner と attempts の条件）は 0 行になり、この試行を completed にしない。
    """
    cur = conn.execute(
        """UPDATE processing_jobs
           SET status = 'pending', attempts = attempts - 1, lease_owner = NULL, lease_until = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?)
           WHERE id = ? AND lease_owner = ? AND attempts = ?""",
        (now_ms(), job_id, owner, attempts),
    )
    return cur.rowcount == 1


def reset_job_for_rerun(conn: sqlite3.Connection, meeting_id: str, job_type: JobType) -> None:
    """merge / summary の再実行：同じ行を pending に戻す（基本設計 §8.5）。"""
    conn.execute(
        "UPDATE processing_jobs SET status = 'pending', attempts = 0, error_class = NULL, last_error = NULL, next_run_at = 0, updated_at = MAX(updated_at + 1, ?) WHERE meeting_id = ? AND job_type = ?",
        (now_ms(), meeting_id, job_type),
    )


# ---- transcript_segments ----

_SEGMENT_COLUMNS = ("id, meeting_id, chunk_id, source, segment_index, start_ms, end_ms, text, normalized_text, "
                    "language, confidence, no_speech_prob, merged_version, merge_reason, speaker_id, speaker_confidence, created_at")


def insert_segments(conn: sqlite3.Connection, segments: list[Segment], *,
                    job_id: str, owner: str, attempts: int, staged: bool = False) -> int:
    """UNIQUE (chunk_id, segment_index) + INSERT OR IGNORE（Invariant 5）。

    書き込み前に lease を検証する。完了報告を弾くだけでは不十分で、リースが切れた旧ワーカーの
    結果が先に UNIQUE 行を埋めると、正規の再試行の結果が INSERT OR IGNORE で黙って捨てられる。
    検証と INSERT は同じトランザクションで行う（呼び出し側が write() で開いている）。
    staged=True は撮り直しの結果を staged_segments に書く（先に stage_replacement を呼ぶ）。
    """
    if not lease_is_current(conn, job_id, owner, attempts):
        return 0        # 失効したワーカーの結果は破棄する
    table = "staged_segments" if staged else "transcript_segments"
    n = 0
    for s in segments:
        cur = conn.execute(
            f"INSERT OR IGNORE INTO {table} ({_SEGMENT_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (s.id, s.meeting_id, s.chunk_id, s.source, s.segment_index, s.start_ms, s.end_ms, s.text,
             s.normalized_text, s.language, s.confidence, s.no_speech_prob, s.merged_version, s.merge_reason,
             s.speaker_id, s.speaker_confidence, s.created_at),
        )
        n += cur.rowcount
    return n


def insert_sync_sample(conn: sqlite3.Connection, meeting_id: str, source: str, sequence_no: int,
                       sampled_at: int, drift_ms: float) -> None:
    """基本設計 §16.3.1。冪等再送で重複しないよう INSERT OR IGNORE。"""
    conn.execute(
        """INSERT OR IGNORE INTO sync_samples
           (meeting_id, source, sequence_no, sampled_at_epoch_ms, frame_clock_drift_ms, created_at)
           VALUES (?,?,?,?,?,?)""",
        (meeting_id, source, sequence_no, sampled_at, drift_ms, now_ms()),
    )


# mic と system は開始時刻が違うので sequence_no では揃わない。時刻が最も近いものを組にする。
# 片側が停止した後の孤立サンプルを拾わないよう、30 秒（Chunk 1 個ぶん）より離れた組は捨てる。
SYNC_PAIR_MAX_GAP_MS = 30_000


def sync_drift_percentiles(conn: sqlite3.Connection, meeting_id: str) -> dict[str, float] | None:
    """基本設計 §16.3.1。保存済みサンプルから p95 / p99 を返す。system が無ければ None。

    毎回 SQLite から計算するので、サーバーを再起動しても同じ値になる（メモリ上のキャッシュを持たない）。
    """
    rows = conn.execute(
        "SELECT source, sampled_at_epoch_ms AS t, frame_clock_drift_ms AS d FROM sync_samples WHERE meeting_id = ? ORDER BY t",
        (meeting_id,),
    ).fetchall()
    mic = [(r["t"], r["d"]) for r in rows if r["source"] == "mic"]
    system = [(r["t"], r["d"]) for r in rows if r["source"] == "system"]
    if not mic or not system:
        return None
    deltas: list[float] = []
    for t_sys, d_sys in system:
        t_mic, d_mic = min(mic, key=lambda m: abs(m[0] - t_sys))
        if abs(t_mic - t_sys) > SYNC_PAIR_MAX_GAP_MS:
            continue
        delta = abs(d_mic - d_sys)
        if math.isfinite(delta):      # 有限の値どうしでも、差は無限大になりうる。JSON にできず、会議の詳細が 500 になる
            deltas.append(delta)
    if not deltas:
        return None
    deltas.sort()
    return {"p95": _percentile(deltas, 95), "p99": _percentile(deltas, 99)}


def _percentile(sorted_values: list[float], p: int) -> float:
    """nearest-rank。クライアント §6 の percentile と同じ定義にする。"""
    idx = min(len(sorted_values) - 1, max(0, math.ceil(p / 100 * len(sorted_values)) - 1))
    return sorted_values[idx]


def list_segments(conn: sqlite3.Connection, meeting_id: str, merged_version: int | None = None) -> list[Segment]:
    if merged_version is None:
        rows = conn.execute(
            "SELECT * FROM transcript_segments WHERE meeting_id = ? ORDER BY source, start_ms, segment_index", (meeting_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM transcript_segments WHERE meeting_id = ? AND merged_version = ? ORDER BY start_ms, source",
            (meeting_id, merged_version),
        ).fetchall()
    return [_row(Segment, r) for r in rows]


def delete_segments_of_chunk(conn: sqlite3.Connection, chunk_id: str) -> None:
    conn.execute("DELETE FROM transcript_segments WHERE chunk_id = ?", (chunk_id,))


def has_merged_segments(conn: sqlite3.Connection, chunk_id: str) -> bool:
    """一度 merge を通った行（merge_reason が付く）が Chunk にあるか。公開中の版に載っていることがあるので、その場で消さずに
    入れ替えの経路（stage_replacement）で置き換える（§12 handle_transcribe・on_vad_completed。STT の再実行の後の Chunk）。

    merge を通っていない行（ハンドラが Chunk の completed と同じトランザクションで書いた直後の行。Phase 3 の Live の結果）は含めない。
    """
    return conn.execute(
        "SELECT 1 FROM transcript_segments WHERE chunk_id = ? AND merge_reason IS NOT NULL LIMIT 1", (chunk_id,)
    ).fetchone() is not None


def stage_replacement(conn: sqlite3.Connection, meeting_id: str, chunk_id: str) -> None:
    """完了済みの Chunk の撮り直しを始める。前の撮り直しでまだ merge されていない結果は捨てる（staged_segments は CASCADE）。

    この時点で終わっていない merge ジョブ（一意制約で多くて 1 行）の id を控える（has_replacements_staged_during）
    """
    conn.execute("DELETE FROM segment_replacements WHERE chunk_id = ?", (chunk_id,))
    open_merge = conn.execute(
        "SELECT id FROM processing_jobs WHERE meeting_id = ? AND job_type = 'merge_transcript' "
        "AND status IN ('pending','leased','processing','retrying')",
        (meeting_id,),
    ).fetchone()
    conn.execute("INSERT INTO segment_replacements (chunk_id, meeting_id, created_at, staged_during_merge) VALUES (?,?,?,?)",
                 (chunk_id, meeting_id, now_ms(), open_merge["id"] if open_merge is not None else None))


def promote_replacements(conn: sqlite3.Connection, meeting_id: str) -> int:
    """撮り直した Chunk の segments を staged_segments から transcript_segments へ入れ替える。戻り値は Chunk 数。

    run_merge が版を上げるのと同じトランザクションで呼ぶ。merge が失敗すれば入れ替えごと巻き戻り、公開中の版が残る。
    消した行を引用している要約は書き換えない。クライアントが表示中の transcript と照合して、生成時の引用として出す（基本設計 §12.7）。
    """
    rows = conn.execute("SELECT chunk_id FROM segment_replacements WHERE meeting_id = ? ORDER BY chunk_id", (meeting_id,)).fetchall()
    for r in rows:
        conn.execute("DELETE FROM transcript_segments WHERE chunk_id = ?", (r["chunk_id"],))
        conn.execute(f"INSERT INTO transcript_segments ({_SEGMENT_COLUMNS}) SELECT {_SEGMENT_COLUMNS} FROM staged_segments WHERE chunk_id = ?",
                     (r["chunk_id"],))
    conn.execute("DELETE FROM segment_replacements WHERE meeting_id = ?", (meeting_id,))
    return len(rows)


def has_replacements(conn: sqlite3.Connection, meeting_id: str) -> bool:
    """まだ merge で入れ替えていない撮り直し（segment_replacements）があるか。"""
    return conn.execute("SELECT 1 FROM segment_replacements WHERE meeting_id = ? LIMIT 1", (meeting_id,)).fetchone() is not None


def has_replacements_staged_during(conn: sqlite3.Connection, meeting_id: str, merge_job_id: str) -> bool:
    """merge_job_id の merge が終わる前に置いた、まだ入れ替えていない撮り直しがあるか（pipeline.on_job_failed の merge の分岐）。"""
    return conn.execute(
        "SELECT 1 FROM segment_replacements WHERE meeting_id = ? AND staged_during_merge = ? LIMIT 1", (meeting_id, merge_job_id)
    ).fetchone() is not None


def set_merge_result(conn: sqlite3.Connection, segment_id: str, merged_version: int | None, reason: str) -> None:
    conn.execute(
        "UPDATE transcript_segments SET merged_version = ?, merge_reason = ? WHERE id = ?",
        (merged_version, reason, segment_id),
    )


# ---- summaries / notes ----

def insert_summary(conn: sqlite3.Connection, s: SummaryVersion) -> None:
    conn.execute(
        """INSERT INTO meeting_summary_versions
           (id, meeting_id, version, transcript_version, model_name, prompt_version, result_json,
            raw_response_json, validation_json, generated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (s.id, s.meeting_id, s.version, s.transcript_version, s.model_name, s.prompt_version, s.result_json,
         s.raw_response_json, s.validation_json, s.generated_at),
    )


def latest_summary(conn: sqlite3.Connection, meeting_id: str, version: int | None = None) -> SummaryVersion | None:
    if version is None:
        row = conn.execute(
            "SELECT * FROM meeting_summary_versions WHERE meeting_id = ? ORDER BY version DESC LIMIT 1", (meeting_id,)
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM meeting_summary_versions WHERE meeting_id = ? AND version = ?", (meeting_id, version)
        ).fetchone()
    return _row(SummaryVersion, row)


def next_summary_version(conn: sqlite3.Connection, meeting_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(version), 0) AS v FROM meeting_summary_versions WHERE meeting_id = ?", (meeting_id,)
    ).fetchone()
    return int(row["v"]) + 1


def get_notes(conn: sqlite3.Connection, meeting_id: str) -> Notes | None:
    return _row(Notes, conn.execute("SELECT * FROM meeting_notes WHERE meeting_id = ?", (meeting_id,)).fetchone())


def notes_revision(conn: sqlite3.Connection, meeting_id: str) -> int:
    """次の保存が If-Match に使う revision。ノートがまだ無ければ最初の番号（0。同じ ID の会議を前に削除していれば delete_meeting が控えた番号）。"""
    row = conn.execute(
        """SELECT COALESCE((SELECT revision FROM meeting_notes WHERE meeting_id = ?),
                           (SELECT revision FROM retired_note_revisions WHERE meeting_id = ?), 0) AS revision""",
        (meeting_id, meeting_id),
    ).fetchone()
    return int(row["revision"])


def put_notes(conn: sqlite3.Connection, meeting_id: str, blocknote_json: str, expected_revision: int,
              last_applied_summary_version: int | None, *, keep_summary_version: bool = False) -> Notes | None:
    """楽観ロック。expected_revision が現在値（notes_revision。まだ無ければ最初の番号）と一致しなければ None（呼び出し側が 409）。無条件の上書きはできない。

    last_applied_summary_version の None は「要約を反映していない」で、前の値を消す。要求が省略したときは keep_summary_version=True で前の値を残す
    """
    if expected_revision != notes_revision(conn, meeting_id):
        return None
    t = now_ms()
    current = get_notes(conn, meeting_id)
    if current is None:
        conn.execute(
            "INSERT INTO meeting_notes (meeting_id, blocknote_json, revision, last_applied_summary_version, updated_at) VALUES (?,?,?,?,?)",
            (meeting_id, blocknote_json, expected_revision + 1, last_applied_summary_version, t),
        )
        return get_notes(conn, meeting_id)
    if keep_summary_version:
        last_applied_summary_version = current.last_applied_summary_version
    conn.execute(
        "UPDATE meeting_notes SET blocknote_json = ?, revision = revision + 1, last_applied_summary_version = ?, updated_at = ? WHERE meeting_id = ?",
        (blocknote_json, last_applied_summary_version, t, meeting_id),
    )
    return get_notes(conn, meeting_id)


# ---- settings / metrics ----

def get_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
    return {r["key"]: json.loads(r["value_json"]) for r in rows}


def put_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO settings (key, value_json, updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
        (key, json.dumps(value), now_ms()),
    )


def record_metric(conn: sqlite3.Connection, metric: str, amount: float, *, model_name: str | None = None,
                  meeting_id: str | None = None) -> None:
    conn.execute(
        "INSERT INTO usage_metrics (metric, model_name, meeting_id, amount, recorded_at) VALUES (?,?,?,?,?)",
        (metric, model_name, meeting_id, amount, now_ms()),
    )
```

---

# 9. ハードウェア検出 `hw/detect.py` と区分 `hw/tiers.py`

基本設計 §7.1〜§7.2 の実装。検出は失敗しても例外を上げず、保守的な区分（`cpu_only`）に落ちる。

**区分（`tier`）と実行デバイス（`device`）は別のもの**として扱う。区分は「どの大きさのモデルを候補にするか」で、Apple Silicon は物理メモリから `gpu_*` になる。実行デバイスは「faster-whisper をどこで動かすか」で、CUDA があるときだけ `cuda`、それ以外（Apple Silicon・GPU なし）は `cpu` の `int8` になる（基本設計 §7.2。faster-whisper は Metal を使わない）。`SttCandidate.device` が `STTRequest.device` を経て `WhisperModel(device=...)` まで届く。`compute_type` から `device` を推測する箇所を作らない（`int8` は CUDA でも CPU でも動くので推測できない）。

**GPU の名前と VRAM は、推論に使う GPU（CUDA の論理デバイス 0）のものを使う**（`_execution_gpu`）。`nvidia-smi` は `CUDA_VISIBLE_DEVICES` を見ずに全部の GPU を PCI の順に並べるので、先頭の行とは限らない。別の GPU の容量で決めると、区分・モデル・STT と LLM を重ねてよいかを誤る。CUDA の番号は既定では速い順なので、行と対応するのは、UUID で指定したときと、`CUDA_DEVICE_ORDER=PCI_BUS_ID` のときだけ。どちらでもなければ、全部の行が同じ（1 枚だけの場合を含む）ときに限って使い、分からなければ VRAM を不明（区分は `gpu_small`）にする。性能の違う GPU を 2 枚以上積んだマシンでは、どちらかを指定すると正しい区分になる。

**LLM の大きさはモデル名の表記の全体で読む**（`llm_size_b`。「7b」「1.5b」）。部分文字列で比べると、「13b」が「3b」に、「3.8b」が「8b」に当たり、小さい区分で大きいモデルを選ぶ。MoE の「8x7b」「30b-a3b」の後ろ半分にも当てない。STT と LLM を重ねてよいかの判定（`allow_concurrent_stt_and_llm`、基本設計 §5.2）には、選んだ LLM の目安（`estimate_llm_bytes`）を使い、STT の目安はワーカーの本数（`stt_workers`）分を引く。ワーカーは 1 本ずつモデルを抱え、ジョブが終わっても手放さないので、走っている数では数えない。§7.2 の表に無い大きさは、それ以上で最小の表の値で見積もる（9B は 13B 級の 8 GiB）。表は q4 の値なので、名前に量子化の表記（「q8_0」「int8」「fp16」「bf16」など）があれば、ビット数に合わせて増やす（`_llm_quant_factor`。q8 は 2 倍、fp16 は 4 倍。q4 より小さくても減らさない）。増やさないと、`llama3.1:8b-instruct-fp16`（約 16 GB）を 5 GiB とみなし、6 GiB の GPU で選んだり STT と重ねたりする。表の最大を超えるモデル・名前から大きさを読めないモデル（「mistral:latest」）は見積もれないので重ねず、STT が終わってから要約する。STT の側も、利用者が区分の候補に無いモデルを指定したとき（`gpu_medium` に `large-v3`）は、表のそのモデルの最大の値で見積もる（`_forced_stt_bytes`。0 にすると、場所を取らないとみなして重ねる）。選定中のモデルと違うモデルで走るジョブ（再実行で指定したモデル・前のモデルのままの会議）は、ジョブごとに同じ規則で見積もる（`stt_candidate`。§13 `allowed_types`）。目安は候補を絞るための値で、重ねても OOM しない保証ではない（OOM は従来どおり retryable）。

```python
# minutes_local/hw/detect.py
"""起動時のハードウェア検出。すべての検出は失敗時にフォールバック値を返す。"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GpuInfo:
    available: bool
    name: str | None
    vram_bytes: int | None
    backend: str | None  # "cuda" | "apple" | None


@dataclass(frozen=True)
class Hardware:
    gpu: GpuInfo
    cpu_cores: int
    total_memory_bytes: int
    free_disk_bytes: int


def _execution_gpu(listed: list[str]) -> tuple[str, str] | None:
    """nvidia-smi の行（index, uuid, name, memory.total）から、推論に使う GPU（CUDA の論理デバイス 0）の (名前, メモリ) を選ぶ。分からなければ None。

    nvidia-smi は CUDA_VISIBLE_DEVICES を見ずに、全部の GPU を PCI の順に並べる。先頭の行を使うと、別の GPU の容量で区分・モデル・重ねてよいかを決める。
    CUDA の番号は既定では速い順（CUDA_DEVICE_ORDER=FASTEST_FIRST）なので、番号で行と対応するのは PCI_BUS_ID を指定したときだけ。UUID なら
    順序によらず対応する。どちらでもなければ、どの行も同じ（1 枚だけの場合を含む）ときだけ使う
    """
    rows = [(index, uuid, *rest.rsplit(", ", 1)) for index, uuid, rest in (line.split(", ", 2) for line in listed)]
    first = os.environ.get("CUDA_VISIBLE_DEVICES", "").split(",")[0].strip()
    if first.upper().startswith("MIG-"):
        return None                      # GPU を分割した一部。行の容量は 1 枚の全体の値
    if first.upper().startswith("GPU-"):
        matched = [r for r in rows if r[1].upper().startswith(first.upper())]
    elif os.environ.get("CUDA_DEVICE_ORDER") == "PCI_BUS_ID":
        matched = [r for r in rows if r[0] == (first or "0")]
    else:
        matched = rows
    found = {(name, memory) for _index, _uuid, name, memory in matched}
    return found.pop() if len(found) == 1 else None


def _detect_cuda() -> GpuInfo | None:
    try:
        import ctranslate2  # type: ignore[import-not-found]
        if ctranslate2.get_cuda_device_count() <= 0:
            return None
    except Exception:
        return None
    name: str | None = None
    vram: int | None = None
    smi = shutil.which("nvidia-smi")
    if smi is not None:
        try:
            out = subprocess.run(
                [smi, "--query-gpu=index,uuid,name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5, check=False,
            ).stdout.strip().splitlines()
            chosen = _execution_gpu(out)
            if chosen is not None:
                vram = int(float(chosen[1])) * 1024 * 1024
                name = chosen[0]
        except (subprocess.SubprocessError, ValueError, OSError):
            pass
    return GpuInfo(available=True, name=name, vram_bytes=vram, backend="cuda")


def _detect_apple(total_memory: int) -> GpuInfo | None:
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return None
    # 統合メモリ：物理メモリの 50% を暫定 VRAM 相当とする（基本設計 §7.1）
    return GpuInfo(available=True, name="apple-silicon", vram_bytes=total_memory // 2, backend="apple")


def _total_memory() -> int:
    try:
        import psutil
        return int(psutil.virtual_memory().total)
    except Exception:
        return 0


def detect(data_dir: Path) -> Hardware:
    total_mem = _total_memory()
    gpu = _detect_cuda() or _detect_apple(total_mem) or GpuInfo(False, None, None, None)
    try:
        cores = os.cpu_count() or 1
    except Exception:
        cores = 1
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(data_dir).free
    except OSError:
        free = 0
    return Hardware(gpu=gpu, cpu_cores=cores, total_memory_bytes=total_mem, free_disk_bytes=free)
```

```python
# minutes_local/hw/tiers.py
"""基本設計 §7.2 の区分表とモデル選定規則。数値は候補を絞る閾値であり精度の保証ではない。"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Literal

from .detect import Hardware

Tier = Literal["gpu_large", "gpu_medium", "gpu_small", "cpu_only"]
GIB = 1024 ** 3
CPU_COMPUTE_TYPE = "int8"


@dataclass(frozen=True)
class SttCandidate:
    name: str
    compute_type: str
    estimated_memory_bytes: int
    device: str = "cpu"     # "cuda" | "cpu"。compute_type からは推測しない（int8 は CUDA でも CPU でも動く）


@dataclass(frozen=True)
class LlmCandidate:
    size_b: float           # パラメータ数（10 億）。Ollama のモデル名の大きさの表記と比べる（llm_size_b）
    estimated_memory_bytes: int


# 優先順。installed かつ予算内の最初のものを採用する。
STT_CANDIDATES: dict[Tier, tuple[SttCandidate, ...]] = {
    "gpu_large": (
        SttCandidate("large-v3", "float16", 3 * GIB, "cuda"),
        SttCandidate("medium", "float16", int(1.5 * GIB), "cuda"),
        SttCandidate("small", "float16", int(0.6 * GIB), "cuda"),
    ),
    "gpu_medium": (
        SttCandidate("medium", "int8_float16", 1 * GIB, "cuda"),
        SttCandidate("small", "int8_float16", int(0.5 * GIB), "cuda"),
        SttCandidate("base", "int8_float16", int(0.3 * GIB), "cuda"),
    ),
    "gpu_small": (
        SttCandidate("small", "int8", int(0.5 * GIB), "cuda"),
        SttCandidate("base", "int8", int(0.3 * GIB), "cuda"),
        SttCandidate("tiny", "int8", int(0.15 * GIB), "cuda"),
    ),
    "cpu_only": (
        SttCandidate("base", "int8", int(0.3 * GIB)),
        SttCandidate("tiny", "int8", int(0.15 * GIB)),
    ),
}

LLM_CANDIDATES: dict[Tier, tuple[LlmCandidate, ...]] = {
    "gpu_large": (LlmCandidate(13, 8 * GIB), LlmCandidate(8, 5 * GIB)),
    "gpu_medium": (LlmCandidate(8, 5 * GIB), LlmCandidate(7, int(4.5 * GIB))),
    "gpu_small": (LlmCandidate(7, int(4.5 * GIB)), LlmCandidate(3, 2 * GIB)),
    "cpu_only": (LlmCandidate(3, 2 * GIB), LlmCandidate(1.5, int(1.2 * GIB))),
}
# モデル名の大きさの表記（「7b」「1.5b」）。前後に英数字や「.」が続けば別の表記の一部なので当てない
# （「13b」の「3b」、「3.8b」の「8b」、MoE の「8x7b」の「7b」・「30b-a3b」の「3b」）。桁数を限るのは、長い数字の列で照合の時間が延びないようにするため
_LLM_SIZE = re.compile(r"(?<![a-z0-9.])(\d{1,4}(?:\.\d{1,4})?)b(?![a-z0-9])")
# モデル名の量子化の表記：「q8_0」「iq4_xs」「int8」と、量子化していない「fp16」「bf16」「f32」。表の目安は q4 の値なので、ビット数に合わせて増やす
_LLM_QUANT = re.compile(r"(?<![a-z0-9])(?:(?:i?q|int)(\d)|(?:bf|fp|f)(16|32))(?![0-9])")
_TABLE_QUANT_BITS = 4

# 同一区分内でのダウングレード順（§13）。
STT_DOWNGRADE_ORDER: tuple[str, ...] = ("large-v3", "medium", "small", "base", "tiny")


def classify(hw: Hardware) -> Tier:
    if not hw.gpu.available:
        return "cpu_only"
    if hw.gpu.backend == "apple":
        mem = hw.total_memory_bytes
        if mem >= 32 * GIB:
            return "gpu_large"
        if mem >= 16 * GIB:
            return "gpu_medium"
        return "gpu_small"
    vram = hw.gpu.vram_bytes or 0
    if vram >= 12 * GIB:
        return "gpu_large"
    if vram >= 6 * GIB:
        return "gpu_medium"
    return "gpu_small"


def max_concurrent_stt(tier: Tier, cpu_cores: int) -> int:
    if tier == "gpu_large":
        return 2
    if tier == "cpu_only" and cpu_cores >= 8:
        return 2
    return 1


def _forced_stt_bytes(name: str) -> int:
    """区分の候補に無いモデルを指定したときの目安メモリ。どの区分のどの計算型の値かを問わず、表のそのモデルの最大（少なく見積もらない）。
    0 にすると、VRAM 予算の判定（allow_concurrent_stt_and_llm）が場所を取らないとみなし、大きい STT と LLM を重ねる。
    配置できるモデル（models_dir.WHISPER_MODELS）はすべて表にある。表に無い名前は、表全体の最大にする。"""
    table = [c for candidates in STT_CANDIDATES.values() for c in candidates]
    return max(c.estimated_memory_bytes for c in ([c for c in table if c.name == name] or table))


def for_backend(c: SttCandidate, backend: str | None) -> SttCandidate:
    """候補を実行デバイスに合わせる。CUDA 以外（Apple Silicon・GPU なし）は CPU の int8（基本設計 §7.2）。

    faster-whisper（CTranslate2）は Metal を使わない。区分表の device="cuda" と float16 / int8_float16 を
    そのまま渡すと、Apple Silicon ではモデルのロードが必ず失敗する（区分は物理メモリで gpu_* になる）。
    """
    if backend == "cuda":
        return c
    return replace(c, device="cpu", compute_type=CPU_COMPUTE_TYPE)


def select_stt(tier: Tier, installed: set[str], budget_bytes: int | None, forced: str | None,
               backend: str | None) -> SttCandidate | None:
    """installed かつ予算内の最初の候補。forced は予算を無視して採用（警告は呼び出し側）。backend は Hardware.gpu.backend。"""
    candidates = STT_CANDIDATES[tier]
    if forced is not None:
        for c in candidates:
            if c.name == forced and forced in installed:
                return for_backend(c, backend)
        # 区分外のモデルが強制指定された場合も候補として返す
        if forced in installed:
            return for_backend(SttCandidate(forced, candidates[-1].compute_type, _forced_stt_bytes(forced), candidates[-1].device), backend)
        return None
    for c in candidates:
        if c.name not in installed:
            continue
        if budget_bytes is not None and c.estimated_memory_bytes > budget_bytes:
            continue
        return for_backend(c, backend)
    return None


def stt_candidate(tier: Tier, name: str, backend: str | None) -> SttCandidate:
    """ジョブ・会議が指定した名前のモデルを、この区分で走らせるときの候補（目安メモリ）。設定で強制指定したとき（select_stt の forced）と同じ規則。"""
    chosen = select_stt(tier, {name}, None, name, backend)
    assert chosen is not None      # installed に name を渡しているので、必ず見つかる
    return chosen


def llm_size_b(name: str) -> float | None:
    """Ollama のモデル名から読んだ大きさ（10 億パラメータ）。表記が無ければ（「mistral:latest」）None。"""
    m = _LLM_SIZE.search(name.lower())
    return float(m.group(1)) if m is not None else None


def _llm_quant_factor(name: str) -> float:
    """q4 の目安に掛ける倍率。表記が無ければ 1（Ollama の既定のタグは q4）。q4 より小さい量子化でも減らさない（少なく見積もらない）。"""
    bits = [int(q or f) for q, f in _LLM_QUANT.findall(name.lower())]
    return max([1.0, *(b / _TABLE_QUANT_BITS for b in bits)])


def select_llm(tier: Tier, available: list[str], budget_bytes: int | None, forced: str | None) -> str | None:
    """区分の候補の順に、予算内で配置済みの最初のモデル。候補に無い大きさしか無ければ、予算内の先頭。予算内に無ければ None（select_stt と同じ）。
    forced は予算を無視して採用する。"""
    if forced is not None:
        return forced if forced in available else None
    fitting = [name for name in available if budget_bytes is None or not _llm_exceeds(name, budget_bytes)]
    for cand in LLM_CANDIDATES[tier]:
        for name in fitting:
            if llm_size_b(name) == cand.size_b:
                return name
    return fitting[0] if fitting else None


def _llm_exceeds(name: str, budget_bytes: int) -> bool:
    """目安メモリが予算を超えるか。大きさを読めない名前（「mistral:latest」）は、超えるとは言えないので False。
    表の最大より大きいモデル（70B など。estimate_llm_bytes は None）は、少なくとも表の最大の値より多く使うものとして比べる。"""
    if llm_size_b(name) is None:
        return False
    estimated = estimate_llm_bytes(name)
    if estimated is not None:
        return estimated > budget_bytes
    return max(c.estimated_memory_bytes for cands in LLM_CANDIDATES.values() for c in cands) * _llm_quant_factor(name) >= budget_bytes


def estimate_llm_bytes(name: str | None) -> int | None:
    """選んだ LLM の目安メモリ（基本設計 §7.2 の表。q4 の値に、名前の量子化の表記に合わせた倍率を掛ける）。見積もれなければ None。

    表に無い大きさは、それ以上で最小の表の値にする（9B は 13B 級の値）。表の最大を超えるもの・名前から大きさを読めないものは見積もらない。
    """
    size = llm_size_b(name) if name is not None else None
    if name is None or size is None:
        return None
    table = min((c.estimated_memory_bytes for cands in LLM_CANDIDATES.values() for c in cands if c.size_b >= size), default=None)
    return None if table is None else int(table * _llm_quant_factor(name))


def downgrade_stt(current: str) -> str | None:
    """1 段小さいモデル名。これ以上落とせなければ None。"""
    if current not in STT_DOWNGRADE_ORDER:
        return None
    i = STT_DOWNGRADE_ORDER.index(current)
    return STT_DOWNGRADE_ORDER[i + 1] if i + 1 < len(STT_DOWNGRADE_ORDER) else None


def is_smaller_stt(name: str, than: str) -> bool:
    """name が than より小さい（STT_DOWNGRADE_ORDER で後ろの）モデルか。表に無い名前は比べられないので False。"""
    if name not in STT_DOWNGRADE_ORDER or than not in STT_DOWNGRADE_ORDER:
        return False
    return STT_DOWNGRADE_ORDER.index(name) > STT_DOWNGRADE_ORDER.index(than)


def allow_concurrent_stt_and_llm(tier: Tier, hw: Hardware, stt: SttCandidate | None, llm_bytes: int | None, stt_workers: int) -> bool:
    """基本設計 §5.2 の VRAM 予算判定。llm_bytes は選んだ LLM の目安（estimate_llm_bytes）。目安なので、重ねても OOM しない保証ではない。
    stt_workers は STT のワーカーの本数。ワーカーは 1 本ずつモデルを抱え、ジョブが終わっても手放さないので、走っている数ではなく本数分を引く。"""
    if tier == "cpu_only":
        return True
    if tier == "gpu_small":
        return False
    if llm_bytes is None:
        return False            # 見積もれない（未選定・大きさ不明・表の最大超え）。小さいとみなさず、STT が終わってから要約する
    vram = hw.gpu.vram_bytes or 0
    used = stt.estimated_memory_bytes * stt_workers if stt is not None else 0
    return vram - used >= llm_bytes
```

---

# 10. ファイル入出力 `storage/files.py`・`storage/models_dir.py`・`storage/model_lock.py`・`storage/deletion.py`

## 10.1 録音ファイル

Phase 1 §12.1 の原子的書き込みと、Phase 1 §16 の WAV ヘッダ検証の Python 版。

`write_atomic` は、rename の後にファイルの親からデータディレクトリまでを同期してから戻る（`sync_directories`）。ファイルの中身だけを同期しても、rename とディレクトリの作成は、それを載せているディレクトリを同期するまで電源断で失われうる。macOS の `fsync` は記憶装置の書き込みキャッシュに渡すところまでしか待たないので、ファイルもディレクトリも `F_FULLFSYNC` まで頼む（`sync_fd`。モデルの取得と DB のチェックポイントも同じ）。頼めないファイルシステム（ネットワーク共有など。`ENOTSUP`・`EINVAL`・`ENOTTY`）では `fsync` までで成功とし、それ以外の失敗は隠さない。2026-12-28 に開発機（Apple Silicon・APFS）で測ると、Chunk 1 つ分（960 KB）で約 4 ms 増える。データディレクトリを載せている親は、起動のたびに同期する（§22 `create_data_dir`）。成功を返すとブラウザは手元の録音を消しうるので、失われる余地を残さない。同期の失敗は保存の失敗として上げる。失敗した時点でファイルは見えているので、やり直しは、ファイルがあることだけを見て成功を返さず、同期してから返す（§21.2 `_sync_stored`）。同期しないのは、ディレクトリを開けない Windows と、仕組みの無いファイルシステム（`EINVAL`・`ENOTSUP`）だけ。Phase 1 の `phase1.py` はファイルの中身だけを同期している（切り替えで消えるので直していない）。

```python
# minutes_local/storage/files.py
"""録音ファイルの原子的書き込み、sha256、WAV ヘッダ検証。"""
from __future__ import annotations

import errno
import hashlib
import os
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

WAV_HEADER_BYTES = 44
WAV_SAMPLE_RATE = 16000
WAV_CHANNELS = 1
WAV_BITS = 16


class InvalidWavError(ValueError):
    pass


@dataclass(frozen=True)
class WavHeader:
    data_bytes: int
    sample_count: int


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_wav_header(data: bytes) -> WavHeader:
    """PCM16 / mono / 16kHz 固定仕様に準拠していなければ InvalidWavError。"""
    if len(data) < WAV_HEADER_BYTES:
        raise InvalidWavError(f"too short: {len(data)} bytes")
    if data[0:4] != b"RIFF" or data[8:12] != b"WAVE" or data[12:16] != b"fmt " or data[36:40] != b"data":
        raise InvalidWavError("missing RIFF/WAVE/fmt/data markers")
    riff_size, = struct.unpack_from("<I", data, 4)
    fmt_size, audio_format, channels, sample_rate, byte_rate, block_align, bits = struct.unpack_from("<IHHIIHH", data, 16)
    data_bytes, = struct.unpack_from("<I", data, 40)
    if fmt_size != 16 or audio_format != 1:
        raise InvalidWavError(f"not PCM (fmt_size={fmt_size}, format={audio_format})")
    if channels != WAV_CHANNELS or sample_rate != WAV_SAMPLE_RATE or bits != WAV_BITS:
        raise InvalidWavError(f"unexpected format ch={channels} sr={sample_rate} bits={bits}")
    if block_align != 2 or byte_rate != 32000:
        raise InvalidWavError("blockAlign/byteRate mismatch")
    if riff_size != 36 + data_bytes:
        raise InvalidWavError("riff size mismatch")
    if WAV_HEADER_BYTES + data_bytes != len(data):
        raise InvalidWavError(f"data size {data_bytes} != actual {len(data) - WAV_HEADER_BYTES}")
    if data_bytes == 0 or data_bytes % 2:
        raise InvalidWavError(f"empty or odd-sized PCM16 data: {data_bytes} bytes")
    return WavHeader(data_bytes=data_bytes, sample_count=data_bytes // 2)


def build_wav(pcm: bytes) -> bytes:
    """テストと FLAC 復元用。PCM16 LE バイト列に 44 バイトヘッダを付ける。"""
    data_bytes = len(pcm)
    header = b"RIFF" + struct.pack("<I", 36 + data_bytes) + b"WAVE" + b"fmt " + struct.pack(
        "<IHHIIHH", 16, 1, WAV_CHANNELS, WAV_SAMPLE_RATE, 32000, 2, WAV_BITS
    ) + b"data" + struct.pack("<I", data_bytes)
    return header + pcm


def chunk_relative_path(meeting_id: str, source: str, sequence_no: int) -> str:
    return f"recordings/{meeting_id}/{source}/{sequence_no:06d}.wav"


def sync_fd(fd: int) -> None:
    """fd の内容を、電源断でも失われないところまで書き出す。

    macOS の fsync は、記憶装置の書き込みキャッシュに渡すところまでしか待たない（man 2 fsync）。その先は F_FULLFSYNC で頼む。
    頼めないファイルシステム（ネットワーク共有など）では fsync までで成功とする。書き出しそのものの失敗は、どちらも呼び出し側へ上げる
    """
    os.fsync(fd)
    if sys.platform != "darwin":
        return
    import fcntl      # Windows には無い
    try:
        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOTTY):
            raise


def sync_directories(leaf: Path, top: Path) -> None:
    """leaf から親をたどって top まで（両端を含む。top は leaf の祖先か leaf 自身）のディレクトリを同期する。

    rename とディレクトリの作成は、それを載せているディレクトリを同期するまで、電源断で失われうる。失敗は呼び出し側へ上げる。
    同期の仕組みが無い環境では何もしない：Windows はディレクトリを開いて同期できず、EINVAL・ENOTSUP はファイルシステムが対応していない
    （どちらも、保存に失敗したわけではない）
    """
    if sys.platform.startswith("win"):
        return
    for directory in (leaf, *leaf.parents):
        fd = os.open(directory, os.O_RDONLY)
        try:
            sync_fd(fd)
        except OSError as e:
            if e.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise
        finally:
            os.close(fd)
        if directory == top:
            return


def write_atomic(data_dir: Path, relative_path: str, data: bytes) -> Path:
    """書き込みごとに一意な {path}.{ランダム}.part に書き、fsync 後に rename し、ディレクトリを同期する（Phase 1 §12.1）。

    ディレクトリは、作ったかどうかを問わず data_dir まで同期する。作ったものだけにすると、同期に失敗した後のやり直し
    （ディレクトリは既にある）が、同期しないまま成功を返す
    """
    final = data_dir / relative_path
    final.parent.mkdir(parents=True, exist_ok=True)
    # 同時書き込みで一時ファイルを奪い合わないよう、書き込みごとに一意な .part を使う
    fd, part = tempfile.mkstemp(dir=final.parent, prefix=final.name + ".", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            sync_fd(f.fileno())
        os.replace(part, final)
    except BaseException:
        Path(part).unlink(missing_ok=True)
        raise
    sync_directories(final.parent, data_dir)
    return final


def read_pcm(data_dir: Path, relative_path: str, expected_sha256: str | None = None) -> bytes:
    """WAV を読み、ヘッダ検証と sha256 照合を行い、PCM 本体を返す。"""
    path = data_dir / relative_path
    if not path.exists():
        raise InvalidWavError(f"file missing: {relative_path}")
    data = path.read_bytes()
    if expected_sha256 is not None and sha256_hex(data) != expected_sha256:
        raise InvalidWavError(f"sha256 mismatch: {relative_path}")
    parse_wav_header(data)
    return data[WAV_HEADER_BYTES:]
```

## 10.2 モデル配置と明示ダウンロード

基本設計 §7.4。`httpx` を使う 2 モジュールのうちの 1 つ。allowlist 外のホストには接続しない。

| 規則 | 内容 |
| --- | --- |
| 取得するファイル | モデルごとに違う（`whisper_files`）。`large-v3` だけ `vocabulary.json` と `preprocessor_config.json` を持つ |
| 順序 | `model.bin` を最後に取る。配置済みの判定は `model.bin` の有無なので、途中で失敗したモデルが配置済みに見えない |
| 作業場所 | 全ファイルを、配置済みの場所ではなく同じ親の `.{name}.staging` に取る（`prepare_whisper_download`）。配置済みの場所へ 1 つずつ置くと、途中で失敗した取り直しで新しい設定と古い重みが混ざり、`model.bin` があるので配置済みに見える。取得の間は、前のモデルと合わせて 2 つ分の空きが要る |
| 同期 | 1 ファイルごとに、内容を同期 → `.part` から置き換え → データディレクトリまでのディレクトリを同期、の順に行ってから次へ進む。同期しないと、電源断で先のファイルが欠けたまま `model.bin` だけが残り、壊れたモデルを配置済みとみなす。失敗したら `.part` を消して `failed` にし、もう一度取得できる |
| 置き換え | 全ファイルがそろった後に、モデルのディレクトリごと置き換える（`publish_whisper_model`）：前のモデルを `.{name}.previous` に退ける → 作業場所を移す → ディレクトリを同期 → 前のモデルを消す。途中で失敗したら前のモデルを戻して `failed` にする（初めての取得なら配置済みにしない）。前のモデルを消せないだけなら成功とし、残りは次の片付けで消す。ディレクトリごとなので、利用者がそのモデルのディレクトリに足したファイルも残らない（リンクを置いていたときは、リンクだけを消し、リンク先は触らない）。同じモデルを読み込んでいる間は、置き換えを待つ（§10.3） |
| 途中で落ちたとき | 前のモデルを退けた後・新しいモデルを置く前に落ちると、どちらも配置済みに見えない。`serve` がロックを取った後（`settle_whisper_downloads`。§22）と、次の取得の始めに、前のモデルを戻し、作業場所を消す。ロックを取らない `doctor` からは呼ばない（動いているサーバーの取得中のファイルを消す） |
| リダイレクト | 1 段ずつ自前でたどり、要求を出す前に行き先を allowlist（https のみ）で確かめる。最大 5 段 |
| 結果の伝え方 | `ModelDownloads`（`AppContext.downloads`）に状態を持ち、`GET /v1/models` の `downloads` で返す。失敗（許可外のホストを含む）は理由つきの `failed` |
| 取得後 | `refresh_stt` で選定に入れる。再起動は要らない。選び直しに失敗しても、モデルは置けているので `completed` にし、失敗はログに残す（結果を記録しないと、いつまでも取得中に見える）。`GET /v1/models` のたびに選び直すので、次に設定画面を開けば選定に入る |

基本設計 §7.4 の「ダウンロード中は `/v1/health.status = "degraded"`」は本書では実装していない（Phase 1 のクライアントが `degraded` をどう扱うかの確認が先。§26 の残課題）。

```python
# minutes_local/storage/models_dir.py
"""モデルファイルの配置確認と、明示操作によるダウンロード（Zero External Data Egress の唯一の例外）。"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from .files import sync_directories, sync_fd
from .model_lock import model_files_lock

log = logging.getLogger(__name__)

WHISPER_MODELS = ("tiny", "base", "small", "medium", "large-v3")
# faster-whisper の CTranslate2 モデル配布元（Systran/faster-whisper-*）と、そのリダイレクト先。
# 2026-11-13 に確認：huggingface.co の resolve/main/model.bin は us.aws.cdn.hf.co へ 302 する。cdn-lfs* は以前の配布先。
# 配布元が CDN を変えると、取得は「許可外のホスト」として失敗する（黙って通さない）。そのときはここに足す（基本設計 §28）。
DOWNLOAD_ALLOWLIST: frozenset[str] = frozenset({
    "huggingface.co", "us.aws.cdn.hf.co", "cdn-lfs.huggingface.co", "cdn-lfs-us-1.huggingface.co",
})
MAX_REDIRECTS = 5
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class DisallowedHostError(RuntimeError):
    pass


def whisper_model_dir(models_dir: Path, name: str) -> Path:
    return models_dir / "whisper" / name


def whisper_files(name: str) -> tuple[str, ...]:
    """モデルごとの取得ファイル（2026-11-13 に配布元のファイル一覧で確認）。model.bin は必ず最後。

    large-v3 だけ語彙が vocabulary.json で、preprocessor_config.json（メル 128 本）を持つ。これがないと
    faster-whisper は 80 本の既定値で特徴量を作り、モデルと合わない。
    配置済みの判定は model.bin の有無（installed_whisper_models）なので、model.bin を最後に取れば、
    途中で失敗したモデルが配置済みに見えることがない。
    """
    vocabulary = ["vocabulary.json", "preprocessor_config.json"] if name == "large-v3" else ["vocabulary.txt"]
    return ("config.json", "tokenizer.json", *vocabulary, "model.bin")


def installed_whisper_models(models_dir: Path) -> set[str]:
    """model.bin が存在するモデルを配置済みとみなす。"""
    found: set[str] = set()
    for name in WHISPER_MODELS:
        if (whisper_model_dir(models_dir, name) / "model.bin").exists():
            found.add(name)
    return found


def silero_model_path(models_dir: Path) -> Path | None:
    p = models_dir / "vad" / "silero_vad.onnx"
    return p if p.exists() else None


def assert_allowed_host(url: str) -> None:
    """https かつ allowlist のホストだけを通す。"""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or host not in DOWNLOAD_ALLOWLIST:
        raise DisallowedHostError(f"download url not allowed: {parsed.scheme}://{host}")


def download_file(url: str, dest: Path, *, client: httpx.Client | None = None,
                  progress: Callable[[int, int | None], None] | None = None, root: Path | None = None) -> Path:
    """allowlist 検査 → .part にストリーム書き込み → 同期 → rename → ディレクトリの同期。会議データは一切送らない（ヘッダも本文も付けない）。

    戻った時点で、ファイルの内容と名前はディスクに残っている。配置済みの判定は model.bin の有無だけ（whisper_files が最後に置く）なので、
    同期しないと、電源断で先のファイルが欠けたまま model.bin だけが残り、壊れたモデルを配置済みとみなす。
    root は同期するディレクトリの上端（dest の祖先。省略すれば dest の親だけ）。

    リダイレクトは httpx に任せず 1 段ずつたどり、**要求を出す前に**行き先を allowlist で確かめる。
    任せると、許可外のホストへ要求を出した後でしか行き先を検査できない（外向き通信の例外を allowlist の外へ広げる）。
    失敗したら .part を消す。置き換えの後のディレクトリの同期に失敗したときは、新しく置いたファイルも消す（残すと、失敗と知らせた取得の
    model.bin が配置済みに見える）。前からあったファイルを置き換えたときは消さない（配置済みだったモデルまで使えなくなる）。
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    own_client = client is None
    c = client or httpx.Client(timeout=60.0)
    try:
        current = url
        for _ in range(MAX_REDIRECTS + 1):
            assert_allowed_host(current)
            with c.stream("GET", current, follow_redirects=False) as r:
                if r.status_code in REDIRECT_STATUSES:
                    location = r.headers.get("location")
                    if not location:
                        raise RuntimeError(f"redirect without Location from {urlparse(current).hostname}")
                    current = urljoin(current, location)
                    continue
                r.raise_for_status()
                total = int(r.headers.get("content-length", "0")) or None
                done = 0
                with part.open("wb") as f:
                    for block in r.iter_bytes(1024 * 1024):
                        f.write(block)
                        done += len(block)
                        if progress is not None:
                            progress(done, total)
                    f.flush()
                    sync_fd(f.fileno())
            existed = dest.exists()
            part.replace(dest)
            try:
                sync_directories(dest.parent, root if root is not None else dest.parent)
            except OSError:
                if not existed:
                    dest.unlink(missing_ok=True)
                raise
            return dest
        raise RuntimeError(f"too many redirects (> {MAX_REDIRECTS})")
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    finally:
        if own_client:
            c.close()


def _whisper_staging_dir(models_dir: Path, name: str) -> Path:
    """取得の作業場所。モデルの一覧（WHISPER_MODELS）に無い名前なので、配置済みには見えない。置き換えは rename なので同じ親に置く。"""
    return models_dir / "whisper" / f".{name}.staging"


def _whisper_previous_dir(models_dir: Path, name: str) -> Path:
    """置き換えの間だけ、前のモデルを退けておく場所。"""
    return models_dir / "whisper" / f".{name}.previous"


def _discard(path: Path) -> None:
    """ディレクトリを丸ごと消す（利用者が置いたリンクなら、リンクだけ）。無ければ何もしない。"""
    if path.is_symlink():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def _settle_whisper_download(models_dir: Path, name: str) -> None:
    final, previous = whisper_model_dir(models_dir, name), _whisper_previous_dir(models_dir, name)
    if os.path.lexists(previous) and not os.path.lexists(final):
        previous.rename(final)      # 前のモデルを退けた後、新しいモデルを置く前に落ちた
    _discard(previous)
    _discard(_whisper_staging_dir(models_dir, name))


def settle_whisper_downloads(models_dir: Path) -> None:
    """途中で落ちた取得の後始末：退けたままの前のモデルを戻し、作業場所を消す。`serve` がデータディレクトリのロックを取った後に呼ぶ
    （ほかのコマンドから呼ぶと、動いているサーバーが取得中のファイルを消す）。"""
    for name in WHISPER_MODELS:
        try:
            _settle_whisper_download(models_dir, name)
        except OSError:
            log.exception("could not settle the interrupted download of %s", name)   # 起動は止めない。次の取得でもう一度片付ける


def prepare_whisper_download(models_dir: Path, name: str) -> Path:
    """モデル 1 つの取得を始める。前の取得の残りを片付け、ファイルを置く作業場所を返す（ディレクトリは download_file が作る）。"""
    _settle_whisper_download(models_dir, name)
    return _whisper_staging_dir(models_dir, name)


def publish_whisper_model(models_dir: Path, name: str, root: Path) -> None:
    """作業場所にそろったモデルを、ディレクトリごと配置済みの場所へ移す。全ファイルの取得（download_file。同期を含む）が成功した後に呼ぶ。

    ファイルを 1 つずつ置き換えると、途中で失敗した取り直しで新しい設定と古い重みが混ざり、model.bin があるので配置済みに見える。
    中身のあるディレクトリは rename で上書きできないので、前のモデルを退けてから置く。失敗したら前のモデルを戻して例外を上げ直す
    （戻す前に落ちたときは settle_whisper_downloads が戻す）。root は同期するディレクトリの上端（download_file と同じ）。
    同じモデルを読み込んでいる間は待ち、置き換えの間は読み込みを待たせる（model_files_lock）。
    """
    final, staging, previous = whisper_model_dir(models_dir, name), _whisper_staging_dir(models_dir, name), _whisper_previous_dir(models_dir, name)
    with model_files_lock(models_dir, name, exclusive=True):
        replaced = os.path.lexists(final)
        if replaced:
            final.rename(previous)
        try:
            staging.rename(final)
            sync_directories(final.parent, root)
        except BaseException:
            if os.path.lexists(final):
                final.rename(staging)
            if replaced:
                previous.rename(final)
            raise
    try:
        _discard(previous)
    except OSError:
        # 新しいモデルはそろって置けている。取得を失敗にせず、残りは次の取得か起動のときに消す
        log.exception("could not remove the previous model %s", previous)


@dataclass
class DownloadState:
    name: str
    status: str                 # "running" | "completed" | "failed"
    error: str | None = None


class ModelDownloads:
    """明示操作で始めたモデル取得の状態（AppContext.downloads）。GET /v1/models が返す。

    SSE は会議単位の購読しかなく、取得の結果を届ける先がない。状態として持ち、設定画面が GET /v1/models を
    取り直して見る。タスクの参照もここで持つ（asyncio は実行中のタスクを弱参照でしか持たず、参照がないと途中で消えうる）。
    """

    def __init__(self) -> None:
        self._states: dict[str, DownloadState] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def is_running(self, name: str) -> bool:
        return name in self._tasks

    def start(self, name: str, work: Coroutine[Any, Any, None]) -> None:
        """work は自分で finish() を呼んで終わること（例外を外へ出さない）。"""
        self._states[name] = DownloadState(name, "running")
        task = asyncio.create_task(work)
        self._tasks[name] = task
        task.add_done_callback(lambda _t: self._tasks.pop(name, None))

    def finish(self, name: str, error: str | None) -> None:
        self._states[name] = DownloadState(name, "failed" if error is not None else "completed", error)

    def view(self) -> list[dict[str, Any]]:
        return [{"name": s.name, "status": s.status, "error": s.error} for _, s in sorted(self._states.items())]

    async def wait(self) -> None:
        """進行中の取得がすべて終わるまで待つ（テスト・終了処理用）。"""
        await asyncio.gather(*list(self._tasks.values()))
```

## 10.3 モデルの読み込みと置き換えの順番 `storage/model_lock.py`

モデルのファイルを読むのは STT のワーカープロセス（`FasterWhisperProvider._load`。§16.2）で、置き換えるのはサーバーのプロセス（`publish_whisper_model`）。読み込みはファイルを 1 つずつパスで開くので、途中でディレクトリが入れ替わると、前のモデルの設定と新しいモデルの重みが混ざるか、ファイルが見つからない。モデルごとのファイルロックで順番を付ける。

| 場面 | 動作 |
| --- | --- |
| 読み込みの間に置き換えが始まる | 置き換えは、読み込みが終わるまで待つ（取得は `running` のまま）。前のモデルのファイルは、そろって最後まで読める |
| 置き換えの間に読み込みが始まる | 読み込みは、置き換え（rename 2 回とディレクトリの同期。失敗したら戻すところまで）が終わるまで待つ。モデルを抱えたままのワーカーは、ファイルを読まないので待たない |
| ほかのモデル | 待たせない（ロックはモデルごと） |
| ワーカーが読み込みの途中で止められる | OS がロックを外すので、置き換えは進む |

ロックのファイルは `{dataDir}/models/.whisper-{name}.lock` で、消さない（消すと、別のファイルを開いた相手と順番が付かない）。前提は、`WhisperModel` のコンストラクタが、使うファイルをすべて読み終えて戻ること（実機では未確認。§3）。

```python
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
```

## 10.4 会議の削除で録音を退ける場所 `storage/deletion.py`

録音を消す操作は取り消せない。会議の行より先に消し始めると、途中の失敗・中断で、会議は残るのに録音が欠ける。ブラウザが IndexedDB に保存できずサーバーへ直接送った Chunk（Phase 1 §15）は、サーバーの録音が唯一の控えなので、送り直して直すこともできない。会議が残っている限り録音を欠けさせないよう、行の削除が確定してから消し始める。

| 段 | すること | 失敗・中断したとき |
| --- | --- | --- |
| 1 | 書き込みトランザクションの中で会議の行を消し、録音のディレクトリを `recordings/.deleted/{世代}/` へ移して（`set_aside`。rename 1 回）、移動を同期する | 行の削除を巻き戻し、録音を元へ戻す（`put_back`）。会議も録音も元のまま。戻すことにも失敗したら、退けたまま残す（下） |
| 2 | コミットし、ディスクに残す（`Database.flush`。§6）。`synchronous = NORMAL` の WAL はコミットのたびには同期しないので、そのまま消すと、電源断で行だけが戻りうる | コミットに失敗したら 1 と同じ。落ちたら、次の起動が行の有無で決め、行の削除をディスクに残してから消す（下の `settle_deletions`） |
| 3 | 退けた録音を消す（`discard`） | 会議は残らない。録音は退けたまま残り、同じ `DELETE` の送り直しか、次の起動で消す |

退けた録音を戻せないまま（`put_back` の rename も失敗）会議が残ると、次の起動までに、Chunk の再送や会議の登録の再送が同じディレクトリを作り直すことがある。中身のあるディレクトリへの rename は必ず失敗するので、`put_back` は、行き先が既にあれば無いファイルだけを移す（`_move_back`）。行き先にあるファイルは、受け取った内容を登録済みの sha256 と照合して書いたもの（`meeting.json` は今の行の内容）なので、上書きしない。もう一度の削除（`set_aside`）も、残っている分を先に戻してから退ける。戻すまでの間、残りの録音は読めず、一覧では `registered: false` になる。戻す先の親が無ければ作る（Phase 3 への移行は、録音の場所を `recordings/local/…` に変える）。

`settle_deletions` は、`serve` がロックを取って `build_context` を終えた後、要求を受け付ける前に呼ぶ（§22）。退けた録音の世代の会議の行が残っていれば元へ戻し、無ければ消す。消す前に、段 2 と同じ同期（`db.connection.flush_commits`。§6）をここでも行う：前のプロセスがコミットの直後・同期の前に落ちていると、行の削除は次のプロセスから見えるのに、まだディスクに残っていない。見えたことだけを根拠に消すと、その後の電源断で行だけが戻り、録音の無い会議が残る。同期できなければ（DB が使用中・ディスク満杯など）録音を消さず、次の起動に回す。SQLite はトランザクションの中では同期できないので、`settle_deletions` はトランザクションの外で呼ぶ。中で呼ぶ処理（Phase 3 の `rebuild`）は、録音を戻すだけの `put_back_kept` を使う。片付けられないもの・`.deleted/` の一覧を読めないとき（権限など）は記録して残し、起動は止めない（削除の要求では、読めないことを「無い」とみなさず `500` にする）。退ける場所を `recordings/` の中に置くのは、`recordings/` を別のボリュームへのリンクにしていても rename できるようにするため（外に置くと、削除が必ず失敗する）。「.」で始まる名前は会議 ID になりえない（§21.2）。空き容量が無く行の削除を書けなければ、何も消えない（`507`。§21.1）。

```python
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
    # 前の削除が退けたまま戻せなかった録音が残っていれば、先に合わせる（残したままだと、下の rename が中身のある場所に当たって必ず失敗する）
    put_back(recordings_dir, directory, generation)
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
    try:
        entry = _entry(recordings_dir, generation)
        if entry is None:
            return
        # 親が無いことがある：Phase 3 への移行は録音の場所を利用者ごと（recordings/local/…）に変えるので、移行の前に落ちた削除を戻す時点では、まだ無い
        directory.parent.mkdir(parents=True, exist_ok=True)
        _move_back(entry, directory)
    except OSError:
        log.exception("could not put back the recordings of generation %r", generation)


def _move_back(source: Path, target: Path) -> None:
    """source を target へ移す。target が既にあれば、target に無いものだけを移す。

    退けたまま戻せなかった間に、Chunk の再送（書き戻し）や会議の登録の再送（meeting.json）が、同じ場所を作り直していることがある。
    そのファイルは、受け取った内容を登録済みの sha256 と照合して書いたもの（meeting.json は今の行の内容）なので、退けた方で上書きしない
    """
    if not target.is_dir():
        source.rename(target)
        return
    for child in sorted(source.iterdir()):
        kept = target / child.name
        if child.is_dir():
            _move_back(child, kept)
        elif kept.exists():
            child.unlink()
        else:
            child.rename(kept)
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
            put_back(recordings_dir, directory_of(meeting), entry.name)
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
```

---

# 11. 例外階層と Retry `jobs/retry.py`

基本設計 §9.4 の表をコードにする。ハンドラは `JobError` の派生を送出し、Runner がそれを `processing_jobs.error_class` に記録して次の状態を決める。

```python
# minutes_local/jobs/retry.py
"""JobError 階層、retryable 判定、backoff。基本設計 §9.4。"""
from __future__ import annotations

import random
from dataclasses import dataclass

from ..db.models import ErrorClass


class JobError(Exception):
    error_class: ErrorClass = "INTERNAL"
    retryable: bool = True
    counts_attempt: bool = True   # False = attempts を消費しない（無期限 retry）
    # ハンドラが入力にした transcript の版（handle_summary が付ける）。Runner の _on_failure が記録と同じトランザクションで今の版と比べる
    input_transcript_version: int | None = None
    # 推論に使った STT モデル（handle_transcribe が付ける）。Runner の _on_failure が、OOM で落とす前のモデルとして使い、
    # 回数切れの後に、会議のモデルの方が小さいかを比べる（pipeline.retry_on_smaller_model）
    stt_model: str | None = None

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class OOMError(JobError):
    error_class = "OOM"


class ModelMissingError(JobError):
    error_class = "MODEL_MISSING"
    counts_attempt = False


class InvalidAudioError(JobError):
    error_class = "INVALID_AUDIO"
    retryable = False


class ProviderUnreachableError(JobError):
    error_class = "PROVIDER_UNREACHABLE"
    counts_attempt = False


class SchemaValidationError(JobError):
    """LLM の出力がスキーマに合わない。再生成（1 回だけ。基本設計 §9.4）は要約の合成（llm/map_reduce の _generate_with_retry）が受け持ち、
    ここまで上がるのは再生成にも失敗したもの。ジョブとして再試行すると、もう一度 2 回生成する"""
    error_class = "SCHEMA_VALIDATION"
    retryable = False


class BusinessValidationError(JobError):
    error_class = "BUSINESS_VALIDATION"
    retryable = False


class JobTimeoutError(JobError):
    error_class = "TIMEOUT"


class ReadSlotBusyError(JobTimeoutError):
    """音声の読み取りの枠が無く、読み取りを始めなかった（handlers._read_off_loop）。記録は TIMEOUT のまま、回数を使わずに待つ。

    JobTimeoutError の子なので、handle_transcribe が Overlap に使う前の Chunk の読み取りでは打ち切りと同じく捕まえ、待たずに Overlap なしで続ける。

    ジョブのファイルは読んでいないので、無事かどうかは分からない。回数を使うと、止まった読み取りが枠を占める間に、
    無事なファイルのジョブまで回数切れの failed になる。読み取りを始めて打ち切った試行（JobTimeoutError）は回数を使う
    """
    counts_attempt = False


BASE_DELAYS_MS: tuple[int, ...] = (2_000, 5_000, 10_000, 30_000, 60_000, 120_000, 300_000, 600_000)
INDEFINITE_RETRY_DELAY_MS = 5 * 60_000


def backoff_ms(attempts: int, rng: random.Random | None = None) -> int:
    """attempts 回目の失敗後の待ち時間（±20% ジッター）。Phase 1 §9.3 と同系列。"""
    r = rng or random.Random()
    idx = min(max(attempts - 1, 0), len(BASE_DELAYS_MS) - 1)
    base = BASE_DELAYS_MS[idx]
    return int(base + (r.random() * 2 - 1) * 0.2 * base)


# メモリ不足・確保の失敗を名指しする文言（小文字）。CTranslate2 は、CUDA の失敗に説明文（out of memory）を、cuBLAS の失敗に状態の名前
# （CUBLAS_STATUS_ALLOC_FAILED）を付け、CPU の確保の失敗は std::bad_alloc を投げる（2026-12-26 に src/cuda/utils.h・utils.cc・src/cpu/allocator.cc で確認）
_OOM_MARKERS = ("out of memory", "out_of_memory", "alloc_failed", "allocation_failed", "bad_alloc")


def is_oom_message(message: str) -> bool:
    """メモリ不足を示す例外メッセージか（§3）。Provider と normalize_exception が同じ規則で判定する。

    「cuda error」「cublas」という語だけでは OOM にしない。CUDA 非対応のビルド・ドライバや cuBLAS のライブラリが無い・GPU の異常は、
    モデルを 1 段落としても直らない（OOM にすると、会議のモデルを tiny まで落とし続けたうえで失敗する）。
    """
    lowered = message.lower()
    return any(marker in lowered for marker in _OOM_MARKERS)


def normalize_exception(exc: BaseException) -> JobError:
    """任意の例外を JobError に正規化する。CUDA OOM はメッセージで判定（§3）。Python の MemoryError は文言が空のことが多いので型で判定する。"""
    if isinstance(exc, JobError):
        return exc
    msg = str(exc)
    if isinstance(exc, MemoryError):
        return OOMError(msg or "MemoryError")
    if is_oom_message(msg):
        return OOMError(msg)
    if isinstance(exc, TimeoutError):
        return JobTimeoutError(msg or "timeout")
    return JobError(f"{type(exc).__name__}: {msg}")


@dataclass(frozen=True)
class RetryDecision:
    next_status: str          # "retrying" | "failed"
    next_run_at: int | None
    consume_attempt: bool


def decide(err: JobError, attempts: int, max_attempts: int, now: int, rng: random.Random | None = None) -> RetryDecision:
    if not err.retryable:
        return RetryDecision("failed", None, True)
    if not err.counts_attempt:
        return RetryDecision("retrying", now + INDEFINITE_RETRY_DELAY_MS, False)
    if attempts >= max_attempts:
        return RetryDecision("failed", None, True)
    return RetryDecision("retrying", now + backoff_ms(attempts, rng), True)
```

---

# 12. ジョブ生成規則 `jobs/pipeline.py`

基本設計 §9.5 の依存関係。すべての関数は `Database.write()` で開かれたトランザクション内で呼ばれる前提（`conn` を受け取る）。

```python
# minutes_local/jobs/pipeline.py
"""finalize → vad → transcribe → merge → summary のジョブ生成規則。基本設計 §9.5 / §12.1。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job
from ..hw.tiers import is_smaller_stt
from ..storage.files import sha256_file

BLOCKING_STT = ("pending", "queued", "processing")


def chunk_file_intact(data_dir: Path, chunk: AudioChunk) -> bool:
    """登録済み Chunk のファイルが存在し、sha256 が登録時と一致するか。finalize と起動時の回収（sweeper）が同じ規則で照合する。

    確かめる・読む途中のファイルシステムのエラー（権限・ディレクトリ・照合中の削除など）は「欠損」として False にする。
    例外のまま上げると、起動時の回収がサーバーの起動ごと止まり、finalize は 500 になる（409 で再送させるべき状態）。
    """
    path = data_dir / chunk.local_path
    try:
        return path.is_file() and sha256_file(path) == chunk.sha256
    except OSError:
        return False


def missing_chunk_files(data_dir: Path, chunks: list[AudioChunk]) -> list[AudioChunk]:
    """ファイルが無くなっている（確かめられない）Chunk。内容は見ない（finalize が chunk_file_intact の照合の後に、書き込みロックの中で使う）。"""
    def present(chunk: AudioChunk) -> bool:
        try:
            return (data_dir / chunk.local_path).is_file()
        except OSError:
            return False
    return [c for c in chunks if not present(c)]


def on_finalized(conn: sqlite3.Connection, meeting_id: str) -> int:
    """全 Chunk に vad_chunk を生成し、meeting を transcribing にする。戻り値は新規ジョブ数。"""
    created = 0
    for chunk in repo.list_chunks(conn, meeting_id):
        if repo.insert_job(conn, meeting_id, "vad_chunk", chunk_id=chunk.id) is not None:
            created += 1
    repo.set_meeting_status(conn, meeting_id, "transcribing")
    if created == 0:
        # Chunk が 1 件もない会議（開始直後の停止など。Phase 1 のクライアントは 0 件でも確定する）は、
        # 完了を契機に merge を起こす vad ジョブがない。ここで判定しないと transcribing のまま止まる
        ensure_merge_job(conn, meeting_id)
    return created


def on_vad_completed(conn: sqlite3.Connection, chunk: AudioChunk, has_voice: bool, model_name: str | None) -> tuple[bool, str | None]:
    """has_voice（サンプリングで STT に回す無音の Chunk も、呼び出し側が True で渡す）なら transcribe_chunk を生成、そうでなければ skipped。
    戻り値は（結果を適用したか, 作った transcribe ジョブの id）。
    id は呼び出し側がコミット後にイベントを流すのに使う（作らなかった・既存なら None）。

    適用するのは Chunk が pending のときだけ。VAD の結果をコミットした後、finish_job の前に lease が切れて回数切れで
    回収された vad ジョブを再試行すると、既に queued / completed の Chunk に来る。queued に戻すと、transcribe ジョブは
    既存（一意制約）で作り直されず、Chunk が queued のまま merge を止める（§14）。
    """
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status != "pending":
        ensure_merge_job(conn, chunk.meeting_id)
        return False, None
    created: str | None = None
    if has_voice:
        repo.update_chunk(conn, chunk.id, stt_status="queued")
        created = repo.insert_job(conn, chunk.meeting_id, "transcribe_chunk", chunk_id=chunk.id, model_name=model_name)
    else:
        repo.update_chunk(conn, chunk.id, stt_status="skipped")
        if repo.has_merged_segments(conn, chunk.id):
            # STT の再実行で無音になった Chunk。前の行は公開中の版に載っているので、空の入れ替えを置き、次の merge で消す。
            # ensure_merge_job より先に置く（後だと、ここで作った merge を staged_during_merge に控え、rerun_merge_for_staged の判定が変わる）
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
    ensure_merge_job(conn, chunk.meeting_id)
    return True, created


def on_transcribe_completed(conn: sqlite3.Connection, chunk: AudioChunk) -> str | None:
    """戻り値は作った merge ジョブの id（ensure_merge_job）。呼び出し側がコミット後にイベントを流す。"""
    repo.update_chunk(conn, chunk.id, stt_status="completed")
    return ensure_merge_job(conn, chunk.meeting_id)


def on_transcribe_failed(conn: sqlite3.Connection, chunk: AudioChunk) -> None:
    """failed は merge をブロックする。利用者が retry か exclude_failed を選ぶまで待つ（v4.0 §97〜§98）。

    completed の Chunk は変えない。failed にすると書き込み済みの segments が gap になる（§14）。ハンドラは結果と同じトランザクションで
    ジョブも completed にする（repo.mark_job_committed）ので、結果を書いた試行はここに来ない。念のため残す
    """
    current = repo.get_chunk(conn, chunk.id)
    if current is not None and current.stt_status == "completed":
        return
    repo.update_chunk(conn, chunk.id, stt_status="failed")


def on_job_failed(conn: sqlite3.Connection, job: Job) -> str | None:
    """ジョブが failed で確定した後の後続処理。Runner（ハンドラの失敗）と Sweeper（lease 切れで回数切れ）が同じ規則を使う。

    戻り値は後続処理で作ったジョブの id（作らなければ None）。呼び出し側がコミット後にイベントを流す（完了時の後続ジョブと同じ）。
    Phase 2 で作るのは merge だけ（入れ替え待ちの撮り直しを公開するもの（rerun_merge_for_staged）と、結果をコミットした後に failed に
    なった VAD の後のもの）。Phase 3 の差し替え版は diarize_meeting の失敗でも merge を作る。
    状態の対応は §14 の表。vad_chunk / merge_transcript の失敗では Chunk も会議も変えない（会議の failed は
    merge 済みを意味する。§21.1 MERGED_STATUSES）。Chunk の pending（vad）と merge の未完了が後続を止めたまま、
    失敗したジョブの再試行（POST /jobs/{id}/retry）を待つ。exclude_failed の対象ではない。
    """
    if job.job_type == "transcribe_chunk":
        on_transcribe_failed(conn, job_of_chunk(conn, job))
    elif job.job_type == "synthesize_minutes":
        on_summary_failed(conn, job.meeting_id)
    elif job.job_type == "vad_chunk":
        # Chunk の stt_status を failed にしない。failed は BLOCKING_STT に含まれず、他の Chunk の完了を契機に
        # その Chunk を欠いたまま merge が作られる。pending のままなら ensure_merge_job が止まる。
        # 結果をコミットした後・完了の記録の前に最後の試行の lease が切れたときは、Chunk は pending ではない。最後に終わった Chunk が
        # 無音（skipped）なら、後に merge を作る完了が無いので、ここで作る（作らないと会議は transcribing のまま止まる）
        return ensure_merge_job(conn, job.meeting_id)
    elif job.job_type == "merge_transcript":
        return rerun_merge_for_staged(conn, job)
    return None


def retry_on_smaller_model(conn: sqlite3.Connection, job: Job, ran_with: str | None, next_run_at: int) -> Job | None:
    """回数切れで failed にした STT のジョブを、会議のモデルが使ったモデル（ran_with）より小さければ、そのモデルの再試行に戻す。

    戻り値は戻した行（戻さなければ None）。Runner（再試行できる失敗）と Sweeper（lease 切れ）が、on_job_failed の前に同じトランザクションで呼ぶ。
    会議のモデルは、最後の試行自身か並行したジョブの OOM で落ちる（Runner._downgrade_stt）。回数だけで failed にすると、会議が選んだモデルを
    一度も試さないまま、その Chunk が merge を止める（基本設計 §7.3）。戻すたびに使うモデルは必ず小さくなるので、モデルの段数を超えては続かない。
    試行回数は戻さない。attempts は旧ワーカーを見分ける番号でもあり（repo.lease_is_current）、戻すと次の試行の番号が、lease を失った試行と重なる。
    使ったモデルが分からなければ戻さない（行に model_name の無い手動 STT のジョブの、推論の前の失敗（音声の読み取りの打ち切りなど）と、
    モデルを控える前（repo.record_attempt_stt_model）の lease 切れ）
    """
    if job.job_type != "transcribe_chunk" or ran_with is None:
        return None
    meeting = repo.get_meeting(conn, job.meeting_id)
    if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, ran_with):
        return None
    conn.execute("UPDATE processing_jobs SET status = 'retrying', model_name = ?, next_run_at = ?, updated_at = MAX(updated_at + 1, ?) WHERE id = ? AND status = 'failed'",
                 (meeting.stt_model_used, next_run_at, now_ms(), job.id))
    return repo.get_job(conn, job.id)


def retry_failed_job(conn: sqlite3.Connection, job_id: str) -> bool:
    """failed のジョブを待機に戻す（試行回数も戻す）。failed でなければ何もせず False。利用者の再試行と、録音の修復の後の再開が使う。"""
    if not repo.retry_job(conn, job_id):
        return False
    job = repo.get_job(conn, job_id)
    # queued に戻すのは transcribe だけ。vad の再試行で queued にすると、VAD の結果が適用済みの Chunk
    # （completed など）を戻してしまい、transcribe ジョブは既存なので作り直されず止まる（§14）
    # transcribe でも completed の Chunk は戻さない。queued にすると、再試行が失敗したとき on_transcribe_failed が completed を見られず
    # failed（書き込み済みの segments が gap）にする。再試行が成功すれば on_transcribe_completed が completed を書き直す
    if job is not None and job.chunk_id is not None and job.job_type == "transcribe_chunk":
        chunk = repo.get_chunk(conn, job.chunk_id)
        if chunk is not None and chunk.stt_status != "completed":
            repo.update_chunk(conn, job.chunk_id, stt_status="queued")
    return True


def restart_unreadable_jobs(conn: sqlite3.Connection, chunk_id: str) -> list[str]:
    """録音が無事にあると確かめた Chunk の、録音を読めずに failed になった VAD・STT を待機に戻す。戻り値は戻したジョブの id。

    INVALID_AUDIO は再試行しない失敗なので、録音を書き戻すだけでは進まない。確定の再送も、確定済みの会議にはジョブを作らない。戻さないと、
    録音は直ったのに、利用者がジョブを再試行するまで merge が止まる。除外した STT（cancelled）は利用者の判断なので戻さない。
    ジョブの failed は Chunk の missing と同じトランザクションで記録してある（repo.mark_job_unreadable）ので、直後の再 PUT でも、試行が落ちた後でも見つかる。
    呼び出し側（Chunk の PUT）が、修復と同じトランザクションで呼び、コミット後にイベントを流す
    """
    rows = conn.execute(
        """SELECT id FROM processing_jobs WHERE chunk_id = ? AND job_type IN ('vad_chunk','transcribe_chunk')
           AND status = 'failed' AND error_class = 'INVALID_AUDIO'""", (chunk_id,)
    ).fetchall()
    return [r["id"] for r in rows if retry_failed_job(conn, r["id"])]


def rerun_merge_for_staged(conn: sqlite3.Connection, job: Job) -> str | None:
    """failed で確定した merge の後に、入れ替え待ちの撮り直しを公開する merge を作る。戻り値は作った merge の id（作らなければ None）。

    merge の実行中（processing。書き込みの前）にコミットした撮り直しは staged に置かれ（handle_transcribe）、その merge が入れ替える前提だが、
    merge が書き込みの前に落ち続けて（Sweeper の回数切れ）・失敗して failed になると入れ替わらない。failed の行が一意制約で
    ensure_merge_job を止めるので、作り直さないと利用者が merge を再試行するまで撮り直しは公開されない。
    書き込みをコミットした merge はここに来ない（handle_merge が一緒に completed にする。repo.mark_job_committed）。
    作るのは、この merge が終わる前に置いた撮り直しがあるときだけ（stage_replacement が控えた merge の id。
    has_replacements_staged_during）。前後は時刻ではなく id で決める（同じミリ秒・時計の巻き戻しでも取り違えない）。
    1 度は作り直すが、撮り直しが控えたのは前の行の id なので、
    作り直した行も落ちて回数切れになれば作らない（落ち続ける merge を際限なく作り直さない。§8 fail_exhausted_expired の意図）。
    作り直した行も回数切れになったら、自動では作り直さない（has_replacements_staged_during が一致しない）。入れ替え待ちは staged に
    残り、transcript は前の版のまま待つ（受け入れた遅れ。失われはしない）。公開するのは、利用者による failed の merge の再試行か、後の
    撮り直し・手動 STT の完了が作る merge（どちらも控えた id を問わず、会議の入れ替え待ちをすべて入れ替える。promote_replacements）。
    作り直した merge の実行中に置いた撮り直しはその行の id を控えるので、もう 1 度だけ作り直す。
    作るのは ensure_merge_job で、必要な Chunk が pending のまま・vad が残る・未承認の failed transcribe があれば作らない
    （消した行の代わりは、それらが片付いたときの ensure_merge_job が作る）
    """
    if not repo.has_replacements_staged_during(conn, job.meeting_id, job.id):
        return None
    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
    return ensure_merge_job(conn, job.meeting_id)


def ensure_merge_job(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """全 Chunk が終端（completed / skipped / 除外承認済み failed）かつ vad が残っていなければ merge を生成。

    戻り値は作ったジョブの id（作らなかった・既存なら None）。呼び出し側がコミット後にイベントを流すのに使う。
    """
    counts = repo.count_chunks_by_stt(conn, meeting_id)
    if any(counts[s] > 0 for s in BLOCKING_STT):
        return None
    if repo.count_jobs(conn, meeting_id, "vad_chunk", ["pending", "leased", "processing", "retrying"]) > 0:
        return None
    # 未承認の failed transcribe ジョブがあれば待つ
    if repo.count_jobs(conn, meeting_id, "transcribe_chunk", ["failed"]) > 0:
        return None
    return repo.insert_job(conn, meeting_id, "merge_transcript")


def exclude_failed(conn: sqlite3.Connection, meeting_id: str) -> tuple[list[str], str | None]:
    """failed の transcribe ジョブを cancelled にし、merge を進める。戻り値は（除外したジョブの id, 作った merge の id。作らなければ None）。
    呼び出し側がコミット後にイベントを流す。"""
    rows = conn.execute(
        "SELECT id FROM processing_jobs WHERE meeting_id = ? AND job_type = 'transcribe_chunk' AND status = 'failed'",
        (meeting_id,),
    ).fetchall()
    for r in rows:
        # updated_at も進める。画面は updated_at の古い行を捨てる
        conn.execute("UPDATE processing_jobs SET status = 'cancelled', updated_at = MAX(updated_at + 1, ?) WHERE id = ?", (now_ms(), r["id"]))
    return [r["id"] for r in rows], ensure_merge_job(conn, meeting_id)


def on_merge_completed(conn: sqlite3.Connection, meeting_id: str) -> str | None:
    """基本設計 §12.1：transcribed にし、summary ジョブを生成（INSERT OR IGNORE）。戻り値は作った要約ジョブの id（既存なら None）。
    呼び出し側がコミット後にイベントを流す。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")
    return repo.insert_job(conn, meeting_id, "synthesize_minutes")


def on_summary_started(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "summarizing")


def on_summary_completed(conn: sqlite3.Connection, meeting_id: str) -> None:
    repo.set_meeting_status(conn, meeting_id, "completed")


def on_summary_deferred(conn: sqlite3.Connection, meeting_id: str) -> None:
    """要約が retrying に戻った：transcribed に戻し、transcript の閲覧を妨げない。"""
    repo.set_meeting_status(conn, meeting_id, "transcribed")


def on_summary_failed(conn: sqlite3.Connection, meeting_id: str) -> None:
    """transcript は残る（Invariant 2）。meeting は failed だが transcribed 版の閲覧は可能。

    completed の会議は変えない（要約をコミット済み）。ハンドラは要約と同じトランザクションでジョブも completed にする
    （repo.mark_job_committed）ので、finish_job の前に lease が切れても Sweeper は回収せず、ここには来ない。ハンドラの失敗（Runner）
    では、mark_processing の時点で on_summary_started が summarizing にしているので completed は来ない（§14）。念のため残す
    """
    current = repo.get_meeting(conn, meeting_id)
    if current is not None and current.status == "completed":
        return
    repo.set_meeting_status(conn, meeting_id, "failed")


def request_regenerate_summary(conn: sqlite3.Connection, meeting_id: str) -> bool:
    """要約ジョブを待機に戻す（無ければ作る）。要約が実行中なら何もせず False。

    実行中の行を待機に戻しても、LLM の推論は止まらない。行だけを見る排他（Runner.allowed_types）が外れ、推論の途中で STT が始まり、
    同じ会議の要約も二重に走る
    """
    if repo.count_jobs(conn, meeting_id, "synthesize_minutes", ["leased", "processing"]) > 0:
        return False
    repo.reset_job_for_rerun(conn, meeting_id, "synthesize_minutes")
    repo.insert_job(conn, meeting_id, "synthesize_minutes")
    return True


def request_rerun_stt(conn: sqlite3.Connection, meeting_id: str, stt_model: str | None) -> int:
    """STT 再実行：chunk を pending に戻し、vad からやり直す（基本設計 §10.5）。

    公開中の segments は消さない。やり直しの結果は撮り直しと同じく staged に置き、merge が版を上げるのと同じトランザクションで
    入れ替える（handle_transcribe・on_vad_completed・repo.promote_replacements）。やり直しの間も前の版を欠かさずに返し、
    STT に失敗して除外した Chunk は前の行のまま merge する（gap にしない。§18 render_lines）。
    入れ替えで消えた segments を引用している要約は書き換えない（基本設計 §12.7「transcript が進んだ後の引用」）。
    """
    # ジョブは行ごと消す。実行中のハンドラは lease の検査（行がない）で結果を書けなくなる（§8 lease_is_current）
    conn.execute("DELETE FROM processing_jobs WHERE meeting_id = ?", (meeting_id,))
    # まだ merge されていない撮り直しの結果も捨てる（残すと、やり直しで失敗・除外した Chunk に古い撮り直しの結果が入る）
    conn.execute("DELETE FROM segment_replacements WHERE meeting_id = ?", (meeting_id,))
    # merge を通っていない行（merge 前の再実行・merge 待ちの手動 STT の結果）はどの版にも載っていないので捨てる。残すと、
    # やり直しの VAD が無音にした Chunk（has_merged_segments が偽で入れ替えを置かない）の行を後の merge が公開する
    conn.execute("DELETE FROM transcript_segments WHERE meeting_id = ? AND merge_reason IS NULL", (meeting_id,))
    for chunk in repo.list_chunks(conn, meeting_id):
        repo.update_chunk(conn, chunk.id, stt_status="pending")
    repo.update_meeting(conn, meeting_id, stt_model_used=stt_model, status="transcribing")
    return on_finalized(conn, meeting_id)


def job_of_chunk(conn: sqlite3.Connection, job: Job) -> AudioChunk:
    if job.chunk_id is None:
        raise ValueError(f"job {job.id} has no chunk")
    chunk = repo.get_chunk(conn, job.chunk_id)
    if chunk is None:
        raise ValueError(f"chunk {job.chunk_id} not found")
    return chunk
```

---

# 13. 実行コンテキストと Runner `jobs/context.py` / `jobs/runner.py`

## 13.1 実行コンテキスト

ハンドラが必要とする依存をまとめる。テストでは Fake Provider を注入する。

```python
# minutes_local/jobs/context.py
"""ジョブハンドラと API が共有する依存。"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import Settings
from ..db.connection import Database
from ..hw.detect import Hardware
from ..hw.tiers import SttCandidate, Tier
from ..llm.provider import SummaryProvider
from ..stt.executor import STTExecutor
from ..storage.models_dir import ModelDownloads
from ..vad.provider import VADProvider
from .events import EventBroker


@dataclass
class ModelSelection:
    tier: Tier
    stt: SttCandidate | None
    llm: str | None
    installed_stt: set[str]
    available_llm: list[str]
    ollama_reachable: bool
    max_concurrent_stt: int
    allow_concurrent_stt_and_llm: bool


@dataclass
class AppContext:
    settings: Settings
    db: Database
    hardware: Hardware
    models: ModelSelection
    stt: STTExecutor
    vad: VADProvider | None
    llm: SummaryProvider
    events: EventBroker = field(default_factory=lambda: EventBroker())
    downloads: ModelDownloads = field(default_factory=lambda: ModelDownloads())   # モデル取得の状態（§10.2）
    server_version: str = "0.2.0"
    # 実行中の STT・要約のハンドラの数（JobRunner._run_handler が数える）。STT の再実行・会議の削除・lease 切れの回収がジョブの行を消しても・戻しても
    # 推論は止まらないので、行が無くても抜けるまで、もう片方を lease しない（JobRunner.allowed_types）
    stt_in_flight: int = 0
    summary_in_flight: int = 0
    # 実行中の要約が使っている LLM（handle_summary が出し入れする）。推論中に設定・モデルの画面で選定（models.llm）が変わっても、走っているのは前の LLM なので、
    # STT と重ねてよいかはこれも数えて決める（selection.may_overlap）
    llm_in_flight: list[str] = field(default_factory=list)
```

```python
# minutes_local/jobs/events.py
"""SSE 用のプロセス内イベント配信。購読者ごとに asyncio.Queue を持つ。"""
from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import AsyncIterator
from typing import Any

from ..db import repo

EventQueue = asyncio.Queue[dict[str, Any] | None]
"""購読のキュー。None は購読の終わり（あふれたので外した）の印で、以後は何も届かない。受け取ったら読むのをやめる。"""


def jobs_event(conn: sqlite3.Connection, meeting_id: str) -> dict[str, Any]:
    """会議の今のジョブの全件。受け取った画面は、手元のジョブをこの一覧で置き換える（一覧に無い id は消えた）。

    ジョブの行を消し、同じ種別の行を作り直さなかったときに流す。1 件ずつの job では消えた id を伝えられない。
    1 つのイベントにまとめる。「消した」と 1 件ずつの job に分けると、長い会議では件数が購読のキューの上限（EventBroker）を超え、
    接続を閉じてつなぎ直すことになる
    """
    return {"type": "jobs", "jobs": [j.model_dump() for j in repo.list_jobs(conn, meeting_id)]}


class EventBroker:
    def __init__(self, max_queue: int = 256) -> None:
        self._subs: dict[str, set[EventQueue]] = {}
        self._max_queue = max_queue

    def publish(self, meeting_id: str, event: dict[str, Any]) -> None:
        for q in list(self._subs.get(meeting_id, ())):
            if q.full():
                self._end(meeting_id, q)
            else:
                q.put_nowait(event)

    def _end(self, meeting_id: str, q: EventQueue) -> None:
        """読み取りの遅い購読を終わらせる。SSE は接続を閉じ、画面はつなぎ直して GET /jobs などで補完する（基本設計 §14）。

        古いイベントだけを落として続けると、接続は開いたままなので補完が走らず、画面は欠けたことに気づかないまま古い状態を出し続ける。
        印は 1 件落とした場所に入れる（キューの上限は超えない。落とした分も補完で戻る）
        """
        self.detach(meeting_id, q)
        q.get_nowait()
        q.put_nowait(None)

    def attach(self, meeting_id: str) -> EventQueue:
        """購読を始め、イベントが届くキューを返す。None が届いたら終わり（EventQueue）。使い終わったら必ず detach() する。

        タイムアウト付きで待つ側（SSE の keepalive）はこちらを使う。`wait_for(q.get())` はキャンセルしても
        キューが残るが、subscribe() の `__anext__()` をキャンセルするとジェネレータごと終わる。
        """
        q: EventQueue = asyncio.Queue(self._max_queue)
        self._subs.setdefault(meeting_id, set()).add(q)
        return q

    def detach(self, meeting_id: str, q: EventQueue) -> None:
        subs = self._subs.get(meeting_id)
        if subs is None:
            return
        subs.discard(q)
        if not subs:
            del self._subs[meeting_id]   # 開いた会議の数だけ空の集合が残らないようにする

    async def subscribe(self, meeting_id: str) -> AsyncIterator[dict[str, Any]]:
        """タイムアウトなしで順に受け取る用（テスト・内部利用）。あふれたら終わる。`__anext__()` を wait_for で包まないこと。"""
        q = self.attach(meeting_id)
        try:
            while (event := await q.get()) is not None:
                yield event
        finally:
            self.detach(meeting_id, q)

    def subscriber_count(self, meeting_id: str) -> int:
        return len(self._subs.get(meeting_id, ()))
```

購読のキュー（`EventBroker`）は上限（256 件）を持つ。読み取りの遅い購読があふれたら、最後に終わりの印（`None`）を入れて購読を外し、SSE（§21.5）は接続を閉じる。画面はつなぎ直し、`open` のたびの補完（ブラウザ側 §8）で状態とジョブの全件を取り直す。古いイベントだけを落として接続を続けると、補完が走らず、画面は欠けたことに気づかないまま古い状態を出し続ける。

`ModelSelection` は起動時に 1 回作るだけでは足りない。サーバーの起動後に変わるもの（後から起動した Ollama、後から配置・取得した Whisper モデル、`PUT /v1/settings` の変更）を選び直す関数を `jobs/selection.py` に置く。呼ぶ場所は次のとおり。

| 関数 | 呼ぶ場所 | 理由 |
| --- | --- | --- |
| `select_models` | `build_context`（起動時） | 最初の選定 |
| `refresh_stt` | `handle_transcribe`（`models.stt` が `None` のとき）、モデル取得の完了時、`PUT /v1/settings`（`sttModel` を変えたとき）、`GET /v1/models` | モデル未配置で `MODEL_MISSING` の待機に入ったジョブが、配置後の再試行で進む |
| `refresh_llm` | `handle_summary`（毎回）、`PUT /v1/settings`（`llmModel` を変えたとき）、`GET /v1/models` | Ollama をサーバーより後に起動しても、`PROVIDER_UNREACHABLE` の待機から再起動なしで進む |

STT・LLM のどちらを選び直しても、STT と LLM を重ねてよいか（`allow_concurrent_stt_and_llm`。`False` なら `JobRunner.allowed_types` が STT と要約を双方向に排他にする。§13）を計算し直す（`_allow_concurrent`）。起動時の値のままだと、後から選んだ LLM の大きさを見ずに重ねる。`max_concurrent_stt` と `tier` は選び直さない（Runner とプロセスプールの本数は起動時に決まる。ハードウェアは変わらない）。STT の目安は `max_concurrent_stt` 本分を引く（§9）。

```python
# minutes_local/jobs/selection.py
"""モデルの選定（起動時）と選び直し（起動後）。基本設計 §5.3・§7.2。"""
from __future__ import annotations

from collections.abc import Iterable
from itertools import product

from ..config import Settings
from ..hw import tiers
from ..hw.detect import Hardware
from ..storage.models_dir import installed_whisper_models
from .context import AppContext, ModelSelection


def _memory_budget(hw: Hardware) -> int | None:
    """自動選定がモデル 1 つに使ってよいメモリ：GPU があれば VRAM（検出できなければ None で、上限なし）、無ければ物理メモリの半分。STT と LLM で共有する。"""
    return hw.gpu.vram_bytes if hw.gpu.available else hw.total_memory_bytes // 2


def _select_stt(settings: Settings, hw: Hardware, tier: tiers.Tier, installed: set[str]) -> tiers.SttCandidate | None:
    return tiers.select_stt(tier, installed, _memory_budget(hw), settings.stt_model, hw.gpu.backend)


def _select_llm(settings: Settings, hw: Hardware, tier: tiers.Tier, available: list[str]) -> str | None:
    return tiers.select_llm(tier, available, _memory_budget(hw), settings.llm_model)


def _allow_concurrent(hw: Hardware, tier: tiers.Tier, stt: tiers.SttCandidate | None, llm: str | None, stt_workers: int) -> bool:
    """STT と LLM を重ねてよいか。どちらかを選び直したら計算し直す（起動時のままだと、後から選んだ LLM の大きさを見ない）。"""
    return tiers.allow_concurrent_stt_and_llm(tier, hw, stt, tiers.estimate_llm_bytes(llm), stt_workers)


def may_overlap(ctx: AppContext, stt_models: Iterable[str | None]) -> bool:
    """stt_models（ジョブが実際に読むモデル。repo.active_stt_models）のどれを走らせても、要約と重ねてよいか。

    allow_concurrent_stt_and_llm は選定中のモデルで決めた値なので、それだけを見ると、再実行で指定した大きいモデル・前のモデルのままの会議の
    ジョブが、予算を超えて LLM と重なる。None（選定中のモデルで走るジョブ）は、その値で判定済み。
    前のジョブで読んだモデル（resident_models）も同じく数える。ワーカーはジョブが終わってもモデルを抱えたままなので、STT が走っていなくても場所を取る。
    どのワーカーがどれを抱えているかは分からないので、どのモデルも本数分あるとみなす（少なく見積もらない）。
    LLM も、選定中のものだけでなく、実行中の要約が使っているもの（llm_in_flight）のどれとも載ることを求める。
    """
    m = ctx.models
    if not m.allow_concurrent_stt_and_llm:
        return False
    selected = m.stt.name if m.stt is not None else None
    others = {name for name in {*stt_models, *ctx.stt.resident_models()} if name is not None and name != selected}
    stts = [m.stt, *(tiers.stt_candidate(m.tier, name, ctx.hardware.gpu.backend) for name in others)]
    return all(_allow_concurrent(ctx.hardware, m.tier, stt, llm, m.max_concurrent_stt)
               for stt, llm in product(stts, {m.llm, *ctx.llm_in_flight}) if (stt, llm) != (m.stt, m.llm))     # 選定どうしは上で判定済み


def select_models(settings: Settings, hw: Hardware, available_llm: list[str], ollama_reachable: bool) -> ModelSelection:
    tier = tiers.classify(hw)
    installed = installed_whisper_models(settings.models_dir)
    stt = _select_stt(settings, hw, tier, installed)
    llm = _select_llm(settings, hw, tier, available_llm)
    stt_workers = settings.max_concurrent_stt or tiers.max_concurrent_stt(tier, hw.cpu_cores)
    return ModelSelection(
        tier=tier, stt=stt, llm=llm, installed_stt=installed, available_llm=available_llm,
        ollama_reachable=ollama_reachable,
        max_concurrent_stt=stt_workers,
        allow_concurrent_stt_and_llm=_allow_concurrent(hw, tier, stt, llm, stt_workers),
    )


def refresh_stt(ctx: AppContext) -> None:
    """配置済みの Whisper モデルを読み直し、STT モデルを選び直す（ctx.models をその場で書き換える）。"""
    m = ctx.models
    m.installed_stt = installed_whisper_models(ctx.settings.models_dir)
    m.stt = _select_stt(ctx.settings, ctx.hardware, m.tier, m.installed_stt)
    m.allow_concurrent_stt_and_llm = _allow_concurrent(ctx.hardware, m.tier, m.stt, m.llm, m.max_concurrent_stt)


async def refresh_llm(ctx: AppContext) -> None:
    """Provider のモデル一覧を取り直し、LLM を選び直す。届かなければ ollama_reachable を False にする。"""
    listed = await ctx.llm.list_models()
    m = ctx.models
    m.ollama_reachable = listed is not None
    m.available_llm = listed or []
    m.llm = _select_llm(ctx.settings, ctx.hardware, m.tier, m.available_llm)
    m.allow_concurrent_stt_and_llm = _allow_concurrent(ctx.hardware, m.tier, m.stt, m.llm, m.max_concurrent_stt)
```

## 13.2 Runner

```python
# minutes_local/jobs/runner.py
"""lease 取得 → ハンドラ実行 → 完了/retry/failed の記録。基本設計 §9.1〜§9.4。"""
from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import time
from collections.abc import Awaitable, Callable
from typing import Any

from ..db import repo
from ..db.connection import now_ms
from ..db.models import Job
from ..hw.tiers import STT_DOWNGRADE_ORDER, downgrade_stt, is_smaller_stt
from . import pipeline
from .context import AppContext
from .events import jobs_event
from .retry import JobError, backoff_ms, decide, normalize_exception
from .selection import may_overlap

log = logging.getLogger(__name__)

Handler = Callable[[AppContext, Job], Awaitable[str | None]]
"""ハンドラは成功時に None（または使用モデル名）を返し、失敗時に JobError を送出する。"""

JobEvent = tuple[str, dict[str, Any]]
"""流すイベント（会議 ID, イベント）。書き込みトランザクションの中で組み立て、コミットの後に流す（JobRunner._job_events）。"""

HEARTBEAT_INTERVAL_S = 60.0
LEASE_MS = 300_000
STT_JOB_TYPES = ("transcribe_chunk",)


class JobRunner:
    def __init__(self, ctx: AppContext, handlers: dict[str, Handler], worker_index: int = 0) -> None:
        self.ctx = ctx
        self.handlers = handlers
        self.owner = f"{os.getpid()}:{worker_index}"
        self._stop = asyncio.Event()

    # ---- 排他規則（基本設計 §5.2） ----

    def allowed_types(self) -> list[str]:
        """重ねない設定では、STT と要約を双方向に排他にする。要約の側だけを止めると、要約の途中で始まった STT が同じ GPU に載る。
        重ねてよいかは、実行中・これから lease するジョブが実際に読む STT モデルで決める（selection.may_overlap）。
        run_once が lease と同じ書き込みロックの中で呼ぶので、判定と lease の間に別の Runner の lease は入らない。
        実行中かは、行に加えて実行中のハンドラ（ctx.stt_in_flight・ctx.summary_in_flight）でも見る。行が消えた・待機に戻った試行も、抜けるまで GPU を使う。"""
        types = ["vad_chunk", "merge_transcript"]
        with self.ctx.db.read() as conn:
            stt_running = repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + self.ctx.stt_in_flight
            summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + self.ctx.summary_in_flight
            overlap = may_overlap(self.ctx, repo.active_stt_models(conn, now_ms()))
        if summary_running == 0 or overlap:
            types.append("transcribe_chunk")
        if stt_running == 0 or overlap:
            types.append("synthesize_minutes")
        return types

    def _release_idle_stt_models(self, conn: sqlite3.Connection) -> None:
        """重ねない要約を始める前に、待機中の STT のワーカーが抱えるモデルを手放す。ワーカーはジョブが終わってもモデルを抱えたままなので、
        STT が終わるのを待つだけでは LLM の分のメモリが空かない。run_once が lease と同じ書き込みロックの中で呼ぶので、STT は割り込まない。
        走っている STT があれば何もしない（重ねてよいと判定して lease した要約。判定の後に再試行の時刻が来た STT で、判定が変わることがある）。
        行が消えた試行（ctx.stt_in_flight）も数える（止めると推論を巻き込む）"""
        if repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + self.ctx.stt_in_flight > 0:
            return
        if not may_overlap(self.ctx, repo.active_stt_models(conn, now_ms())):
            self.ctx.stt.release_models()

    # ---- 1 件実行 ----

    async def run_once(self) -> bool:
        """1 件 lease して実行する。実行したら True、対象なしなら False。"""
        now = now_ms()
        async with self.ctx.db.write() as conn:
            job = repo.lease_job(conn, self.owner, self.allowed_types(), now, LEASE_MS)
            if job is not None:
                job = self._follow_downgrade(conn, job)
                if job.job_type == "synthesize_minutes":
                    self._release_idle_stt_models(conn)
        if job is None:
            return False
        await self._execute(job)
        return True

    async def run_until_idle(self, max_jobs: int = 10_000) -> int:
        """テストと finalize 直後の同期実行用。対象がなくなるまで回す。"""
        n = 0
        while n < max_jobs and await self.run_once():
            n += 1
        return n

    async def run_forever(self, idle_sleep_s: float = 1.0) -> None:
        while not self._stop.is_set():
            try:
                ran = await self.run_once()
            except Exception:  # noqa: BLE001
                # ハンドラの例外は _execute が JobError にして記録する。ここへ来るのは lease や結果の記録そのものの失敗
                # （DB のロック・ディスク満杯）。ループを終わらせると、サーバーは Chunk を受け取り続けるのに以後のジョブが
                # 1 件も動かない。lease したままのジョブは Sweeper が期限切れで回収する
                log.exception("job runner iteration failed; retrying")
                ran = False
            if not ran:
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=idle_sleep_s)
                except asyncio.TimeoutError:
                    pass

    def stop(self) -> None:
        self._stop.set()

    # ---- 内部 ----

    async def _execute(self, job: Job) -> None:
        handler = self.handlers.get(job.job_type)
        if handler is None:
            async with self.ctx.db.write() as conn:
                repo.finish_job(conn, job.id, self.owner, job.attempts, "failed", error_class="INTERNAL",
                                last_error=f"no handler for {job.job_type}")
            return

        async with self.ctx.db.write() as conn:
            if not repo.mark_processing(conn, job.id, self.owner, job.model_name):
                return  # Sweeper に回収済み
            if job.job_type == "synthesize_minutes":
                pipeline.on_summary_started(conn, job.meeting_id)
            # 流す行はこのトランザクションの中で読んで確定する（_job_events）。コミットの後に読み直すと、その読み取りの失敗で
            # ハンドラもハートビートも始まらず、ジョブは lease 切れまで止まって試行を 1 回失う
            processing_events = self._job_events(conn, job.id)
        self._publish(processing_events)

        hb = asyncio.create_task(self._heartbeat(job.id))
        started = time.monotonic()
        try:
            model_used = await self._run_handler(handler, job)
        except BaseException as exc:  # noqa: BLE001 - JobError に正規化して記録する
            hb.cancel()
            if isinstance(exc, asyncio.CancelledError):
                raise
            err = normalize_exception(exc)
            try:
                await self._on_failure(job, err, int((time.monotonic() - started) * 1000))
            except Exception:
                # 録音を読めなかった失敗は、ハンドラが failed をコミット済み（repo.mark_job_unreadable）。下の完了の記録の失敗と同じく、ここで流す
                if err.error_class == "INVALID_AUDIO":
                    self._publish_job(job.id)
                raise
            return
        hb.cancel()
        duration = int((time.monotonic() - started) * 1000)
        removed: Job | None = None   # 下で消した完了済みの行の控え（消した後は読み直せない）
        followup: str | None = None  # この完了処理で作った・作り直したジョブの id
        try:
            async with self.ctx.db.write() as conn:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, "completed", duration_ms=duration)
                if ok and model_used is not None:
                    conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (model_used, job.id))
                if ok and job.job_type in ("vad_chunk", "transcribe_chunk"):
                    # 自分自身が processing のままではハンドラ内の ensure_merge_job が成立しないため、完了確定後に再判定する。
                    # 作った merge は下で流す（流さないと lease されるまで pending の行がイベントに出ない）
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id)
                if ok and job.job_type == "merge_transcript" and repo.has_replacements(conn, job.meeting_id):
                    # merge の書き込みのコミット後に置いた撮り直しは、この merge では入れ替わっていない。handle_merge が結果と一緒に
                    # completed にする（repo.mark_job_committed）ので、撮り直しの完了がこの行を消して merge を作り直し、ok は False になる。
                    # ここには来ないはずだが、入れ替え待ちを残したまま終えないよう、念のため作り直す。
                    # 消す前に完了を記録した行を控える。消した後は行を引けず、完了のイベントが流れない
                    removed = repo.get_job(conn, job.id)
                    repo.delete_finished_job(conn, job.meeting_id, "merge_transcript")
                    followup = pipeline.ensure_merge_job(conn, job.meeting_id)
                # 流す行は、後続のジョブを作った後（会議の状態が決まった後）にこのトランザクションの中で読んで確定する
                events = self._settled_events(conn, job, removed, followup)
        except Exception:
            # STT・merge・要約は、ハンドラが結果と一緒に completed をコミット済み（repo.mark_job_committed）。この記録が失敗しても行は
            # Sweeper の対象にならず、ここで流さないと完了のイベントがどこからも流れない（画面が processing・summarizing のまま止まる）。
            # このトランザクションはロールバックしたので、中で読んだ行は使えず、読み直した行を流す（_publish_job）。
            # 失敗は隠さず、そのまま送出する
            if job.job_type in ("transcribe_chunk", "merge_transcript", "synthesize_minutes"):
                self._publish_job(job.id)
            raise
        # どちらもコミットの後に流す（コミット前に流すと、購読側が読み直したときに行がまだない・ロールバックで消える）
        self._publish(events)

    async def _run_handler(self, handler: Handler, job: Job) -> str | None:
        """ハンドラを実行する。STT と要約は、抜けるまで ctx.stt_in_flight・ctx.summary_in_flight に数える（allowed_types がもう片方を lease しない）。"""
        stt, summary = int(job.job_type in STT_JOB_TYPES), int(job.job_type == "synthesize_minutes")
        self.ctx.stt_in_flight += stt
        self.ctx.summary_in_flight += summary
        try:
            return await handler(self.ctx, job)
        finally:
            self.ctx.stt_in_flight -= stt
            self.ctx.summary_in_flight -= summary

    async def _on_failure(self, job: Job, err: JobError, duration_ms: int) -> None:
        now = now_ms()
        d = decide(err, job.attempts, job.max_attempts, now)
        followup: str | None = None  # 失敗の後続処理で作ったジョブの id（入れ替え待ちの撮り直しを公開する merge）
        removed: Job | None = None   # 後続処理が消した failed の行の控え（消した後は読み直せない）
        async with self.ctx.db.write() as conn:
            # 要約の失敗は、合成に使った版（handle_summary が付ける）と今の版を、この記録と同じトランザクションで比べる。
            # 進んでいれば古い版に対する失敗なので記録せず、同じ行を pending に戻す（requeue_job。試行回数は戻す。§12.7）。
            # lease を失っていれば requeue_job も finish_job も 0 行で、何も書かない
            requeued = self._input_advanced(conn, job, err) and repo.requeue_job(conn, job.id, self.owner, job.attempts)
            if not requeued:
                ok = repo.finish_job(conn, job.id, self.owner, job.attempts, d.next_status, error_class=err.error_class,
                                     last_error=err.message[:2000], next_run_at=d.next_run_at, duration_ms=duration_ms)
                if not ok:
                    return  # 旧ワーカーの報告は無視（基本設計 §9.3）
                if not d.consume_attempt:
                    conn.execute("UPDATE processing_jobs SET attempts = attempts - 1 WHERE id = ?", (job.id,))
                ran_with = err.stt_model or job.model_name
                if err.error_class == "OOM" and job.job_type == "transcribe_chunk":
                    self._downgrade_stt(conn, job, ran_with)
                if d.next_status == "failed":
                    followup, removed = self._settle_failed(conn, job, err, ran_with, now)
                elif job.job_type == "synthesize_minutes":
                    # Ollama 未起動等で待機に戻る：transcript は閲覧可能な transcribed に戻す（基本設計 §26.4）
                    pipeline.on_summary_deferred(conn, job.meeting_id)
                repo.record_metric(conn, f"job_error_{err.error_class.lower()}", 1, meeting_id=job.meeting_id)
            # 完了時と同じく、流す行は後続処理の後にこのトランザクションの中で読んで確定する
            events = self._settled_events(conn, job, removed, followup)
        # 完了時と同じく、どちらもコミットの後に流す
        self._publish(events)

    @staticmethod
    def _settle_failed(conn, job: Job, err: JobError, ran_with: str | None, now: int) -> tuple[str | None, Job | None]:  # type: ignore[no-untyped-def]
        """failed と記録したジョブの後続処理。_on_failure の書き込みトランザクションの中で、モデルを落とした後（_downgrade_stt）に呼ぶ。

        戻り値は（後続処理で作ったジョブの id, 後続処理が消した failed の行の控え）。流すのは呼び出し側がコミットの後に行う。
        再試行できる失敗の回数切れで、会議のモデルが使ったモデル（ran_with）より小さければ、failed にせずにそのモデルで続ける。
        """
        if err.retryable and pipeline.retry_on_smaller_model(conn, job, ran_with, now + backoff_ms(job.attempts)) is not None:
            return None, None
        # merge の失敗では、後続処理が failed の行を消して作り直すことがある（rerun_merge_for_staged）。消す前に控え、
        # 消えていれば控えを流す。消した後は行を引けず、失敗のイベントが流れない（完了時と同じ）
        failed_row = repo.get_job(conn, job.id)
        followup = pipeline.on_job_failed(conn, job)
        return followup, failed_row if repo.get_job(conn, job.id) is None else None

    @staticmethod
    def _input_advanced(conn, job: Job, err: JobError) -> bool:  # type: ignore[no-untyped-def]
        """ハンドラが失敗に付けた入力の transcript の版（handle_summary）が、今の会議の版と違うか。付いていなければ False。"""
        if err.input_transcript_version is None:
            return False
        current = repo.get_meeting(conn, job.meeting_id)
        return current is not None and current.transcript_version != err.input_transcript_version

    def _downgrade_stt(self, conn, job: Job, ran_with: str | None) -> None:  # type: ignore[no-untyped-def]
        """会議単位でモデルを 1 段落とす（基本設計 §7.3）。ran_with は失敗したジョブが使ったモデル（ハンドラが失敗に付けた
        stt_model。無ければ lease 時点の model_name。手動 STT のジョブは model_name が無い）。

        落とすのは「モデル 1 つにつき 1 段」。同じモデルで並行して走っていた 2 件がどちらも OOM になっても、
        2 件目は既に落とした後なので会議のモデルを変えない（失敗 1 件につき 1 段にすると small → tiny まで落ちる）。
        ただし 2 件目のジョブの行には前のモデルが残っている（1 件目の一括更新のときは実行中だった）ので、落とした後のモデルに合わせる。
        会議のモデルが未記録なら ran_with から落とす。今の設定で選んだモデルは、ジョブを作った後に変わっていることがある。
        落とす先は配置済みのモデルに限る（未配置の段を選ぶと MODEL_MISSING で待ち続ける）。
        """
        meeting_id = job.meeting_id
        m = repo.get_meeting(conn, meeting_id)
        current = (m.stt_model_used if m else None) or ran_with or (self.ctx.models.stt.name if self.ctx.models.stt else None)
        if current is None:
            return
        if ran_with is not None and ran_with != current:
            if is_smaller_stt(current, ran_with):       # 会議のモデルの方が大きければ合わせない（もう一度 OOM になる）
                conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ? AND status IN ('pending','retrying')", (current, job.id))
            return
        nxt = downgrade_stt(current)
        while nxt is not None and nxt not in self.ctx.models.installed_stt:
            nxt = downgrade_stt(nxt)
        if nxt is None:
            return
        repo.update_meeting(conn, meeting_id, stt_model_used=nxt)
        # 落とした後のモデルより小さいモデルで待っているジョブ（設定を変えた後に作ったもの）は、大きい方へ変えない
        larger = STT_DOWNGRADE_ORDER[:STT_DOWNGRADE_ORDER.index(nxt)]
        # updated_at も進める。画面は updated_at の古い行だけを捨てるので、同じ値だと、更新の前に読んだ応答の後着が新しいモデルを前に戻す
        conn.execute(
            f"""UPDATE processing_jobs SET model_name = ?, updated_at = MAX(updated_at + 1, ?)
                WHERE meeting_id = ? AND job_type = 'transcribe_chunk' AND status IN ('pending','retrying')
                AND (model_name IS NULL OR model_name IN ({','.join('?' for _ in larger)}))""",
            (nxt, now_ms(), meeting_id, *larger),
        )
        repo.record_metric(conn, "stt_downgrade", 1, model_name=nxt, meeting_id=meeting_id)

    @staticmethod
    def _follow_downgrade(conn, job: Job) -> Job:  # type: ignore[no-untyped-def]
        """会議のモデルが落とされていれば、lease した STT のジョブもそのモデルに合わせる（基本設計 §7.3）。run_once が lease と同じトランザクションで呼ぶ。

        落としたときの一括更新（_downgrade_stt）は待機中の行だけを変える。そのとき実行中・failed だったジョブは、lease 切れの回収（Sweeper）・
        OOM 以外の失敗・利用者の再試行で、前のモデルのまま待機に戻る。戻す側で合わせると経路ごとに漏れるので、次に使うここで合わせる。
        会議のモデルの方が大きければ合わせない（_downgrade_stt と同じ）。model_name の無いジョブ（手動 STT）は、ハンドラが会議のモデルで走らせる
        """
        if job.job_type not in STT_JOB_TYPES or job.model_name is None:
            return job
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None or meeting.stt_model_used is None or not is_smaller_stt(meeting.stt_model_used, job.model_name):
            return job
        conn.execute("UPDATE processing_jobs SET model_name = ? WHERE id = ?", (meeting.stt_model_used, job.id))
        return job.model_copy(update={"model_name": meeting.stt_model_used})

    async def _heartbeat(self, job_id: str) -> None:
        """lease を延長し続ける。終わらせるのは取り消し（_execute）だけで、CancelledError は捕まえずにそのまま通す。"""
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL_S)
            try:
                async with self.ctx.db.write() as conn:
                    repo.heartbeat_job(conn, job_id, self.owner, now_ms(), LEASE_MS)
            except sqlite3.Error:
                # DB のロック・ディスク満杯。1 回の失敗でやめると、走っているジョブの lease が切れて Sweeper が戻し、二重に実行される。
                # lease は延長の間隔より長い（LEASE_MS）ので、次の周の延長で間に合う
                log.exception("lease renewal for job %s failed; retrying", job_id)

    @staticmethod
    def _job_events(conn, job_id: str, *, removed: Job | None = None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """流す job と meeting_status を、書き込みトランザクションの接続で読んで組み立てる（流すのはコミットの後に _publish で）。

        コミットの後に別の接続で読み直さない（§14 の Sweeper と同じ）。読み直しが失敗すると、開始ではハンドラもハートビートも
        始まらずに lease 切れまで止まり（試行を 1 回失う）、完了・失敗ではイベントが二度と流れない（画面は processing のまま）。
        removed はこのトランザクションで消した行の控え（消した行は読み直せないので控えを流す）。
        """
        job = removed if removed is not None else repo.get_job(conn, job_id)
        if job is None:
            return []
        events: list[JobEvent] = [(job.meeting_id, {"type": "job", "job": job.model_dump()})]
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is not None:
            events.append((job.meeting_id, {"type": "meeting_status", "status": meeting.status}))
        return events

    def _settled_events(self, conn, job: Job, removed: Job | None, followup: str | None) -> list[JobEvent]:  # type: ignore[no-untyped-def]
        """完了・失敗を記録したジョブと、後続処理で作ったジョブ（followup）のイベント。removed は後続処理が消した行の控え。

        行を消したのに同じ種別の行を作り直さなかったとき（ほかの Chunk を待つ merge）は、今の全件も流す。画面が前の行を入れ替えるのは、同じ種別の
        新しい行が届いたときだけなので、消えた行の控えだけを流すと、もう無い merge が残る
        """
        events = self._job_events(conn, job.id, removed=removed)
        created = repo.get_job(conn, followup) if followup is not None else None
        if created is not None:
            events += self._job_events(conn, created.id)
        if removed is not None and (created is None or created.job_type != removed.job_type):
            events.append((job.meeting_id, jobs_event(conn, job.meeting_id)))
        return events

    def _publish(self, events: list[JobEvent]) -> None:
        """_job_events で確定したイベントを流す。DB を読まない。"""
        for meeting_id, event in events:
            self.ctx.events.publish(meeting_id, event)

    def _publish_job(self, job_id: str) -> None:
        """コミットの後に読み直して流す。ハンドラが結果（STT・merge・要約の完了、録音を読めなかった失敗）をコミットした後に、Runner の記録が失敗した
        経路（_execute）だけが使う。その記録のトランザクションはロールバックしたので、中で読んだ行は使えない。"""
        try:
            with self.ctx.db.read() as conn:
                events = self._job_events(conn, job_id)
            self._publish(events)
        except Exception:  # noqa: BLE001  元の失敗（呼び出し側が送出する）を配信の失敗で置き換えない
            log.exception("publishing the committed job failed")
```

`_execute` の `except BaseException` は `CancelledError` を再送出し、それ以外を `JobError` に正規化して記録するためのもので、握りつぶしではない。

`_heartbeat` は、延長の書き込みが失敗しても（DB のロック・ディスク満杯。`sqlite3.Error`）記録して次の周で続ける。1 回の失敗で終わると、走っているジョブの lease が切れ、Sweeper が戻して二重に実行する。lease（5 分）は延長の間隔（60 秒）より長いので、続けて失敗しなければ間に合う。

`allowed_types` は、重ねない設定（`allow_concurrent_stt_and_llm` が `False`）では STT と要約を双方向に排他にする：STT の実行中は要約を、要約の実行中は STT を lease しない（基本設計 §5.2）。この設定は選定中の STT モデルで決めた値なので、`True` でも、実行中か今すぐ lease できる STT ジョブが実際に読むモデル（`repo.active_stt_models`。ジョブの `model_name`、無ければ会議の `stt_model_used`）と、前のジョブで読んで待機中のワーカーが抱えているモデル（`STTExecutor.resident_models`。§16.2）のどれかが、ワーカーの本数分で予算を超えるなら重ねない（`selection.may_overlap`）。選定だけを見ると、再実行で指定した `large-v3`（3 GiB）と 8B 級の LLM（5 GiB）が 6 GiB の GPU で重なる。再試行の時刻が来ていないジョブは数えない（モデル未配置の待機が、ほかの会議の重ねを止め続けない）。判定は `run_once` が lease と同じ書き込みロックの中で行うので、判定と lease の間に別の Runner の lease は入らない。vad と merge は GPU を使わないので止めない。要約の時間だけ、ほかの会議の STT が待つ。LLM も、選定中のものだけでなく、実行中の要約が使っているもの（`ctx.llm_in_flight`）のどれとも載ることを求める。推論中に設定（`PUT /v1/settings`）やモデルの画面（`GET /v1/models`）で選定が変わっても、走っているのは前の LLM なので、選定だけで決めると予算を超えて STT を始める。

実行中かは、行（`leased` / `processing`）に加えて実行中のハンドラの数（`ctx.stt_in_flight`・`ctx.summary_in_flight`。`_run_handler` が数える）でも判定する。STT の再実行（§21.3）と会議の削除は実行中のジョブの行も消し、Sweeper は lease の切れた行を待機に戻すが、どれも推論を止めない。lease の検査（§8 `lease_is_current`）が防ぐのは旧い試行が結果を書くことだけで、GPU は推論が終わるまで空かない。行だけで判定すると、要約の途中の再実行で、別の Runner が STT を始める（STT の途中なら要約を始め、待機中のワーカーを止める処理が走っている推論まで止める）。そのため、要約の途中で再実行すると、新しい STT は前の要約の推論が終わるまで待つ。

重ねない要約を lease したら、`run_once` は同じ書き込みロックの中で待機中の STT のワーカーを止め、モデルを手放させる（`_release_idle_stt_models`）。ワーカーはジョブが終わってもモデルを抱えたままなので、STT の終わりを待つだけでは、LLM を読み込むときのメモリの合計は重ねたときと変わらない。引き換えに、次の STT はモデルを読み直す。手放した後は `resident_models` が空になるので、一度だけ大きいモデルで再実行したために重ねられなくなった状態も、次の要約で元に戻る。STT が走っている間は、行が消えた試行も含めて止めない（推論を巻き込む）。要約の側の LLM は Ollama の `keep_alive`（5 分）で残るので、要約の直後に始まる STT とは重なりうる（OOM の扱いに任せる。基本設計 §12.2）。

`run_once` は、lease した STT のジョブのモデルを、同じトランザクションの中で会議のモデルに合わせる（`_follow_downgrade`）。OOM で会議のモデルを落としたとき（§15）、一括更新（`updated_at` も進める。画面は `updated_at` の古い行だけを捨てるので、進めないと、更新の前に読んだ応答の後着が新しいモデルを前に戻す）が変えるのは待機中の行だけで、そのとき実行中・`failed` だったジョブの行には前のモデルが残る。その行は、lease 切れの回収（§14）・OOM 以外の失敗・利用者の再試行で、前のモデルのまま待機に戻る。戻す側で合わせると経路ごとに漏れるので、次に使う側の 1 か所で合わせる。会議のモデルの方が大きいとき（落とした後ではない）は合わせない。

lease の判定は、その時点で選定中のモデルで行う。要約は始めるときに LLM を選び直し（`refresh_llm`）、STT はモデルが未配置だったときに選び直す（`refresh_stt`）ので、判定したものより大きいモデルで走ることがある。どちらのハンドラも、選び直した後・推論の前に、書き込みロックの中で判定し直す（要約は `_make_room_for_summary`、STT は `handle_transcribe` の先頭）。もう片方が実行中で一緒に載らなければ、推論を始めずに同じ行を待機へ戻す（`repo.requeue_job`。試行回数も戻す。要約なら会議も `transcribed` に戻す）。戻した後は `allowed_types` も同じ判定で lease しないので、取り直しを繰り返さない。要約は、STT が走っていなければ、待機中のワーカーが抱えるモデルを手放させてから始める。

要約は、選び直しを待つ間に lease を失っていれば、LLM を呼ばずに終わる。この検査・transcript の読み取り・版の控えは 1 つのトランザクションで行う（`_summarize`）。会議 ID だけで読むと、待つ間に会議が削除されて同じ ID で作り直されたとき、前のジョブが別の録音の transcript を LLM に送る（結果は lease の検査で捨てられるが、送ったことは取り消せない）。

merge は、終わっていない Chunk（STT 待ち・実行中か、STT が `failed` で除外もされていない）がある間は lease しない（`repo.merge_blocked_sql`）。待機中の merge は、後から無音 Chunk の手動 STT（§21.3）を受け付けても残るので、始めると、その Chunk を欠いた版を公開する。lease の後・書き込みの前に受け付けたときは、`handle_merge` が書かずに待機へ戻す（`repo.merge_is_blocked`）。lease の側で止めるので、STT の再試行を待つ間に merge を取っては戻すことを繰り返さない。

回数切れの判定（`retry.decide`・`repo.fail_exhausted_expired`）は会議のモデルを見ないので、最後の試行の間に会議のモデルが落とされると、落とした後のモデルを一度も試さないまま `failed` になり、次の lease が無いので `_follow_downgrade` にも届かない。そこで、再試行できる失敗の回数切れ（Runner の `_settle_failed`）と lease 切れの回数切れ（§14）は、後続処理の前に `pipeline.retry_on_smaller_model` を通す。会議のモデルが、その試行のモデルより小さければ、そのモデルの `retrying` に戻す。続けるたびにモデルは必ず小さくなるので、モデルの段数を超えては続かない。試行回数は戻さない（`attempts` は旧ワーカーを見分ける番号でもある）。行に `model_name` の無い手動 STT のジョブは、失敗なら `JobError.stt_model`、lease 切れなら試行が控えたモデル（`processing_jobs.attempt_stt_model`）で比べる。ワーカーごと落ちた試行は失敗を報告しないので、`handle_transcribe` がモデルを決めた直後に控え（`repo.record_attempt_stt_model`）、`lease_job` が消す。`model_name` に書かないのは、書くと次の試行の指定になり、試行の間に利用者が設定のモデルを変えても前のモデルのまま走る（消したモデルなら `MODEL_MISSING` で待ち続ける）ため。使ったモデルが分からないとき（手動 STT のジョブの、推論の前の失敗と、モデルを控える前の lease 切れ）は戻さず、`failed` にして利用者の再試行を待つ。

Runner が流す `job` / `meeting_status` は、ジョブの状態を書いた書き込みトランザクションの中で読んで確定し（`_job_events`）、コミットの後に流す（`_publish`）。コミットの後に別の接続で読み直さない（§14 の Sweeper と同じ）。開始（`mark_processing`）の後の読み直しが失敗すると、ハンドラもハートビートも始まらず、ジョブは lease 切れまで止まって試行を 1 回失う（最後の試行なら Sweeper が `failed` にする）。完了・失敗の後の読み直しが失敗すると、そのイベントは二度と流れず、画面は `processing` のまま止まる。完了・失敗では、後続のジョブを作った後（会議の状態が決まった後）に読む。例外は STT・merge・要約の結果のコミット後に完了の記録が失敗した経路で、記録のトランザクションはロールバックしたので、読み直した行を流す（`_publish_job`。配信の失敗は記録し、元の例外を送出する）。ハンドラのトランザクションで作ったジョブのイベントも、同じトランザクションの中で確定する（§20 `_created_job_events`）。ハンドラがコミットの後に流すイベントは、配信に失敗しても記録だけして続ける（§20 `_publish_committed`）。Runner へ伝えると、`completed` にした行が `retrying` に戻り（lease は `finish_job` が外すまで残っている）、コミット済みの merge・要約をもう一度行う。

---

# 14. Sweeper `jobs/sweeper.py`

lease が切れたジョブの扱いは 3 通りある（基本設計 §9.3）。

| 条件 | 扱い | 理由 |
| --- | --- | --- |
| 要約（`synthesize_minutes`）で、試行が控えた版（`input_transcript_version`）が今の会議の `transcript_version` と違う | 回数を問わず `pending` に戻し、試行回数も戻す（`repo.list_expired_stale_summaries` → `repo.requeue_job`。下の 2 つより先に、lease を外す前に行う） | 合成の途中でワーカーが落ちた間に merge が版を進めていれば、古い版に対する試行である（§12.7。Runner `_on_failure` の版の比較と同じ）。回数切れで `failed` にすると会議も `failed` になり、新しい版の要約は利用者が再試行するまで作られない。版は `handle_summary` が合成の前に控え、`lease_job` が消す。控える前に落ちた試行（`NULL`）は比べず、下の規則で回数を数える（前の試行の版で比べると、落ち続ける試行を回数を戻して際限なく繰り返す）。要約をコミットした試行は対象外：`handle_summary` は要約と同じトランザクションでジョブを `completed` にする（`repo.mark_job_committed`。lease は Runner の `finish_job` が外す）ので、`finish_job` の前に落ちても、この行と下の 2 つのどれにも当たらない（戻すと要約を作り直し、版が進んでいれば §12.7 で利用者の操作に限る「進んだ後の再生成」が自動で走る） |
| `attempts < max_attempts` | `pending` に戻す（`repo.sweep_expired`）。要約なら、`summarizing` の会議を `transcribed` に戻す（Runner の後回しと同じ。戻さないと、走っていない要約を実行中と見せる。lease しただけで始まっていなければ、会議の状態は変わっていないので触らない） | ワーカーが落ちた・固まった。別のワーカーがやり直す |
| `attempts >= max_attempts` | `failed`（`error_class = INTERNAL`）にし、`pipeline.on_job_failed()` を呼ぶ（`repo.fail_exhausted_expired`）。STT で、会議のモデルが行の `model_name`（無ければ、試行が控えた `attempt_stt_model`）より小さければ、その前にそのモデルの `retrying` に戻す（`pipeline.retry_on_smaller_model`。§13.2） | lease 切れは Runner の失敗処理（`retry.decide` の回数判定）を通らない。回数を見ずに戻すと、実行するたびにプロセスごと落とすジョブが、サーバーを起動し直すたびに永久に実行される。`attempts` は lease のたびに進むので、上限と比べられる |

`failed` になったジョブの後続処理は、ハンドラが失敗した場合（Runner の `_on_failure`）と同じ `pipeline.on_job_failed()` を通る。ジョブ種別ごとの状態は次のとおり。

| 失敗したジョブ | Chunk の `stt_status` | 会議の `status` | 後続 | 復旧 |
| --- | --- | --- | --- | --- |
| `vad_chunk` | 変えない（`pending` のまま。ただし結果をコミット済みなら進んだまま。下記） | 変えない（`transcribing`） | `pending` の Chunk が `ensure_merge_job` を止める。結果をコミット済みで、ほかの Chunk も終わっていれば merge を作る | 失敗したジョブの再試行（`POST /jobs/{id}/retry`）。録音を読めずに失敗した（`INVALID_AUDIO`）なら、再 PUT の修復でも待機に戻る（下記）。再試行は Chunk を変えず（`queued` に戻すのは transcribe の再試行だけ）、VAD の完了で `pending` の Chunk を `queued` / `skipped` に進める。除外（`exclude-failed`）の対象ではない |
| `transcribe_chunk` | `failed`（ただし既に `completed` なら変えない。下記） | 変えない（`transcribing`） | 未承認の `failed` ジョブが merge を止める | 再試行、または除外（`exclude-failed`。失敗区間は gap になる）。録音を読めずに失敗したなら、再 PUT の修復でも待機に戻る（下記） |
| `merge_transcript` | 変えない | 変えない（`transcribing`。書き込みをコミットした merge は `completed` で、ここには来ない。下記） | 要約ジョブを作らない。この merge が終わる前に置いた入れ替え待ちの撮り直し（控えた merge の id で判定）があれば、merge を作り直す（`rerun_merge_for_staged`。下記） | 失敗したジョブの再試行。除外の対象ではない |
| `synthesize_minutes` | 変えない | `failed`（transcript は閲覧できる。Invariant 2）。ただし既に `completed` なら変えない（下記） | なし | 再試行、または要約の再生成 |

transcribe のハンドラは、結果（segments と Chunk の `completed`）と同じトランザクションでジョブも `completed` にする（`repo.mark_job_committed`。要約と同じ）。コミットの後・Runner の `finish_job` の前にワーカーが落ちて lease が切れても、Sweeper はこの行を拾わない。拾うと、最後の試行ならジョブが `failed` になり、結果はあるのに、利用者が再試行か除外をするまで `ensure_merge_job` が merge を作らない（未承認の `failed` transcribe が止める）。念のため、`failed` で確定しても `completed` の Chunk は変えない（`on_transcribe_failed`）。

録音を読めずに `failed`（`INVALID_AUDIO`）になった VAD・STT は、同じ内容の再 PUT が録音のあることを確かめたら（書き戻したか、元から無事だった）、同じトランザクションで待機に戻す（`pipeline.restart_unreadable_jobs`。§21.2）。`INVALID_AUDIO` は再試行しない失敗で、確定の再送も確定済みの会議にはジョブを作らないので、戻さないと、録音は直ったのに利用者が再試行するまで会議が止まる。除外した STT（`cancelled`）は利用者の判断なので戻さない。ハンドラは、Chunk を `missing` にするのと同じトランザクションで、ジョブも `failed`（`INVALID_AUDIO`）にする（`repo.mark_job_unreadable`。STT は Chunk の `stt_status` も `failed` にする）。別々に記録すると、確かめ直しの間ロックを待っていた PUT は必ずその間に入り、戻すジョブが見えない。その間にワーカーが落ちると、Sweeper が lease 切れ（`INTERNAL`）として `failed` にするので、もう一度の PUT でも戻らない。lease は外さないので、続く Runner の `finish_job` は同じ行に当たり、所要時間を記録する。その前に PUT が待機に戻したジョブ（試行回数が変わる）と、利用者が除外したジョブ（`cancelled`）には当たらない。Runner の記録が失敗したら（DB のロック・ディスク満杯）、コミット済みの行を読み直して流す（`_publish_job`。STT・要約の完了と同じ。Sweeper はこの行を拾わない）。

完了済みの Chunk の撮り直し（STT の再実行など）が成功すると、`handle_transcribe` は lease の検査の後、その Chunk の segments を新しい結果で置き換える。Chunk が既に `completed`、または `completed` でなくても merge を通った行（`repo.has_merged_segments`。下記の手動 STT が `pending` に戻して残した前の結果）がある、または会議にまだ書き込んでいない実行中の merge がある（下記）なら、新しい結果を `staged_segments`（Chunk ごとの印は `segment_replacements`）に置き、次の merge が版を上げるのと同じトランザクションで入れ替える（`repo.promote_replacements`）。前の 2 つは、前の結果が公開中の版に載っていることがあるので消さない。どれにも当たらないときだけ、同じ書き込みトランザクションで segments を消してから入れる（merge を通っていない行はどの版にも載っていない）。その場で消すと、作り直す merge がコミットするまで transcript からその区間が抜け、merge が失敗し続ければ抜けたままになる。`INSERT OR IGNORE` で足すだけだと、モデルのダウングレードなどで件数や区切りが変わった新しい結果と古い行が混ざる。staged に置いたか、その場で入れ替えたかを問わず、完了済み（`completed` / `failed`）の merge ジョブも同じトランザクションで消す（初めての完了でも消す。下記）。ジョブの行を消すだけで、公開中の segments には触らない。前の結果で作った merge が撮り直しの前に終わっていると、その版（`merged_version`）から置き換えた区間が消え、`ensure_merge_job` は一意制約で merge を作り直せないためである。消しておけば `on_transcribe_completed` → `ensure_merge_job` が作り直し、transcript の版が上がる（`transcript_version` イベントも流れる）。会議と要約の扱いは手動 STT（§21 `transcribe_silent_chunk`）と同じで、会議は merge の完了で `transcribed` に戻り、要約は自動では作り直さない。merge が未実行（`pending`）なら、作り直さずにその merge が入れ替えてから新しい segments を読む。merge が実行中（`processing`）でまだ書き込んでいなければ、同じくその merge が入れ替える。書き込みをコミットした merge は、同じトランザクションで `completed` になっている（`repo.mark_job_committed`。下記）ので、撮り直しの完了は、Runner の完了の記録（`finish_job`）を待たずにその行を消し、merge を作り直す（ワーカーが `finish_job` の前に落ちていても同じ）。消した行の完了は Runner からは流れない（`finish_job` が 0 行）ので、`handle_merge` がコミットの直後に `completed` の行を流しておく。Runner も merge の完了を記録するときに入れ替え待ち（`repo.has_replacements`）を見て、残っていれば作り直す（今は残らない。念のため）。merge が書き込みの前に落ち続けて（回数切れ）・失敗して `failed` になると、実行中に置いた撮り直しは入れ替わらず、`failed` の行が一意制約で `ensure_merge_job` を止める。この場合は `on_job_failed` が、その merge が終わる前に置いた入れ替え待ち（`stage_replacement` が控えた merge の id。`repo.has_replacements_staged_during`。時刻では同じミリ秒の前後が分からない）を見て、残っていれば完了済みの行を消して `ensure_merge_job` で作り直す（`rerun_merge_for_staged`。必要な Chunk が `pending` のまま・vad が残る・未承認の `failed` transcribe があれば作らない）。1 度は作り直すが、撮り直しが控えたのは前の行の id なので、作り直した行も回数切れになれば作らない（落ち続ける merge を際限なく作り直さない）。このとき入れ替え待ちは staged に残り、transcript は前の版のまま待つ（受け入れた遅れ。失われはしない）。公開の契機は、利用者による `failed` の merge の再試行か、後の撮り直し・手動 STT の完了が作る merge で、どちらも控えた id を問わず会議の入れ替え待ちをすべて入れ替える（`promote_replacements`）。作り直した merge の実行中に置いた撮り直しはその行の id を控えるので、もう 1 度だけ作り直す。Phase 3 も同じ。消した `failed` の行は読み直せないので、Runner の `_on_failure` は消す前に控えた行を流す（完了時の作り直しと同じ。Sweeper は `RETURNING` の行を流す）。初めて完了する Chunk（手動 STT の無音 Chunk）も、まだ書き込んでいない実行中（`leased` / `processing`）の merge があれば同じく `staged_segments` に置く（その merge が失敗して `failed` になっても、入れ替え待ちを見て作り直せる）。`handle_transcribe` は初めての完了でも完了済みの merge を消す。手動 STT を受け付けた時点で実行中だった merge（`transcribe_silent_chunk` は消せない）が先に書き込みを終えていると、残った行が一意制約で作り直しを止める。ハンドラの中の `on_transcribe_completed` が作った merge（最後の Chunk の完了）は、`handle_transcribe` がコミットの後に流す（Runner の完了処理の `ensure_merge_job` は既存で `None` を返す）。vad の完了で Runner が作った merge も Runner が流す。手動 STT（§12 `request_rerun_stt`）は、まだ入れ替えていない撮り直しの結果も捨てる。除外しても Chunk が `completed` なので gap にならない。再試行（`POST /jobs/{id}/retry`）は `completed` の Chunk を `queued` に戻さない。戻すと、再試行がまた失敗したとき `on_transcribe_failed` が `completed` を見られず `failed`（gap）にする。再試行が成功すれば `on_transcribe_completed` が `completed` を書き直す。手動 STT は公開中の segments を消さずに Chunk を `pending` に戻すので、merge を通った行（`repo.has_merged_segments`）がある Chunk は、`completed` でなくても同じく `staged_segments` に置き、次の merge で入れ替える。やり直しの VAD が無音にした Chunk は空の入れ替えを置き（`on_vad_completed`。`ensure_merge_job` より先に置く）、merge で前の行を消す。やり直しの STT に失敗した Chunk は入れ替えを置かないので、除外（`exclude-failed`）すると前の行のまま merge し、行があるので gap にしない（§18 `render_lines`）。merge を通っていない行（merge 前の再実行・merge 待ちの手動 STT の結果）は、再実行を受け付けた時点で捨てる（`request_rerun_stt`）。どの版にも載っていないので公開中の transcript は変わらない。残すと、やり直しの VAD が無音にした Chunk は `has_merged_segments` が偽で入れ替えを置かず、その行を後の merge が公開する。

VAD は、ハンドラのコミットと `finish_job` の間で回収されうる。結果とジョブの完了を 1 トランザクションにはせず、後続処理の側で書き込み済みの結果を認める。STT（上記）・merge・要約は、結果と同じトランザクションでジョブを `completed` にする（`repo.mark_job_committed`）。その後の `finish_job` が失敗しても、Runner は読み直した行の `job` と `meeting_status` を流してから失敗を送出する（Sweeper が拾わない行なので、流さないと完了が届かない。§13 `_execute`）。要約を回収して戻すと作り直し、版が進んでいれば §12.7 で利用者の操作に限る「進んだ後の再生成」が自動で走るためである。

* merge：コミット済みの試行は `completed` なので回収されない。回収して戻すと、同じ内容で `transcript_version` だけが進み、`on_merge_completed` が会議を `transcribed` に戻す。lease が切れるまで（最長 5 分）に要約まで終わっていると、要約ジョブは一意制約で作り直されず、`completed` だった会議が `transcribed` のまま残る。最後の試行なら、transcript も要約もあるのに merge のジョブが `failed` と表示される。

* 要約：コミット済みの試行は `completed` なので回収されない。`on_summary_failed` は念のため `completed` の会議を変えない。ハンドラの失敗（Runner の `_on_failure`）では、`mark_processing` の時点で `on_summary_started` が会議を `summarizing` にしているので、ここに `completed` は来ない。
* VAD：`on_vad_completed` は Chunk が `pending` のときだけ結果を適用し、それ以外（既に `queued` / `completed` / `skipped` / `failed`）では `ensure_merge_job` だけを呼ぶ（`handle_vad` は VAD の値も書き換えない）。合わせて `POST /jobs/{id}/retry` は、`queued` に戻す対象を `transcribe_chunk` に限る。どちらかが欠けると、`failed` の vad ジョブの再試行が完了済みの Chunk を `queued` に戻し、transcribe ジョブは既存（一意制約）で作り直されないので、Chunk が `queued` のまま merge を止める。failed で確定したときは `pipeline.on_job_failed` が `ensure_merge_job` を呼ぶ：最後に終わった Chunk が無音（`skipped`）だと、後に merge を作る完了が無く、利用者が vad を再試行するまで会議が `transcribing` のまま止まる。結果を書く前の失敗では Chunk が `pending` なので何も作らない。merge が作られた後に vad を再試行しても、Chunk も transcript も変わらない。

再試行（`retry_job`）は `attempts` を 0 に戻す。vad / merge の失敗で会議を `failed` にしないのは、会議の `failed` が「merge が 1 回は終わった」を意味するためである（§21.1 `MERGED_STATUSES`。無音 Chunk の手動 STT などがこれで判定する）。vad の失敗で Chunk を `failed` にしないのは、`failed` が `BLOCKING_STT` に含まれず、他の Chunk の完了を契機にその Chunk を欠いたまま merge が作られるためである。

回収したジョブ（`pending` に戻したもの・`failed` にしたもの）と、その会議の状態は、書き込みトランザクションのコミット後に `events` へ流す（Runner の `_job_events` と同じ `job` / `meeting_status` の形。会議の状態は会議ごとに 1 回）。流さないと、SSE で見ている画面は `processing` のまま止まる。コミット前に流すと、受け取ったブラウザの `GET /jobs` が回収前の状態を読む。流す内容（ジョブは `UPDATE ... RETURNING` の行と、`on_job_failed` が作ったジョブ（戻り値の id。VAD・merge の失敗の後の merge。Phase 3 の差し替え版は分離の失敗でも作る）をトランザクションの中で読んだ行、会議は `on_job_failed` の後に読んだ行）はトランザクションの中で確定させ、コミット後に DB を読み直さない。読み直しが失敗すると、次の周は回収済みのジョブを選ばないので、そのイベントは二度と流れない。`on_job_failed` が `failed` の merge の行を消し、ほかの Chunk を待つので作り直せないときは、失敗の `job` の後に今の全件（`jobs`。§21.4）も流す。このため `sweep_once` / `run_forever` は `EventBroker` を受け取り、`repo.sweep_expired` は戻したジョブを返す。`on_failed` は `pipeline.on_job_failed` の差し替えで、Phase 2 では渡さない（Phase 3 の `serve` が、話者分離が有効かを添えて渡す）。

起動時の回収（`resume_finalized`）の照合は、ジョブの音声の読み取りと同じくイベントループの外のデーモンのスレッドで行い、`CHUNK_READ_TIMEOUT_S` で打ち切る（§20 `_read_off_loop`）。`serve` は回収が終わってから要求を受け付けるので、打ち切らないと、止まった記憶装置（取り外し中など）の 1 ファイルでサーバーがいつまでも起動しない。枠（`RESUME_READ_MAX_WORKERS`）はジョブの枠と分け、止まった照合が VAD・STT の読み取りの枠を埋めないようにする。枠が尽きたら残りの会議は読み始めないので、起動が待つのは 30 秒 × 枠の数（2）まで。打ち切った会議は無事か分からないだけなので、欠損とは記録せずに `finalized` のまま残し、次の起動で確かめ直す。

常駐ループ（`sweeper.run_forever`、`JobRunner.run_forever`）は、1 周の失敗（DB のロック、ディスク満杯）を記録して次の周へ進む。例外でループを抜けると、その `asyncio.Task` は誰も待っていないので黙って終わり、サーバーは Chunk を受け取り続けるのにジョブが 1 件も動かない状態になる。記録は標準の `logging`（`minutes_local.jobs.*`）に `ERROR` で出す。ハンドラを設定していなくても標準エラーに出る。

```python
# minutes_local/jobs/sweeper.py
"""lease 期限切れジョブの回収。起動時と 30 秒ごと。基本設計 §9.3。起動時には確定済みで止まった会議も回収する。"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path

from ..db import repo
from ..db.connection import Database, now_ms
from ..db.models import AudioChunk, Job, Meeting
from . import pipeline
from .events import EventBroker, jobs_event
from .handlers import _read_off_loop
from .retry import JobTimeoutError

log = logging.getLogger(__name__)

SWEEP_INTERVAL_S = 30.0

FailureHandler = Callable[[sqlite3.Connection, Job], str | None]
"""failed で確定したジョブの後続処理。既定は pipeline.on_job_failed。Phase 3 は、話者分離が有効かを渡すために差し替える。"""

# 起動時の照合（resume_finalized）の読み取りの枠。ジョブの枠（handlers._read_slots）と分け、止まった照合が VAD・STT の読み取りの枠を埋めないようにする。
# 普段同時に読むのは 1 件だけ。2 にして、読み取りの止まるファイルが 1 つあっても、残りの会議を確かめられるようにする。
# 記憶装置ごと止まっていれば、枠が尽きた後は読み始めない（起動が待つのは handlers.CHUNK_READ_TIMEOUT_S × この数まで）
RESUME_READ_MAX_WORKERS = 2
_resume_read_slots = threading.BoundedSemaphore(RESUME_READ_MAX_WORKERS)


async def resume_finalized(db: Database, data_dir: Path) -> int:
    """status が finalized のまま止まった会議に vad_chunk を作り、パイプラインを始める。起動時に 1 回呼ぶ。戻り値は始めた会議数。

    Phase 2 の finalize は finalized への遷移と on_finalized（transcribing への遷移）を 1 トランザクションで行うので、
    finalized が残るのは Phase 1 のサーバーで確定した会議（移行した DB）と、Phase 3 の doctor --rebuild が復元した会議だけ。
    finalize の再送は確定済みの会議にジョブを作らない（冪等）ので、ここで拾わないと処理されないまま残る。
    on_finalized は transcribing に進めるので 2 回目の起動では拾わない。insert_job は既存ジョブを作り直さない（冪等）。
    始める前に finalize と同じ規則（source ごとの連番の連続、pipeline.chunk_file_intact）で登録済みファイルを照合する。
    欠損・破損があれば始めず finalized のまま残す（失敗する vad ジョブで止めない。ファイルを直せば次の起動で拾う）。
    sha256 の計算は書き込みロックの外で行い、ロック下では状態だけ確かめ直す。
    読み取りはイベントループの外で行い、止まれば打ち切る（_chunks_intact）。打ち切った会議も finalized のまま残し、次の起動で拾う。
    """
    with db.read() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM meetings WHERE status = 'finalized' ORDER BY id").fetchall()]
        chunks_of = {meeting_id: repo.list_chunks(conn, meeting_id) for meeting_id in ids}
    intact = [meeting_id for meeting_id in ids if await _chunks_intact(data_dir, chunks_of[meeting_id])]
    resumed = 0
    async with db.write() as conn:
        for meeting_id in intact:
            current = repo.get_meeting(conn, meeting_id)
            if current is None or current.status != "finalized":
                continue
            pipeline.on_finalized(conn, meeting_id)
            resumed += 1
        if len(intact) < len(ids):
            repo.record_metric(conn, "resume_finalized_skipped", len(ids) - len(intact))
    return resumed


async def _chunks_intact(data_dir: Path, chunks: list[AudioChunk]) -> bool:
    """会議の登録済みファイルがそろっていて無事か。最初の欠損・破損・打ち切りで終える。

    ファイルは、ジョブと同じくイベントループの外のデーモンのスレッドで読む（handlers._read_off_loop）。ループで読むと、止まった記憶装置
    （取り外し中など）でサーバーがいつまでも起動しない。打ち切り・枠が無いとき（JobTimeoutError）は、無事か分からないので始めない（欠損とも記録しない）
    """
    for source in ("mic", "system"):
        seqs = sorted(c.sequence_no for c in chunks if c.source == source)
        if seqs != list(range(len(seqs))):
            return False
    for c in chunks:
        try:
            if not await _read_off_loop(partial(pipeline.chunk_file_intact, data_dir, c), c.id, _resume_read_slots):
                return False
        except JobTimeoutError as e:
            log.warning("meeting %s stays finalized until the next start: %s", c.meeting_id, e)
            return False
    return True


def _fail_exhausted(conn: sqlite3.Connection, now: int) -> tuple[list[Job], list[Job]]:
    """lease が切れ、試行回数も使い切ったジョブを failed にする。戻り値は（failed にしたもの, 落とした後のモデルの再試行に戻したもの）。

    戻すのは、最後の試行の間に会議のモデルが落とされた STT だけ（Runner._settle_failed と同じ規則。pipeline.retry_on_smaller_model）。
    行に model_name の無いジョブ（手動 STT）は、試行が控えたモデル（repo.record_attempt_stt_model）で比べる
    """
    failed: list[Job] = []
    resumed: list[Job] = []
    for job in repo.fail_exhausted_expired(conn, now):
        waiting = pipeline.retry_on_smaller_model(conn, job, job.model_name or repo.attempt_stt_model(conn, job.id), now)
        if waiting is None:
            failed.append(job)
        else:
            resumed.append(waiting)
    return failed, resumed


async def sweep_once(db: Database, events: EventBroker, on_failed: FailureHandler | None = None) -> int:
    """lease が切れたジョブを回収する。戻り値は回収した件数（待機に戻した数 + 回数切れで failed にした数）。"""
    async with db.write() as conn:
        now = now_ms()
        # 要約は、合成に使った版（handle_summary が控える）から transcript が進んでいれば古い版に対する試行なので、回数切れでも
        # failed にせず、同じ行を pending に戻す（requeue_job。試行回数は戻す。§12.7。Runner._on_failure の版の比較と同じ）。
        # failed にすると会議も failed になり、新しい版の要約は利用者が再試行するまで作られない。lease を外す前（下の 2 つより先）に
        # 戻す（requeue_job は lease の所有者と attempts で行を選ぶ）。版が同じなら下の規則どおり回数を数える
        stale: list[Job] = []
        for job in repo.list_expired_stale_summaries(conn, now):
            if repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts):
                requeued_job = repo.get_job(conn, job.id)
                if requeued_job is not None:
                    stale.append(requeued_job)
        # 回数を使い切ったものは pending に戻さず failed にする（落ち続けるジョブを永久に実行しない。§8 fail_exhausted_expired）
        exhausted, downgraded = _fail_exhausted(conn, now)
        followups: list[Job] = []   # on_job_failed が作ったジョブ（merge など）。行はトランザクションの中で読む
        shrunk: set[str] = set()    # on_job_failed が failed の行を消し、同じ種別の行を作り直さなかった会議（ほかの Chunk を待つ merge）
        for job in exhausted:
            followup_id = (on_failed or pipeline.on_job_failed)(conn, job)
            followup = repo.get_job(conn, followup_id) if followup_id is not None else None
            if followup is not None:
                followups.append(followup)
            if repo.get_job(conn, job.id) is None and (followup is None or followup.job_type != job.job_type):
                shrunk.add(job.meeting_id)
        expired = repo.sweep_expired(conn, now)
        for job in expired:
            if job.job_type == "synthesize_minutes":
                _defer_summary(conn, job.meeting_id)
        requeued = stale + downgraded + expired
        if requeued or exhausted:
            repo.record_metric(conn, "lease_expired", len(requeued) + len(exhausted))
        if exhausted:
            repo.record_metric(conn, "lease_expired_exhausted", len(exhausted))
        # 流す内容はトランザクションの中で確定させる。コミット後に読み直すと、読み取りの失敗でイベントが失われ、
        # 次の周は回収済みのジョブを選ばないので二度と流れない。ジョブは更新した後の行（on_job_failed は回収したジョブの行を変えない）と、
        # on_job_failed が作ったジョブ（流さないと lease されるまで pending の行がイベントに出ない）
        jobs = exhausted + requeued + followups
        meetings = {j.meeting_id: repo.get_meeting(conn, j.meeting_id) for j in jobs}
        lists = {meeting_id: jobs_event(conn, meeting_id) for meeting_id in shrunk}
    # 配信はコミットの後。トランザクションの中で流すと、受け取ったブラウザの GET /jobs が回収前の状態を読む
    _publish(events, jobs, meetings)
    for meeting_id, event in lists.items():
        events.publish(meeting_id, event)      # 消えた行の失敗（上の job）の後に流し、画面のジョブを今の全件に置き換えさせる
    return len(requeued) + len(exhausted)


def _defer_summary(conn: sqlite3.Connection, meeting_id: str) -> None:
    """待機に戻した要約の会議を、Runner の後回しと同じく transcribed に戻す。summarizing のままだと、走っていない要約を実行中と見せる。

    summarizing でなければ触らない：lease しただけで始まっていない試行（再生成なら completed などのまま）と、途中で merge が進めた会議
    """
    meeting = repo.get_meeting(conn, meeting_id)
    if meeting is not None and meeting.status == "summarizing":
        pipeline.on_summary_deferred(conn, meeting_id)


def _publish(events: EventBroker, jobs: list[Job], meetings: dict[str, Meeting | None]) -> None:
    """回収したジョブと会議の状態を、Runner._job_events と同じ形で流す。会議の状態は会議ごとに 1 回。"""
    for job in jobs:
        events.publish(job.meeting_id, {"type": "job", "job": job.model_dump()})
    for meeting_id, meeting in meetings.items():
        if meeting is not None:
            events.publish(meeting_id, {"type": "meeting_status", "status": meeting.status})


async def run_forever(db: Database, events: EventBroker, stop: asyncio.Event, interval_s: float = SWEEP_INTERVAL_S,
                      on_failed: FailureHandler | None = None) -> None:
    sweep = sweep_once if on_failed is None else partial(sweep_once, on_failed=on_failed)
    while not stop.is_set():
        try:
            await sweep(db, events)
        except Exception:  # noqa: BLE001
            # 1 回の失敗（DB のロックなど）でループを終わらせない。終わると、落ちたワーカーの lease が回収されなくなる
            log.exception("sweeper iteration failed; retrying")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
        except asyncio.TimeoutError:
            pass
```

---

# 15. 状態遷移とコードの対応

基本設計 §9.1 の遷移図を再掲し、各遷移を実装する関数を対応付ける。

```mermaid
stateDiagram-v2
    [*] --> pending : pipeline.on_finalized / ensure_merge_job / on_merge_completed / retry_job
    pending --> leased : repo.lease_job（UPDATE ... RETURNING）
    leased --> processing : repo.mark_processing
    processing --> completed : repo.finish_job(status=completed)
    processing --> retrying : retry.decide → retrying。STT の回数切れで会議のモデルの方が小さければ pipeline.retry_on_smaller_model（sweeper.sweep_once も同じ）
    processing --> failed : retry.decide → failed
    retrying --> pending : lease_job の next_run_at <= now 条件で再取得（状態列は retrying のまま lease される）
    leased --> retrying : sweeper.sweep_once（STT の回数切れで会議のモデルの方が小さい。pipeline.retry_on_smaller_model）
    leased --> pending : sweeper.sweep_once（attempts < max_attempts）
    processing --> pending : sweeper.sweep_once（attempts < max_attempts）
    processing --> pending : handlers.handle_summary → repo.requeue_job（合成の間に transcript の版が進んだ）。合成・検証の失敗で版が進んでいれば runner._on_failure → repo.requeue_job
    leased --> failed : sweeper.sweep_once（attempts >= max_attempts）
    processing --> failed : sweeper.sweep_once（attempts >= max_attempts）
    pending --> cancelled : pipeline.exclude_failed / request_rerun_stt
    retrying --> cancelled : 同上
    failed --> pending : repo.retry_job（API POST /jobs/{id}/retry）
    failed --> cancelled : pipeline.exclude_failed
    completed --> [*]
    cancelled --> [*]
```

| 遷移 | 実装 | 補足 |
| --- | --- | --- |
| `retrying → pending` | 明示的な UPDATE はない。`lease_job` が `status IN ('pending','retrying') AND next_run_at <= now` で直接 `leased` にする | 基本設計 §9.1 の `retrying → pending` は論理遷移。DB 上は `retrying → leased` |
| `OOM` 時のダウングレード | `JobRunner._downgrade_stt` | `meetings.stt_model_used` と、未実行 `transcribe_chunk` の `model_name` を一括更新。落とす前から走っていたジョブの完了（`handle_transcribe`）は、会議のモデルを書き込みトランザクションの中で読み直し、未記録のときだけ記録する（STT の前に読んだ値で決めると、落としたモデルを元に戻す）。落とす前のモデルは、`handle_transcribe` が失敗に付けた、推論に使ったモデル（`JobError.stt_model`）で決める。会議のモデルが未記録のときも同じで、今の設定で選んだモデルからは決めない（ジョブを作った後に大きいモデルへ変えていると、1 段も落とさずに同じモデルで OOM を繰り返す）。一括更新は、落とした後のモデルより小さいモデルで待っているジョブを変えない。手動 STT のジョブは `model_name` が無く、行だけを見ると、並行した 2 件の OOM で 2 段落ちる。並行した 2 件目は会議のモデルを変えないが、そのジョブの行には落とす前のモデルが残っている（一括更新のときは実行中だった）ので、落とした後のモデルに合わせる。合わせないと前のモデルで OOM を繰り返し、回数切れで `failed` になって merge を止める。会議のモデルの方が大きいとき（落とした後ではない）は合わせない。OOM 以外で待機に戻ったジョブ（lease 切れの回収・時間切れ・利用者の再試行）は、次の lease で合わせる（§13 `_follow_downgrade`） |
| `MODEL_MISSING` / `PROVIDER_UNREACHABLE` | `retry.decide` が `consume_attempt=False`。Runner が `attempts` を戻す | 無期限 retry。5 分間隔 |
| 音声の読み取りの枠が無い（`ReadSlotBusyError`。`TIMEOUT` として記録） | 同上（`JobTimeoutError` の子で `counts_attempt = False`） | 無期限 retry。5 分間隔。読み取りを始めていないので、ファイルが無事かは分からない。回数を使うと、止まった読み取りが枠を占める間に無事なファイルのジョブまで回数切れの `failed` になる。STT が Overlap に使う前の Chunk の読み取りは例外で、再試行にせず Overlap なしで続ける（`handle_transcribe` が `JobTimeoutError` として捕まえる） |
| 旧ワーカーの完了報告 | `repo.finish_job` の `lease_owner` + `attempts` 条件が 0 行 | Sweeper で回収後の二重完了を防ぐ |
| STT の回数切れで、会議のモデルの方が小さい | `pipeline.retry_on_smaller_model`（Runner の `_settle_failed` と `sweeper.sweep_once` が、`on_job_failed` の前に呼ぶ） | 落とした後のモデルを試さないまま Chunk が `failed` になり、merge を止める（§13.2）。再試行しない失敗（`INVALID_AUDIO`）は対象外 |
| lease 切れで回数切れ | `repo.fail_exhausted_expired` → `pipeline.on_job_failed` | `failed` の後続処理（Chunk を `failed` にする、会議を `failed` にする）は Runner の `_on_failure` と同じ関数を通る（§14） |
| 旧ワーカーの結果書き込み | `repo.insert_segments` が `lease_is_current` で弾く | 失効した結果が UNIQUE 行を先取りし、正規の再試行の結果が捨てられるのを防ぐ |
| 旧ワーカーの VAD 書き込み | `handlers.handle_vad` が書き込みトランザクションの先頭で `lease_is_current` を確かめ、失効していれば Chunk も `on_vad_completed` も書かない（モデル未配置の分岐も同じ） | 回数切れで `failed` になった vad ジョブを残したまま Chunk が進む |
| 読めなかった Chunk の missing | `handlers._recover_unreadable_chunk`（`handle_vad`・`handle_transcribe` の共通）が書き込みトランザクションの先頭で `lease_is_current` を確かめ、失効していれば missing を書かずに `InvalidAudioError` を投げる。現行なら同じロックの下で保存済みファイルを確かめ直し（`_recheck_stored_pcm`）、修復済みならその音声で続け、打ち切りなら missing にせず TIMEOUT。missing にしたら、同じトランザクションでジョブも `failed` にする（`repo.mark_job_unreadable`）。`handle_transcribe` は Overlap に使う前の Chunk が読めなくても Overlap なしで続け、どちらの Chunk も missing にしない | 失効した旧ワーカーが、再 PUT で修復済み・再試行中の Chunk を missing にし、再試行しない INVALID_AUDIO で止める。前の Chunk の欠損で、読める今の Chunk まで missing になる |
| 止まった音声の読み取り | `handlers._read_off_loop` が VAD・STT の読み取り（sha256 の照合を含む）をデーモンのスレッドで行い、`CHUNK_READ_TIMEOUT_S`（30 秒）で打ち切って `JobTimeoutError`（TIMEOUT）にする。missing にはしない。枠（`CHUNK_READ_MAX_WORKERS`）はスレッドが終わるまで返さず、枠が無ければ読み取りを始めずに TIMEOUT（`ReadSlotBusyError`。回数を使わずに 5 分ごとに再試行する。確かめ直しの枠が無いときは回数を使う）。読み取り自体の `TimeoutError`（OSError）は打ち切りと分けて投げ直す（投げ直すのは上限の前に失敗で終わったときだけ。終わったかどうかは上限の時点で決め、その時点で終わっていなければ、直後に成功・失敗のどちらで終わっても打ち切りの TIMEOUT）。STT の前の Chunk の打ち切り・枠が無いとき（`ReadSlotBusyError`）は Overlap なしで続ける（待たない） | イベントループで読むと、止まった記憶装置の読み取りが API・SSE・heartbeat まで止める。`asyncio.to_thread` だけでは heartbeat が lease を延ばし続けて終わらず、止まったスレッドが既定の executor を埋め、終了時の join でサーバーの停止も止める |
| lease 切れ後の VAD 再試行 | `pipeline.on_vad_completed` は `pending` の Chunk にだけ適用する。`POST /jobs/{id}/retry` は `transcribe_chunk` のときだけ Chunk を `queued` にする | 結果をコミットした後に lease が切れて回数切れで回収された vad ジョブを再試行すると、完了済みの Chunk が `queued` に戻り、transcribe ジョブは既存なので作り直されず止まる |
| lease 切れ後の transcribe 回収 | `handlers.handle_transcribe` が結果と同じトランザクションでジョブを `completed` にする（`repo.mark_job_committed`。lease は Runner の `finish_job` が外す）。念のため、`pipeline.on_transcribe_failed` は `completed` の Chunk を変えず、再試行（`pipeline.retry_failed_job`）も `completed` の Chunk を `queued` に戻さない | ハンドラのコミットと `finish_job` の間で lease が切れ、Sweeper が回数切れで回収すると、結果はあるのに `failed` のジョブが merge を止める。Chunk まで `failed` にすると、書き込み済みの segments が gap になる |
| 録音の修復の後の VAD・STT | 登録済みの Chunk の PUT が、録音のあることを確かめたのと同じトランザクションで `pipeline.restart_unreadable_jobs` を呼び、`INVALID_AUDIO` で `failed` の VAD・STT を待機に戻す。`failed` は `missing` と同じトランザクションで記録してあるので、直後の PUT でも、試行が落ちた後の PUT でも見つかる（`repo.mark_job_unreadable`） | 再試行しない失敗なので、録音を書き戻しても、利用者が再試行するまで会議が止まる |
| 完了済みの Chunk の撮り直し（STT の再実行など） | `handle_transcribe` は lease の検査の後、Chunk の segments を置き換える。Chunk が既に `completed`、または `completed` でなくても merge を通った行（`repo.has_merged_segments`。STT の再実行が `pending` に戻して残した前の結果）があるか、会議に実行中（`leased` / `processing`）の merge があれば、新しい結果を `staged_segments` に置き（Chunk ごとの印は `segment_replacements`）、次の merge が版を上げるのと同じトランザクションで入れ替える（`repo.promote_replacements`）。どれでもなければ同じトランザクションで消してから入れる（merge を通っていない行はどの版にも載っていない）。どちらでも完了済みの merge ジョブを消し（初めての完了でも）、`on_transcribe_completed` → `ensure_merge_job` が作り直す | 前の attempt の segments に新しい結果が混ざる。前の結果で merge が終わっていると、置き換えた区間がその版から消えたまま merge が作り直されない。merge を通った行をその場で消すと、merge のコミットまで（失敗すればその後も）公開中の版から区間が抜ける。実行中の merge が書き込みの前に失敗すると、結果は版に入らず、`failed` の行が一意制約で merge を止める（staged なら、入れ替え待ちを見て作り直す。`rerun_merge_for_staged`） |
| 旧ワーカーの merge 書き込み | `handlers.handle_merge` が書き込みトランザクションの先頭で `lease_is_current` を確かめ、失効していれば transcript・会議の `transcribed`・要約ジョブのどれも書かない | 回数切れで `failed` になった merge ジョブを残したまま transcript の版が進み、要約ジョブが作られて会議が `completed` まで進む。lease を取り直した新しいワーカーと二重に merge すると版が 2 回進む |
| lease 切れ後の merge 回収 | `handlers.handle_merge` が、transcript・会議の `transcribed`・要約ジョブと同じトランザクションでジョブを `completed` にする（`repo.mark_job_committed`。lease は Runner の `finish_job` が外す）。コミットの直後にその行を流す | ハンドラのコミットと `finish_job` の間で lease が切れると、回収すれば同じ内容で版だけが進み、要約まで終えた会議が `transcribed` に戻る（要約ジョブは一意制約で作り直されない）。回数切れなら、transcript があるのに merge が `failed` になる |
| 旧ワーカーの要約書き込み | `handlers.handle_summary` が書き込みトランザクションの先頭で `lease_is_current` を確かめ、失効していれば要約も会議の `completed` も書かない | Sweeper が回数切れで `failed`（会議も `failed`）にした後に書くと、要約の結果を誰も確かめないまま会議が `completed` に戻る。`finish_job` の条件はジョブ行しか守らない |
| STT の再実行の途中で受け付けた要約の再生成 | `repo.lease_job` は、会議が `transcribing` の間は要約を取らない。再実行の merge が会議を `transcribed` にした後に、新しい版の要約として 1 回だけ走る | 始めると、やり直しが残っているのに会議が `completed`（失敗すれば `failed`）になる。終わった要約の行が一意制約で残り、merge の `on_merge_completed` が新しい版の要約を作れない |
| 合成の間に transcript の版が進んだ要約 | `handlers.handle_summary` が書き込みトランザクションで会議の `transcript_version` を読み直し、合成に使った版と違えば要約を保存せず、会議も `completed` にしない。`repo.requeue_job` で同じ行を `pending` に戻す（試行回数は戻す。lease を外すので Runner の `finish_job` は 0 行）。合成・検証が失敗したときは、`handle_summary` が合成に使った版を `JobError.input_transcript_version` に付けて投げ、Runner の `_on_failure` が失敗を記録する書き込みトランザクションの中で今の版と比べる。進んでいれば失敗として記録せずに同じく戻す（古い版に対する失敗。版が同じなら従来どおり失敗として記録する）。比較と記録を別のトランザクションにすると、その間に merge が版を進めたとき `failed` になる。合成の途中でワーカーが落ちたとき（失敗の報告が無い）は、`handle_summary` が合成の前にジョブの行へ控えた版（`repo.record_input_transcript_version`。`lease_job` が消す）を Sweeper が回収のトランザクションで今の版と比べ、進んでいれば回数切れでも同じく戻す（§14） | 撮り直しの入れ替え・手動 STT の後の merge が合成中に版を進めると、merge の `on_merge_completed` は要約ジョブを一意制約で作れない。そのまま保存すると、新しい版の transcript に古い版の要約が組になり、会議は `completed` になる |
| lease 切れ後の要約回収 | `handlers.handle_summary` が要約と同じトランザクションでジョブを `completed` にする（`repo.mark_job_committed`。lease は Runner の `finish_job` が外す）。`pipeline.on_summary_failed` も念のため `completed` の会議を変えない | lease が有効なうちに要約をコミットし、`finish_job` の前に lease が切れると、回収すれば要約を作り直し（版が進んでいれば自動の再生成）、回数切れなら要約があるのに会議が `failed` になる。コミット済みの試行は Sweeper の対象（`leased` / `processing`）から外れるので、どちらも起きない |
| 回収の配信 | `sweeper._publish`（コミット後） | §14 |

---

# 16. STT `stt/`

## 16.1 Provider 抽象と Fake

```python
# minutes_local/stt/provider.py
"""STT Provider 抽象（v4.0 §79 の Provider Adapter）。ワーカープロセスでも import されるため DB に依存しない。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class STTSegment:
    start_s: float
    end_s: float
    text: str
    avg_logprob: float
    no_speech_prob: float


@dataclass(frozen=True)
class STTRequest:
    pcm: bytes                      # PCM16 LE mono 16kHz
    model_name: str
    compute_type: str
    models_dir: str                 # Path は pickle 可能だが文字列で統一
    language: str | None            # None = 自動判定
    beam_size: int = 5
    word_timestamps: bool = True
    initial_prompt: str | None = None
    device: str = "cpu"             # "cuda" | "cpu"。SttCandidate.device をそのまま渡す（§9）


@dataclass(frozen=True)
class STTResult:
    segments: tuple[STTSegment, ...]
    language: str | None
    model_name: str
    model_load_ms: int = 0
    words_available: bool = True
    extra: dict[str, float] = field(default_factory=dict)


class STTProvider(Protocol):
    def transcribe(self, req: STTRequest) -> STTResult: ...
```

```python
# minutes_local/stt/fake_provider.py
"""テスト用 STT。決定的で、PCM のエネルギーに基づいて 5 秒ごとのセグメントを返す。"""
from __future__ import annotations

import struct
from collections.abc import Callable

from ..jobs.retry import JobError
from .provider import STTProvider, STTRequest, STTResult, STTSegment

SegmentScript = Callable[[STTRequest], list[STTSegment]]


def rms_of(pcm: bytes, start: int, end: int) -> float:
    n = (end - start) // 2
    if n <= 0:
        return 0.0
    samples = struct.unpack_from(f"<{n}h", pcm, start)
    return (sum(s * s for s in samples) / n) ** 0.5 / 32768.0


class FakeSTTProvider(STTProvider):
    def __init__(self, script: SegmentScript | None = None, fail_first: JobError | None = None,
                 segment_s: float = 5.0) -> None:
        self.script = script
        self.fail_first = fail_first
        self.segment_s = segment_s
        self.calls: list[STTRequest] = []

    def transcribe(self, req: STTRequest) -> STTResult:
        self.calls.append(req)
        if self.fail_first is not None:
            err, self.fail_first = self.fail_first, None
            raise err
        if self.script is not None:
            segs = self.script(req)
        else:
            segs = self._energy_segments(req)
        return STTResult(segments=tuple(segs), language=req.language or "ja", model_name=req.model_name)

    def _energy_segments(self, req: STTRequest) -> list[STTSegment]:
        step = int(self.segment_s * 16000) * 2
        out: list[STTSegment] = []
        for i, start in enumerate(range(0, len(req.pcm), step)):
            end = min(start + step, len(req.pcm))
            if rms_of(req.pcm, start, end) < 0.01:
                continue
            out.append(STTSegment(start / 32000, end / 32000, f"{req.model_name}-seg{i}", -0.2, 0.05))
        return out


def probe_in_worker(req: STTRequest) -> STTResult:
    """PoolExecutor のテスト用のワーカー関数（§23.8.2）。model_name で挙動を選ぶ。

    spawn したプロセスが import できるよう、テストファイルではなくパッケージ内のトップレベルに置く。
    """
    import os
    import time
    if req.model_name == "hang":
        time.sleep(60)          # 固まった推論
    if req.model_name == "slow":
        time.sleep(3)           # 無事に終わるが、並行した要求の失敗より後まで走る
    if req.model_name == "die":
        os._exit(1)             # OS に殺された・ネイティブ層で落ちた
    return STTResult(segments=(), language=None, model_name=req.model_name)
```

## 16.2 Executor（プロセスプールと inline）

`PoolExecutor` はプールを作り直せる（基本設計 §5.1「STT がクラッシュしても API は生き残るが、プールの再生成が必要」）。作り直すのはタイムアウトとワーカーの異常終了の 2 つで、どちらも放置すると以後の STT が進まない。プールはワーカー 1 本ずつに分ける（`_Worker`）。1 つのプールに 2 本持たせると、1 本が落ちたときに走っていた要求がすべて同じ `BrokenProcessPool` を、始めた順に受ける。先に気づいた方を原因とみなすと、先に始めた無事な会議のモデルを落とし、落ちたモデルはそのまま再試行する。ジョブから見た結果は次のとおり。

| 起きたこと | このジョブの結果 | 並行して走っていた他のジョブ |
| --- | --- | --- |
| タイムアウト | `TIMEOUT`（`handle_transcribe` が `JobTimeoutError` にする）。そのワーカーを作り直す | そのまま走り続ける |
| ワーカーの異常終了 | `OOM`（1 段落として再試行）。そのワーカーを作り直す | そのまま走り続ける |
| 待機中のワーカーの異常終了 | 次のジョブが始めるときに気づき、作り直してから走らせる（そのジョブの失敗にしない） | そのまま走り続ける |
| 待つ側の取り消し | ワーカーは推論が実際に終わるまで空きにしない（次のジョブを、走っている推論の後ろに並べない） | そのまま走り続ける |

```python
# minutes_local/stt/executor.py
"""STT の実行先。本番は ProcessPoolExecutor、テストは InlineExecutor。"""
from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from functools import partial
from typing import Protocol

from ..jobs.retry import JobError, OOMError
from .provider import STTProvider, STTRequest, STTResult


class STTExecutor(Protocol):
    async def transcribe(self, req: STTRequest, timeout_s: float) -> STTResult: ...
    def resident_models(self) -> Collection[str]: ...
    def release_models(self) -> None: ...
    def shutdown(self) -> None: ...


class InlineExecutor:
    """provider を同一プロセスのスレッドで実行する。Fake Provider 用。"""

    def __init__(self, provider: STTProvider) -> None:
        self.provider = provider

    async def transcribe(self, req: STTRequest, timeout_s: float) -> STTResult:
        return await asyncio.wait_for(asyncio.to_thread(self.provider.transcribe, req), timeout=timeout_s)

    def resident_models(self) -> Collection[str]:
        return ()

    def release_models(self) -> None:
        return None

    def shutdown(self) -> None:
        return None


class _Worker:
    """ワーカープロセス 1 本（max_workers=1 のプール）と、その状態。作り直すときは丸ごと入れ替える。"""

    def __init__(self) -> None:
        import multiprocessing as mp
        self.pool = ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"))   # プロセスは最初の submit で始まる
        self.model: str | None = None    # 最後に渡したモデル。ワーカーは 1 つだけを、ジョブが終わっても抱える（FasterWhisperProvider）
        self.busy = False


class PoolExecutor:
    """faster-whisper をワーカープロセスで実行する（基本設計 §5.1）。ワーカーは DB を触らない。

    プールは 1 本ずつ（max_workers=1）に分ける。1 つのプールに 2 本持たせると、1 本が落ちたときに走っていた要求が全部同じ
    BrokenProcessPool を受け、どの要求のワーカーが落ちたか分からない（先に始めた無事な要求を OOM とみなし、その会議のモデルを落としてしまう）。
    分ければ、受けた要求が落ちたワーカーのもので、ほかの要求は走り続ける。

    プールは壊れたら作り直す（基本設計 §5.1「プールの再生成が必要」）。壊れたとみなすのは次の 2 つの場合：
    - タイムアウト：実行中のタスクは cancel できない。放置すると固まった推論がワーカーと GPU を握り続け、
      ワーカーが 1 本なら後続のジョブも順番待ちのままタイムアウトする。
    - ワーカーの異常終了（OS のメモリ不足による kill、ネイティブ層のクラッシュ）：ProcessPoolExecutor は
      BrokenProcessPool になり、以後の submit がすべて失敗する。

    壊れていなくても、待機中のワーカーが抱えるモデルのメモリを空けるために作り直すことがある（release_models。重ねない要約の前に Runner が呼ぶ）。
    """

    def __init__(self, max_workers: int, fn: Callable[[STTRequest], STTResult] | None = None) -> None:
        if fn is None:
            from .worker import transcribe_in_worker
            fn = transcribe_in_worker
        self._fn = fn                    # spawn で渡すので、モジュールのトップレベル関数であること
        self._workers = [_Worker() for _ in range(max_workers)]
        self._freed = asyncio.Event()    # ワーカーが空いた・作り直された（_start が待つ）
        self.recycle_count = 0           # 作り直した回数（release_models を含む。doctor・テスト用）

    async def transcribe(self, req: STTRequest, timeout_s: float) -> STTResult:
        worker: _Worker | None = None
        try:
            async with asyncio.timeout(timeout_s):      # 空きを待つ時間も含める
                worker, future = await self._start(req)
                return await asyncio.wrap_future(future)
        except asyncio.TimeoutError:
            if worker is not None:
                self._recycle(worker)
            raise                        # 呼び出し側（handle_transcribe）が JobTimeoutError にする
        except BrokenProcessPool as e:
            if worker is None or not self._recycle(worker):
                # release_models・shutdown が止めた。このジョブは原因ではない
                raise JobError("stt worker was stopped while this job was running") from e
            # ワーカーの突然死の大半はメモリ不足なので、1 段落として再試行する
            raise OOMError("stt worker process died (killed by the OS or crashed)") from e

    async def _start(self, req: STTRequest) -> tuple[_Worker, Future[STTResult]]:
        """空いているワーカーで推論を始める。無ければ空くまで待つ（ふつうは Runner の数と同じ本数なので待たない）。

        読み直しとメモリを増やさないよう、同じモデルを抱えたもの → 別のモデルを抱えたもの（読み直しで置き換わる）→ まだ使っていないものの順に選ぶ
        """
        while True:
            idle = [w for w in self._workers if not w.busy]
            if not idle:
                self._freed.clear()
                await self._freed.wait()
                continue
            worker = min(idle, key=lambda w: 0 if w.model == req.model_name else 1 if w.model is not None else 2)
            try:
                future = worker.pool.submit(self._fn, req)
            except BrokenProcessPool:
                self._recycle(worker)        # 待機中に落ちていた（OS のメモリ不足による kill など）。この要求のせいではないので、作り直して始める
                continue
            worker.busy = True
            worker.model = req.model_name    # 結果を待たずに記録する。推論が失敗しても、読み込んだモデルはワーカーに残る
            future.add_done_callback(partial(self._release_when_done, asyncio.get_running_loop(), worker))
            return worker, future

    def _release_when_done(self, loop: asyncio.AbstractEventLoop, worker: _Worker, _future: Future[STTResult]) -> None:
        """推論が実際に終わったときに、worker を空きにする。待つ側が取り消されても、ワーカーは走り続けるので空きにしない。プールの管理スレッドが呼ぶ。"""
        def free() -> None:
            worker.busy = False
            self._freed.set()
        try:
            loop.call_soon_threadsafe(free)
        except RuntimeError:
            pass                             # サーバーの終了でループが閉じた後に終わった。待っている要求は無い

    def _recycle(self, worker: _Worker) -> bool:
        """worker が現行なら止めて作り直し True。作り直し済みなら何もせず False。"""
        if worker not in self._workers:
            return False
        self._workers[self._workers.index(worker)] = _Worker()
        self._freed.set()
        self.recycle_count += 1
        _stop_pool(worker.pool)
        return True

    def resident_models(self) -> Collection[str]:
        """ワーカーが抱えている可能性のあるモデル。ワーカーは最後に使った 1 つをジョブの後も手放さない（FasterWhisperProvider）。"""
        return frozenset(w.model for w in self._workers if w.model is not None)

    def release_models(self) -> None:
        """ワーカーを止めてモデルのメモリを空ける。次の STT は新しいワーカーで読み直す。STT が走っていないときに呼ぶ（走っていれば巻き込む）。

        止めるのを待たない（呼び出し側はイベントループ）。メモリは、OS がプロセスを片付けたときに空く
        """
        for worker in list(self._workers):
            if worker.model is not None:
                self._recycle(worker)

    def shutdown(self) -> None:
        for worker in self._workers:
            _stop_pool(worker.pool)      # 推論の途中でもサーバーの終了を待たせない（未完了のジョブは次の起動で Sweeper が戻す）


def _stop_pool(pool: ProcessPoolExecutor) -> None:
    """ワーカープロセスを止めてからプールを閉じる。shutdown(cancel_futures=True) は実行中のタスクを止めない。

    Python 3.14 以降は公開 API の kill_workers()。それより前は公開 API がないので、非公開の `_processes`
    （pid → Process）を使う（§3。§23.8.2 のテストが実プロセスで確かめる）。
    """
    kill_workers = getattr(pool, "kill_workers", None)
    if kill_workers is not None:
        try:
            kill_workers()
        except Exception:  # noqa: BLE001 - 既に壊れている・閉じているプールは下の shutdown に任せる
            pass
    else:
        for p in list((getattr(pool, "_processes", None) or {}).values()):
            p.kill()
    pool.shutdown(wait=False, cancel_futures=True)
```

```python
# minutes_local/stt/worker.py
"""ProcessPool 側のエントリ。モデルをプロセス内でキャッシュし、OOM を OOMError に正規化する。DB を import しない。"""
from __future__ import annotations

from .faster_whisper_provider import FasterWhisperProvider
from .provider import STTRequest, STTResult

_provider: FasterWhisperProvider | None = None


def transcribe_in_worker(req: STTRequest) -> STTResult:
    global _provider
    if _provider is None:
        _provider = FasterWhisperProvider()
    return _provider.transcribe(req)
```

## 16.3 faster-whisper Provider

```python
# minutes_local/stt/faster_whisper_provider.py
"""faster-whisper の実 Provider。import はメソッド内で行い、extras 未導入環境でもモジュール自体は読み込める。"""
from __future__ import annotations

import gc
import time
from pathlib import Path
from typing import Any

from ..jobs.retry import ModelMissingError, OOMError, is_oom_message
from ..storage.model_lock import model_files_lock
from .provider import STTProvider, STTRequest, STTResult, STTSegment


class FasterWhisperProvider(STTProvider):
    def __init__(self) -> None:
        self._models: dict[tuple[str, str, str], Any] = {}

    def _load(self, req: STTRequest) -> tuple[Any, int]:
        key = (req.model_name, req.compute_type, req.device)
        if key in self._models:
            return self._models[key], 0
        # ワーカー 1 プロセスが持つモデルは 1 つ。OOM で 1 段落とした後に前のモデルを握ったままだと、
        # メモリが空かず小さいモデルもロードできない
        self._models.clear()
        gc.collect()
        model_dir = Path(req.models_dir) / "whisper" / req.model_name
        # 確かめてから読み終わるまで、モデルの取り直しの置き換え（models_dir.publish_whisper_model）を待たせる
        with model_files_lock(Path(req.models_dir), req.model_name, exclusive=False):
            if not (model_dir / "model.bin").exists():
                raise ModelMissingError(f"whisper model not installed: {req.model_name}")
            try:
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]
            except ImportError as e:
                raise ModelMissingError(f"faster-whisper not installed: {e}") from e
            started = time.monotonic()
            try:
                # device は選定（hw/tiers.py）が決めた値をそのまま使う。compute_type から推測しない
                model = WhisperModel(str(model_dir), device=req.device, compute_type=req.compute_type)
            except Exception as e:  # noqa: BLE001 - OOM とその他を分類する
                if is_oom_message(str(e)):
                    raise OOMError(str(e)) from e
                raise
            load_ms = int((time.monotonic() - started) * 1000)
        self._models[key] = model
        return model, load_ms

    def transcribe(self, req: STTRequest) -> STTResult:
        model, load_ms = self._load(req)
        import numpy as np  # type: ignore[import-not-found]
        audio = np.frombuffer(req.pcm, dtype=np.int16).astype(np.float32) / 32768.0
        kwargs: dict[str, Any] = {
            "language": req.language,
            "beam_size": req.beam_size,
            "vad_filter": False,                      # VAD は vad_chunk で済ませている
            "condition_on_previous_text": False,      # Chunk 独立性
            "word_timestamps": req.word_timestamps,
            "initial_prompt": req.initial_prompt,
        }
        words_available = req.word_timestamps
        try:
            segments_iter, info = model.transcribe(audio, **kwargs)
            segments = list(segments_iter)
        except Exception as e:  # noqa: BLE001
            if is_oom_message(str(e)):
                raise OOMError(str(e)) from e
            if req.word_timestamps:
                # アラインメント非対応モデル：word_timestamps なしで 1 回だけ再試行（§3）
                kwargs["word_timestamps"] = False
                words_available = False
                segments_iter, info = model.transcribe(audio, **kwargs)
                segments = list(segments_iter)
            else:
                raise
        out = tuple(
            STTSegment(float(s.start), float(s.end), s.text.strip(), float(s.avg_logprob), float(s.no_speech_prob))
            for s in segments
            if s.text and s.text.strip()
        )
        return STTResult(segments=out, language=getattr(info, "language", None), model_name=req.model_name,
                         model_load_ms=load_ms, words_available=words_available)
```

## 16.4 Overlap `stt/overlap.py`

基本設計 §10.3。前 Chunk 末尾 3 秒（`overlap_ms`）を連結し、結果のうち実際に付けた長さ（`prefix_ms`。前 Chunk が短ければその長さで、1 ms 未満の端数は付けない。前 Chunk が無い・前 Chunk の終わり（`end_offset_ms`）が今の Chunk の始まり（`start_offset_ms`）と一致しない・読めない・打ち切った・読み取りの枠が無かったときは 0）に完全に収まるセグメント（`end_ms <= prefix_ms`）を捨て、残りを `chunk_start_ms - prefix_ms` だけずらして絶対時刻に補正する。`prefix_ms` が 0 なら、捨てるのは長さ 0 で時刻 0 に終わるセグメントだけで、時刻もずらさない。

```python
# minutes_local/stt/overlap.py
"""Overlap 連結と時刻補正。純関数。"""
from __future__ import annotations

from dataclasses import dataclass

from .provider import STTSegment

BYTES_PER_MS = 32  # 16kHz × 2 bytes / 1000


@dataclass(frozen=True)
class AbsoluteSegment:
    start_ms: int
    end_ms: int
    text: str
    avg_logprob: float
    no_speech_prob: float


def build_input(prev_pcm: bytes | None, cur_pcm: bytes, overlap_ms: int) -> tuple[bytes, int]:
    """(STT 入力 PCM, 先頭に付いた Overlap の長さ ms)。前 Chunk が短ければあるだけ付ける。1ms 未満の端数は付けない（返す長さと付けた長さをそろえる）。"""
    if prev_pcm is None or overlap_ms <= 0:
        return cur_pcm, 0
    tail_bytes = min(len(prev_pcm), overlap_ms * BYTES_PER_MS)
    tail_bytes -= tail_bytes % BYTES_PER_MS
    return prev_pcm[len(prev_pcm) - tail_bytes:] + cur_pcm, tail_bytes // BYTES_PER_MS


def to_absolute(segments: tuple[STTSegment, ...] | list[STTSegment], chunk_start_ms: int,
                prefix_ms: int) -> list[AbsoluteSegment]:
    """prefix_ms に完全に収まるセグメントは捨て、残りを Session Clock 上の絶対 ms に変換する。"""
    out: list[AbsoluteSegment] = []
    for s in segments:
        start_ms = int(round(s.start_s * 1000))
        end_ms = int(round(s.end_s * 1000))
        if end_ms <= prefix_ms:
            continue  # 前 Chunk が担当済み（基本設計 §10.3）
        out.append(AbsoluteSegment(
            start_ms=chunk_start_ms - prefix_ms + start_ms,
            end_ms=chunk_start_ms - prefix_ms + end_ms,
            text=s.text, avg_logprob=s.avg_logprob, no_speech_prob=s.no_speech_prob,
        ))
    return out
```

## 16.5 confidence `stt/confidence.py`

```python
# minutes_local/stt/confidence.py
"""基本設計 §10.4：confidence = clamp(exp(avg_logprob)) × (1 − no_speech_prob)。相対指標であり保証値ではない。"""
from __future__ import annotations

import math


def confidence(avg_logprob: float, no_speech_prob: float) -> float:
    p = math.exp(avg_logprob) if avg_logprob <= 0 else 1.0
    p = min(1.0, max(0.0, p))
    return round(p * (1.0 - min(1.0, max(0.0, no_speech_prob))), 4)
```

---

# 17. VAD `vad/`

```python
# minutes_local/vad/provider.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VADResult:
    has_voice: bool
    voiced_ratio: float   # Chunk 内の音声区間の割合（server_vad_score）


class VADProvider(Protocol):
    def detect(self, pcm: bytes) -> VADResult: ...
```

```python
# minutes_local/vad/fake_provider.py
"""テスト用 VAD。10ms フレームの RMS がしきい値以上なら音声とみなす（決定的）。"""
from __future__ import annotations

import struct

from .provider import VADProvider, VADResult

FRAME_BYTES = 320  # 10ms @ 16kHz PCM16


class FakeVADProvider(VADProvider):
    def __init__(self, rms_threshold: float = 0.01, min_voiced_ms: int = 500) -> None:
        self.rms_threshold = rms_threshold
        self.min_voiced_ms = min_voiced_ms

    def detect(self, pcm: bytes) -> VADResult:
        frames = len(pcm) // FRAME_BYTES
        if frames == 0:
            return VADResult(False, 0.0)
        voiced = 0
        for i in range(frames):
            samples = struct.unpack_from("<160h", pcm, i * FRAME_BYTES)
            rms = (sum(s * s for s in samples) / 160) ** 0.5 / 32768.0
            if rms >= self.rms_threshold:
                voiced += 1
        ratio = voiced / frames
        return VADResult(voiced * 10 >= self.min_voiced_ms, round(ratio, 4))
```

```python
# minutes_local/vad/silero_provider.py
"""Silero VAD（ONNX）。基本設計 §13.1。CPU で実行し、モデル未配置なら呼び出し側が skipped 扱いにする。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .provider import VADProvider, VADResult

WINDOW = 512          # Silero v5 の 16kHz 窓
CONTEXT = 64
WINDOW_MS = WINDOW * 1000 / 16000


def voiced_windows(probs: list[float], threshold: float, min_speech_ms: int, last: float = 1.0) -> float:
    """threshold 以上が min_speech_ms 以上続いた区間の、窓の数の合計（基本設計 §13.1）。last は最後の窓のうち音声が占める割合（0 で埋めた分を除く）。

    区間が min_speech_ms に届いたら、届くまでの窓も含めて全部数える。届いた後の窓だけを数えると、512ms の発話が 320ms になり、
    min_voiced_ms（500ms）に届かず無音と判定される。届いたかは長さで比べる（窓の数で比べると、短い最後の窓を含む 240ms の区間が 256ms とみなされる）
    """
    runs = [0.0]        # 続いた区間ごとの長さ（窓の数）
    for i, p in enumerate(probs):
        if p >= threshold:
            runs[-1] += last if i == len(probs) - 1 else 1.0
        else:
            runs.append(0.0)
    return sum((r for r in runs if r * WINDOW_MS >= min_speech_ms), 0.0)


class SileroVADProvider(VADProvider):
    def __init__(self, model_path: Path, threshold: float = 0.5, min_speech_ms: int = 250, min_voiced_ms: int = 500) -> None:
        import onnxruntime as ort  # type: ignore[import-not-found]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        self._sess: Any = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.threshold = threshold
        self.min_speech_ms = min_speech_ms
        self.min_voiced_ms = min_voiced_ms

    def detect(self, pcm: bytes) -> VADResult:
        import numpy as np  # type: ignore[import-not-found]
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, CONTEXT), dtype=np.float32)
        sr = np.array(16000, dtype=np.int64)
        probs: list[float] = []
        for start in range(0, len(audio), WINDOW):
            frame = audio[start:start + WINDOW]
            frame = np.pad(frame, (0, WINDOW - len(frame)))[None, :]   # 最後の短い窓は 0 で埋める。捨てると、500ms の発話が 480ms になる
            x = np.concatenate([context, frame], axis=1)
            out, state = self._sess.run(None, {"input": x, "state": state, "sr": sr})
            context = frame[:, -CONTEXT:]
            probs.append(float(out[0][0]))
        voiced = voiced_windows(probs, self.threshold, self.min_speech_ms, last=(len(audio) % WINDOW or WINDOW) / WINDOW)   # 埋めた分は数えない
        ratio = voiced * WINDOW / len(audio) if probs else 0.0
        return VADResult(voiced * WINDOW_MS >= self.min_voiced_ms, round(ratio, 4))
```

音声区間の集計（`voiced_windows`）は基本設計 §13.1 のとおり、`min_speech_ms` 以上続いた区間の窓を先頭から全部数え、届いたかは長さで比べる。区間が届いた後の窓だけを数えると、512ms の発話が 320ms になり、`min_voiced_ms`（500ms）に届かず無音と判定されて文字起こしから落ちる。512 サンプルに満たない最後の音声は、0 で埋めてモデルに渡し、長さは実際の音声の分だけ数える（`last`）。捨てるとちょうど 500ms の発話が 480ms になり、埋めた分まで数えると 240ms の区間が 256ms とみなされる。集計は numpy・onnxruntime に依らない関数に分け、§23.8.2 で確かめる。

Silero の ONNX 入出力名（`input` / `state` / `sr`）と窓長はモデルのバージョンに依存する。上記は v5 系を前提としており、配置したモデルのバージョンを `doctor` で確認する（§3 の「断定しない」事項に追加）。

---

# 18. Transcript Merger `merge/`

## 18.1 正規化 `merge/normalize.py`

`normalize` は空白も落とす（`normalized_text` 列・包含の判定・期限の照合がこの形を前提にする）。語の境目が要る英語の類似度には、同じ変換で区切りの位置を残した `normalize_words` を使う。`segment_refs` は LLM に見せる短縮 ID（基本設計 §11.5）の対応で、transcript の行を書く側（§18.3 `format_for_llm`）と、LLM が返した ID を解決する側（§19.4 `SegmentIndex`）が共有する。

```python
# minutes_local/merge/normalize.py
"""基本設計 §11.2 の正規化（比較にのみ使い、表示は text を使う）と、§11.5 の短縮 ID。"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable

_PUNCT = re.compile(r"[。、，．,.!?！？「」()（）\[\]【】…・\s　]+")


def _hiragana_to_katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def normalize(text: str) -> str:
    s = unicodedata.normalize("NFKC", text)       # 全角英数 → 半角、半角カナ → 全角カナ
    s = _PUNCT.sub("", s)
    s = s.lower()
    return s


def normalize_words(text: str) -> tuple[str, ...]:
    """normalize と同じ変換で、落とす記号・空白の位置で区切った語の列（つなげると normalize(text) になる）。英語の類似度を単語単位で取るのに使う。"""
    return tuple(_PUNCT.sub(" ", unicodedata.normalize("NFKC", text)).lower().split())


SEGMENT_REF_LENGTHS = (8, 12)


def segment_refs(ids: Iterable[str]) -> dict[str, str]:
    """セグメントの完全 ID → LLM に見せる短縮 ID（基本設計 §11.5）。先頭 8 桁、他と衝突すれば 12 桁、それでも衝突すれば完全 ID のまま。

    transcript の行（merger.format_for_llm）と、LLM が返した ID の解決（llm/validate.py の SegmentIndex）の両方がこの対応を使う。
    別々に作ると、行に出した ID が解決できない・別の行に解決する。
    """
    unique = tuple(dict.fromkeys(ids))
    counts = {n: Counter(i[:n] for i in unique) for n in SEGMENT_REF_LENGTHS}
    return {i: next((i[:n] for n in SEGMENT_REF_LENGTHS if counts[n][i[:n]] == 1), i) for i in unique}


def is_mostly_latin(s: str) -> bool:
    """英語判定（Levenshtein を単語単位で取るかの切り替え）。"""
    if not s:
        return False
    latin = sum(1 for c in s if c.isascii() and c.isalpha())
    return latin / len(s) > 0.6
```

## 18.2 重複判定 `merge/dedupe.py`

`similarity` は `Candidate` を受け取り、日本語は `norm`（空白なし）の文字単位、英語は `words` の単語単位で比べる。`norm` を空白で分けると英語の全文が 1 語になり、1 語違うだけの重複も類似度 0 で両方残る。`words` に既定値は付けない（渡し忘れを 1 語扱いで通さない）。

```python
# minutes_local/merge/dedupe.py
"""基本設計 §11.3 の判定。純関数。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .normalize import is_mostly_latin

Decision = Literal["keep_both", "keep_a", "keep_b"]


@dataclass(frozen=True)
class Candidate:
    id: str
    chunk_id: str
    start_ms: int
    end_ms: int
    norm: str                   # normalize の結果（空白なし）。包含の判定と日本語の類似度に使う
    words: tuple[str, ...]      # normalize_words の結果。英語の類似度に使う（norm には語の境目が残っていない）
    confidence: float
    sequence_no: int = 0        # Chunk の連番。確信度が同点のとき、先行 Chunk を残すのに使う


def levenshtein(a: list[str] | str, b: list[str] | str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similarity(a: Candidate, b: Candidate) -> float:
    """基本設計 §11.3。日本語は文字単位、英語は単語単位。正規化後が空なら 0.0（＝別発話扱い）を返す。

    空同士を 1.0（完全一致）にすると、記号やフィラーだけの発話が必ず重複判定され、
    片方が削除される。取りこぼしより二重残しを選ぶ方針（§11.3）にも反する。
    ここで 0.0 を返すことで max(len_a, len_b) == 0 での除算も起きない。
    """
    if not a.norm or not b.norm:
        return 0.0
    if is_mostly_latin(a.norm) and is_mostly_latin(b.norm):
        ua, ub = list(a.words), list(b.words)
    else:
        ua, ub = list(a.norm), list(b.norm)
    denom = max(len(ua), len(ub))
    if denom == 0:
        return 0.0
    return 1.0 - levenshtein(ua, ub) / denom


def time_overlap_ratio(a: Candidate, b: Candidate) -> float:
    overlap = min(a.end_ms, b.end_ms) - max(a.start_ms, b.start_ms)
    shortest = min(a.end_ms - a.start_ms, b.end_ms - b.start_ms)
    if shortest <= 0:
        return 0.0
    return max(0.0, overlap / shortest)


def containment(norm_a: str, norm_b: str, min_ratio: float, max_ratio: float) -> Literal["a_in_b", "b_in_a", None]:
    if not norm_a or not norm_b:
        return None
    if norm_a in norm_b and min_ratio <= len(norm_a) / len(norm_b) <= max_ratio:
        return "a_in_b"
    if norm_b in norm_a and min_ratio <= len(norm_b) / len(norm_a) <= max_ratio:
        return "b_in_a"
    return None


def decide_pair(a: Candidate, b: Candidate, *, overlap_ratio: float, text_similarity: float,
                containment_min: float, containment_max: float) -> Decision:
    """a は先に始まる側。先行 Chunk とは限らない（境界の時刻は揺れ、後の Chunk の行が先に始まることがある）ので、同点は連番で決める。"""
    if a.chunk_id == b.chunk_id:
        return "keep_both"
    if time_overlap_ratio(a, b) < overlap_ratio:
        return "keep_both"
    c = containment(a.norm, b.norm, containment_min, containment_max)
    if c == "a_in_b":
        return "keep_b"   # 部分重複：長い方を残す
    if c == "b_in_a":
        return "keep_a"
    if similarity(a, b) < text_similarity:
        return "keep_both"  # 別発話とみなす（取りこぼしより二重残しを選ぶ）
    if b.confidence != a.confidence:
        return "keep_b" if b.confidence > a.confidence else "keep_a"
    return "keep_b" if b.sequence_no < a.sequence_no else "keep_a"          # 同点は先行 Chunk 側
```

## 18.3 Merger 本体 `merge/merger.py`

```python
# minutes_local/merge/merger.py
"""同一 source 内の隣接 Chunk 境界で重複を解決し、merged_version を更新する。決定的・冪等。基本設計 §11。"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass

from ..config import Thresholds
from ..db import repo
from ..db.models import AudioChunk, Segment
from .dedupe import Candidate, Decision, decide_pair
from .normalize import normalize, normalize_words, segment_refs


@dataclass(frozen=True)
class MergeReport:
    transcript_version: int
    kept: int
    dropped: int


def _candidates(segments: list[Segment], chunks: Mapping[str, AudioChunk]) -> list[Candidate]:
    return [
        Candidate(s.id, s.chunk_id, s.start_ms, s.end_ms, s.normalized_text or normalize(s.text), normalize_words(s.text), s.confidence or 0.0,
                  chunks[s.chunk_id].sequence_no if s.chunk_id in chunks else 0)
        for s in segments
    ]


def _near_shared_boundary(a: Candidate, b: Candidate, chunks: Mapping[str, AudioChunk], window_ms: int) -> bool:
    """2 つの行が、続いた Chunk の境界の前後 window_ms に両方とも掛かるか（基本設計 §11.3）。

    同じ音声が 2 度文字起こしされるのは、Overlap を付けた境界だけ。付けるのは、連番が隣り合い、前の Chunk の終わりが次の Chunk の始まりと
    一致するとき（jobs/handlers.py handle_transcribe）。それ以外の行は、時刻と文面が重なっても別の発話
    """
    first, second = sorted((chunks[a.chunk_id], chunks[b.chunk_id]), key=lambda c: c.sequence_no)
    if second.sequence_no - first.sequence_no != 1 or first.end_offset_ms != second.start_offset_ms:
        return False
    boundary = second.start_offset_ms
    return all(s.start_ms <= boundary + window_ms and s.end_ms >= boundary - window_ms for s in (a, b))


def resolve_source(segments: list[Segment], th: Thresholds, chunks: Mapping[str, AudioChunk] | None = None) -> dict[str, str]:
    """1 source 分。戻り値は segment_id → merge_reason（'kept' または 'dup_of:<id>'）。
    chunks は chunk_id → Chunk。重複とみなすのを続いた Chunk の境界の近くだけにするのと、確信度が同点のとき先行 Chunk を残すのに使う
    （渡さなければ、どの Chunk の間も比べ、先に始まる側を残す）。"""
    cands = sorted(_candidates(segments, chunks or {}), key=lambda c: (c.start_ms, c.end_ms, c.id))
    reason: dict[str, str] = {c.id: "kept" for c in cands}
    dropped: list[tuple[Candidate, Candidate]] = []      # 外した順の（外した行, 代わりに残した行）

    def decide(a: Candidate, b: Candidate) -> Decision:
        if chunks is not None and not _near_shared_boundary(a, b, chunks, th.merge_window_ms):
            return "keep_both"
        return decide_pair(a, b, overlap_ratio=th.merge_time_overlap_ratio, text_similarity=th.merge_text_similarity,
                           containment_min=th.merge_containment_min_ratio, containment_max=th.merge_containment_max_ratio)

    for i, a in enumerate(cands):
        if reason[a.id] != "kept":
            continue
        for j in range(i + 1, len(cands)):      # 残りを複製しない（書き込みトランザクションの中で走る。窓の外に出たら抜ける）
            b = cands[j]
            if b.start_ms > a.end_ms + th.merge_window_ms:
                break
            if reason[b.id] != "kept":
                continue
            d = decide(a, b)
            if d == "keep_a":
                reason[b.id] = f"dup_of:{a.id}"
                dropped.append((b, a))
            elif d == "keep_b":
                reason[a.id] = f"dup_of:{b.id}"
                dropped.append((a, b))
                break
    # 代わりに残した行が、後で別の行に置き換わっていれば、外した行を見直す。置き換えた行の重複とは限らない（同じ Chunk の別の発話など）ので、
    # 外したままにすると、その発話がどの行にも残らない。残っている行のどれかの重複なら外したまま（指す先だけを変える）、どれとも重複しなければ残す。
    # 後に外した行から見る（代わりの行が見直しで戻れば、その重複は外したままでよい）。残した行はもう外さないので、1 回で終わる
    for lost, winner in reversed(dropped):
        if reason[winner.id] == "kept":
            continue
        cover = next((k for k in cands if reason[k.id] == "kept" and decide(lost, k) != "keep_both"), None)
        reason[lost.id] = "kept" if cover is None else f"dup_of:{cover.id}"
    return reason


def run_merge(conn: sqlite3.Connection, meeting_id: str, th: Thresholds) -> MergeReport:
    meeting = repo.get_meeting(conn, meeting_id)
    if meeting is None:
        raise ValueError(f"meeting not found: {meeting_id}")
    new_version = meeting.transcript_version + 1
    # 撮り直した Chunk の結果を入れ替える。版を上げるのと同じトランザクションなので、失敗すれば公開中の版が残る（§12 handle_transcribe）
    repo.promote_replacements(conn, meeting_id)
    all_segments = repo.list_segments(conn, meeting_id)
    chunks = {c.id: c for c in repo.list_chunks(conn, meeting_id)}
    kept = dropped = 0
    for source in ("mic", "system"):
        segs = [s for s in all_segments if s.source == source]
        for s in segs:
            if s.normalized_text is None:
                conn.execute("UPDATE transcript_segments SET normalized_text = ? WHERE id = ?", (normalize(s.text), s.id))
        reasons = resolve_source(segs, th, chunks)
        for sid, r in reasons.items():
            if r == "kept":
                repo.set_merge_result(conn, sid, new_version, "kept")
                kept += 1
            else:
                repo.set_merge_result(conn, sid, None, r)
                dropped += 1
    repo.update_meeting(conn, meeting_id, transcript_version=new_version)
    return MergeReport(new_version, kept, dropped)


@dataclass(frozen=True)
class TranscriptLine:
    segment_id: str
    source: str
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class Gap:
    source: str
    start_ms: int
    end_ms: int


def render_lines(conn: sqlite3.Connection, meeting_id: str, version: int) -> tuple[list[TranscriptLine], list[Gap]]:
    """確定 transcript を時系列に並べ、stt_status='failed' の Chunk を gap として返す。

    STT の再実行で失敗し、前の行を残した Chunk（§12 request_rerun_stt）は gap にしない。行の有無は版を問わずに見る
    （merge で重複として外れた行だけの Chunk も、文字起こしはできている）。数えるのは merge を通った行（merge_reason が付く）だけ。
    merge を通っていない行はどの版にも載らないので、数えると STT に失敗した Chunk の gap を隠す（Phase 3 の Live の行）。
    """
    segs = repo.list_segments(conn, meeting_id, merged_version=version)
    lines = [TranscriptLine(s.id, s.source, s.start_ms, s.end_ms, s.text) for s in segs]
    with_rows = {s.chunk_id for s in repo.list_segments(conn, meeting_id) if s.merge_reason is not None}
    gaps = [Gap(c.source, c.start_offset_ms, c.end_offset_ms)
            for c in repo.list_chunks(conn, meeting_id) if c.stt_status == "failed" and c.id not in with_rows]
    return lines, gaps


def format_for_llm(lines: list[TranscriptLine], gaps: list[Gap]) -> str:
    """基本設計 §11.5 の行形式。gap は失敗区間として明示する（v4.0 §98）。"""
    refs = segment_refs(ln.segment_id for ln in lines)
    rows: list[tuple[int, str]] = []
    for ln in lines:
        rows.append((ln.start_ms, f"[{_mmss(ln.start_ms)}] [{ln.source}] [seg:{refs[ln.segment_id]}] {ln.text}"))
    for g in gaps:
        rows.append((g.start_ms, f"[{_mmss(g.start_ms)}] [{g.source}] [seg:—] （この区間は文字起こしに失敗しました）"))
    rows.sort(key=lambda r: r[0])
    return "\n".join(r[1] for r in rows)


def _mmss(ms: int) -> str:
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"
```

---

# 19. 要約 `llm/`

## 19.1 Provider 抽象・Fake・Ollama

```python
# minutes_local/llm/provider.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMRequest:
    model: str
    system: str
    user: str
    json_schema: dict[str, Any]
    temperature: float
    num_ctx: int


@dataclass(frozen=True)
class LLMResponse:
    content: str          # JSON 文字列（検証前）
    model: str
    duration_ms: int


class SummaryProvider(Protocol):
    async def generate(self, req: LLMRequest) -> LLMResponse: ...

    async def list_models(self) -> list[str] | None:
        """使えるモデル名の一覧。Provider に届かなければ None、届くがモデルがなければ []（区別して表示・分類する）。"""
        ...
```

```python
# minutes_local/llm/fake_provider.py
"""テスト用 LLM。応答を順に返す。文字列または呼び出し可能で指定する。"""
from __future__ import annotations

from collections.abc import Callable

from .provider import LLMRequest, LLMResponse, SummaryProvider

Responder = str | Callable[[LLMRequest], str] | BaseException


class FakeSummaryProvider(SummaryProvider):
    def __init__(self, responses: list[Responder]) -> None:
        self._responses = list(responses)
        self.requests: list[LLMRequest] = []
        self.models: list[str] | None = ["fake-llm"]   # None = 届かない（Ollama 未起動）、[] = モデルなし

    async def list_models(self) -> list[str] | None:
        return None if self.models is None else list(self.models)

    async def generate(self, req: LLMRequest) -> LLMResponse:
        self.requests.append(req)
        if not self._responses:
            raise AssertionError("FakeSummaryProvider: no more responses")
        r = self._responses.pop(0)
        if isinstance(r, BaseException):
            raise r
        content = r(req) if callable(r) else r
        return LLMResponse(content=content, model=req.model, duration_ms=1)
```

```python
# minutes_local/llm/ollama_provider.py
"""Ollama /api/chat。httpx を使う 2 モジュールのうちの 1 つ。接続先は allowlist で 127.0.0.1 に限定。基本設計 §12.2。"""
from __future__ import annotations

import asyncio
import json
import time
from urllib.parse import urlparse

import httpx

from ..jobs.retry import JobTimeoutError, ModelMissingError, OOMError, ProviderUnreachableError
from .provider import LLMRequest, LLMResponse, SummaryProvider

ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# モデルの一覧（/api/tags）の期限。接続から応答の全体まで（要約の開始と設定画面が待つ）
INVENTORY_TIMEOUT_S = 2.0


def assert_local(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in ALLOWED_HOSTS:
        raise ProviderUnreachableError(f"ollama host not allowed: {host}")


class OllamaProvider(SummaryProvider):
    """接続先は 127.0.0.1 だけ（assert_local）。要求には transcript が載るので、環境変数・OS のプロキシも使わない（trust_env=False）。
    httpx の既定（trust_env=True）では、ループバックを除外していないプロキシの設定があると、URL が 127.0.0.1 でもプロキシへ送る。"""

    def __init__(self, base_url: str, connect_timeout_s: float, read_timeout_s: float,
                 keep_alive: str = "5m", supports_schema_format: bool = True) -> None:
        assert_local(base_url)
        self.base_url = base_url.rstrip("/")
        self.keep_alive = keep_alive
        self.supports_schema_format = supports_schema_format
        self._timeout = httpx.Timeout(connect=connect_timeout_s, read=read_timeout_s, write=30.0, pool=10.0)

    async def list_models(self) -> list[str] | None:
        """/api/tags のモデル名。届かない・期限内に終わらない・応答が壊れていれば None（[] は「届くがモデルがない」）。"""
        try:
            # httpx の期限は 1 回の読み取りごとなので、少しずつ届く応答は切れない。全体は asyncio.timeout で切る
            async with asyncio.timeout(INVENTORY_TIMEOUT_S), httpx.AsyncClient(timeout=httpx.Timeout(INVENTORY_TIMEOUT_S), trust_env=False) as c:
                r = await c.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                models = r.json().get("models")
                if not isinstance(models, list):
                    return None     # 一覧の形でない。空の一覧にすると「届くがモデルがない」になり、待たずに MODEL_MISSING と案内する
                return [m["name"] for m in models if isinstance(m, dict) and isinstance(m.get("name"), str)]
        except (httpx.HTTPError, TimeoutError, ValueError, AttributeError, TypeError, RecursionError):   # RecursionError は深すぎる入れ子の JSON
            return None

    async def generate(self, req: LLMRequest) -> LLMResponse:
        body = {
            "model": req.model,
            "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}],
            "format": req.json_schema if self.supports_schema_format else "json",
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {"temperature": req.temperature, "num_ctx": req.num_ctx},
        }
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as c:
                r = await c.post(f"{self.base_url}/api/chat", json=body)
        except httpx.TimeoutException as e:
            raise JobTimeoutError(f"ollama timeout: {e}") from e
        except httpx.HTTPError as e:
            raise ProviderUnreachableError(f"ollama unreachable: {e}") from e
        if r.status_code >= 500:
            text = r.text.lower()
            if "memory" in text or "oom" in text:
                raise OOMError(f"ollama {r.status_code}: {r.text[:200]}")
            raise ProviderUnreachableError(f"ollama {r.status_code}: {r.text[:200]}")
        if r.status_code == 404:
            # モデルが消された・名前が変わった。届いてはいるので「未到達」にしない（次の実行で選び直す）
            raise ModelMissingError(f"ollama model not found: {req.model}")
        if r.status_code >= 400:
            raise ProviderUnreachableError(f"ollama {r.status_code}: {r.text[:200]}")
        try:
            content = r.json()["message"]["content"]
        except (ValueError, KeyError, TypeError, RecursionError) as e:      # TypeError は形の違う JSON（"message" が null・本文が配列など）、RecursionError は深すぎる入れ子
            raise ProviderUnreachableError(f"ollama malformed response: {e}") from e
        return LLMResponse(content=content if isinstance(content, str) else json.dumps(content),
                           model=req.model, duration_ms=int((time.monotonic() - started) * 1000))
```

`OllamaProvider` は `httpx` の `trust_env` を切る。既定では環境変数と OS（macOS のネットワーク設定・Windows のレジストリ）のプロキシを使うので、ループバックを除外していないプロキシの設定があると、URL が `127.0.0.1` でも transcript を載せた要求がプロキシへ届く（Ollama に届かず再試行になっても、送信は済んでいる）。`assert_local` は URL のホスト名しか見ない。モデルの取得（§10.2）は会議データを載せないので、プロキシの設定に従う。形の違う応答（`message` が `null`・本文が配列など）は、項目の欠けた応答と同じく `ProviderUnreachableError` にして待つ。`TypeError` のまま上げると `INTERNAL` になり、回数切れで要約が `failed` になる。

## 19.2 出力スキーマ `llm/schema.py`

基本設計 §12.4 の TypeScript 型と 1 対 1。

```python
# minutes_local/llm/schema.py
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SummaryTopic(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    description: str
    sourceSegmentIds: list[str] = Field(default_factory=list)


class EvidenceSpan(BaseModel):
    """quote が引用元セグメント本文のどこにあるかを示す半開区間 [start, end)（v4.0 §66.1）。"""
    model_config = ConfigDict(extra="ignore")
    segmentId: str
    start: int
    end: int


class SummaryDecision(BaseModel):
    """決定事項は主張単位。sourceSegmentIds だけでは「実在するIDを引きながら
    そのセグメントが述べていない決定」を止められないため、逐語引用と位置を必須にする（v4.0 §66.1）。"""
    model_config = ConfigDict(extra="ignore")
    text: str
    sourceSegmentIds: list[str] = Field(default_factory=list)
    quote: str
    evidenceSpan: EvidenceSpan


class SummaryActionItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    task: str
    assignee: str | None = None
    deadline: str | None = None
    sourceSegmentIds: list[str] = Field(default_factory=list)
    quote: str
    evidenceSpan: EvidenceSpan


class MeetingSummaryDraft(BaseModel):
    """LLM が生成する形。format に渡す JSON Schema はここから生成する。"""
    model_config = ConfigDict(extra="ignore")
    summary: str
    topics: list[SummaryTopic] = Field(default_factory=list)
    decisions: list[SummaryDecision] = Field(default_factory=list)
    actionItems: list[SummaryActionItem] = Field(default_factory=list)


RejectionReason = Literal[
    "SEGMENT_ID_NOT_FOUND", "SEGMENT_ID_EMPTY", "ASSIGNEE_NOT_IN_TRANSCRIPT", "DEADLINE_NOT_IN_TRANSCRIPT", "DUPLICATE",
    # v4.0 §66.2 段階2
    "QUOTE_NOT_VERBATIM",        # quote が引用元セグメント本文に逐語で存在しない
    "EVIDENCE_SPAN_MISMATCH",    # evidenceSpan が quote の位置と一致しない／引用元IDを指していない
    "CLAIM_NOT_SUPPORTED",       # claim（決定内容・タスク）が quote に裏付けられていない
]


class RejectedItem(BaseModel):
    kind: Literal["topic", "decision", "actionItem"]
    item: dict[str, Any]
    reasons: list[RejectionReason]


class MeetingSummary(MeetingSummaryDraft):
    rejected: list[RejectedItem] = Field(default_factory=list)
    modelName: str
    promptVersion: str
    transcriptVersion: int
    generatedAt: int
    modelCaveats: list[str] = Field(default_factory=list)


class SummaryValidationReport(BaseModel):
    schemaValid: bool
    schemaRetries: int
    mapWindows: int
    totalItems: int
    rejectedItems: int
    unresolvedSegmentIds: list[str] = Field(default_factory=list)


def draft_json_schema() -> dict[str, Any]:
    """quote / evidenceSpan は必須フィールドなので、生成される JSON Schema の
    required にも入る。LLM への指示（§19.3）と検証（§19.4）が同じ定義を出所とする。"""
    return MeetingSummaryDraft.model_json_schema()
```

## 19.3 プロンプト `llm/prompts.py`

```python
# minutes_local/llm/prompts.py
"""prompt_version ごとのテンプレート。v1。"""
from __future__ import annotations

PROMPT_VERSION = "v1"

SYSTEM_JA = (
    "あなたは会議の文字起こしから議事録を作成するアシスタントです。"
    "出力は必ず指定された JSON スキーマに従ってください。"
    "文字起こしに書かれていない決定事項・担当者・期限を作ってはいけません。"
    "各項目の sourceSegmentIds には、根拠となる行の [seg:XXXXXXXX] の XXXXXXXX を必ず 1 つ以上入れてください。"
    "話者名を推測してはいけません。担当者は文字起こしに名前が明示されている場合のみ記入し、なければ null にしてください。"
)

SYSTEM_EN = (
    "You create meeting minutes from a transcript. Output must follow the given JSON schema. "
    "Never invent decisions, assignees, or deadlines that are not in the transcript. "
    "Every item must cite at least one [seg:XXXXXXXX] id in sourceSegmentIds. "
    "Do not guess speaker names; set assignee to null unless the name appears explicitly."
)


def system_prompt(language: str) -> str:
    return SYSTEM_EN if language == "en" else SYSTEM_JA


def map_prompt(transcript_text: str, window_index: int, window_total: int) -> str:
    head = "" if window_total == 1 else f"（これは会議の {window_index + 1}/{window_total} 番目の区間です）\n"
    return f"{head}以下の文字起こしから議事録 JSON を作成してください。\n\n{transcript_text}"


def reduce_prompt(partials_json: list[str]) -> str:
    joined = "\n\n".join(f"--- 区間 {i + 1} ---\n{p}" for i, p in enumerate(partials_json))
    return (
        "以下は同じ会議を区間ごとに要約した JSON です。重複を統合し、会議全体の議事録 JSON を 1 つ作成してください。"
        "sourceSegmentIds・quote・evidenceSpan は、元の値を一字も変えずにそのまま引き継いでください。\n\n" + joined
    )
```

## 19.4 検証 `llm/validate.py`

基本設計 §12.5 の 7 段。段 1〜2 は `SchemaValidationError`（1 回だけ再生成。受け持つのは §19.5 `_generate_with_retry` だけで、ジョブは再試行しない。§11）、段 3〜6 は該当項目を `rejected` へ、段 7 は `BusinessValidationError`。段 1 は、読み取りの上限（整数の桁数・入れ子の深さ）を超えた出力も壊れた JSON と同じに扱う（上限は外さない）。段 2 の失敗の文言には、場所と理由だけを書き、LLM の出力は載せない（ジョブの `last_error` に残るため）。段 3 の ID は、完全 ID か、transcript の行に出した短縮 ID（§18.1 `segment_refs`）とちょうど一致するものだけを解決する（切り詰めて合わせると、実在しない ID が別の行の引用になる）。段 6 の重複は、採用した項目とだけ比べる（落ちた項目を基準にすると、同じ内容の後の正しい項目まで落ちる）。

```python
# minutes_local/llm/validate.py
from __future__ import annotations

import itertools
import json
import re
import unicodedata
from typing import Any

from pydantic import ValidationError

from ..jobs.retry import BusinessValidationError, SchemaValidationError
from ..merge.normalize import normalize, segment_refs
from .schema import EvidenceSpan, MeetingSummaryDraft, RejectedItem, RejectionReason, SummaryActionItem, SummaryDecision, SummaryTopic

# 期限らしい表現（日本語・英語）。網羅性は基本設計 §28 の持ち越し事項。
# 選択（|）は左の候補から試して最初に当たったものを採る（最長一致ではない）。複合形（「来月末」）は、その一部（「来月」）より前に置く。
# 置かないと「来月末」が「来月」と切り出され、quote の「来月上旬」が deadline の「来月末」を裏付けてしまう（_deadline_supported）。
# 「再来月」「再来週」も、組（「再来月末」「再来週末」）と単独の両方を持つ。無いと「再」の位置で何も当たらず、次の「来」の位置で
# 「来月末」が切り出され、quote の「再来月末」が deadline の「来月末」を裏付けてしまう（「再来週末」は「再来週」に縮む）。
# 月・週と時期（末・初旬・上旬・中旬・下旬、月の「第N週」）の組は 1 つの表現として切り出す。別々に切り出すと、quote の別の日付の部品
# （「今月上旬に確認し、来月下旬に提出」の「来月」と「上旬」）を寄せ集めて deadline の「来月上旬」を裏付けてしまう。
# 組にした表現は、その部品だけの deadline（「上旬」）も裏付けない（どの月の上旬かを quote から言えないため。基本設計 §12.5 段 5）。
# 組の間には「の」を挟んでよい（「来月の末」「来週の末」「今月の上旬」。_hint_key が落とすので「来月末」と同じ表現になる）。
# 挟めないと「来月の末」が「来月」だけに縮み、quote の「来月に提出」が deadline の「来月の末」を裏付けてしまう。
# 年の付いた日付（「2026年11月20日」「26年11月20日」「2026/11/20」「26/11/20」）も年まで 1 つの表現にする。月日だけを切り出すと、quote の 2026 年が deadline の
# 2027 年の同じ月日を裏付けてしまう（「2026/11/20」は「26/11」と切り出され、同じ年月の別の日も通る。2 桁の年の「26/11/20」も
# 年まで切り出さないと「26/11」に縮み、「26/11/21」と同じ表現になる）。年が後ろの「11/20/2026」も年まで切り出す。スラッシュの日付は
# 後ろに数字が続く位置で止めない（止めると「11/20/2026」が「11/20/20」に縮み、「11/20/2027」と同じ表現になる）。元号の付いた年（「令和8年」「令和元年」）は
# 元号まで含める。数字の年だけを切り出すと、令和 8 年と平成 8 年の同じ月日が同じ表現になる（「元年」は数字でないので、月日だけになる）。
# 年と月日の間には「の」を挟んでよい（「2026年の11月20日」「令和8年の11月20日」）。挟めないと月日だけに縮み、年の違う同じ月日を裏付けてしまう。
# 相対の年（「再来年」「来年」「今年」「去年」。「の」は挟んでよい）も月日と 1 つの表現にする。月日だけを切り出すと、quote の
# 「再来年11月20日」が deadline の「来年11月20日」を裏付けてしまう。「再来年」は「来年」より前に置く（「再来月」と同じ理由）。
# 年の無い月日の deadline は、年の付いた quote では裏付けない（どの年かを deadline から言えない。組にした表現と同じ扱い）。
# 年度（「来年度11月20日」「2027年度の11月20日」）も「度」まで含めて 1 つの表現にする。「度」で切れると「来年度」と「11月20日」に分かれ、quote の
# 「来年度に確認し、11月20日に提出」の別の句の年度と月日を寄せ集めて裏付けてしまう。「度」の有無は別の表現として比べる（来年度の 2 月は、来年の
# 2 月ではない）。相対の年・年度の後ろのスラッシュの月日（「来年11/20」「来年度11/20」）も同じ。スラッシュが続くもの（「今年、26/11/20」）は
# 年から始まる日付なので組にしない（組にすると「今年26/11」に縮む）。
# 週と曜日の組（「来週金曜」「来週の金曜」「next week friday」「friday next week」）も 1 つの表現にする。別々に切り出すと、quote の
# 「今週金曜」の「金曜」と別の「来週」を寄せ集めて deadline の「来週金曜」を裏付けてしまう。
# 曜日の後に付く時刻（「来週金曜9時」「月曜日の17時」）も曜日と 1 つの表現にする（日付と時刻と同じ）。別々に切り出すと、quote の
# 「来週金曜9時、月曜17時」の別の句の曜日と時刻を寄せ集めて deadline の「来週金曜17時」を裏付けてしまう。「金曜日」の「日」は
# 挟んでよく、_hint_key が「金曜」にそろえる（「日」で切れると時刻が曜日から離れる）。
# 相対の月と日（「来月20日」「再来月の5日」）も 1 つの表現にする。月だけを切り出すと「20日」はどの候補にも当たらずに落ち、quote の
# 「来月21日」が deadline の「来月20日」を裏付けてしまう。日の付いた quote は日の無い「来月」を裏付けない（年の無い月日と同じ扱い）。
# 英語の「next friday」「this friday」「last friday」も 1 つの表現にする。曜日だけを切り出すと、quote の「this friday」が deadline の「next friday」を、
# quote の「friday」が deadline の「last friday」（前の週の金曜）を裏付けてしまう（週の修飾が落ちる）。「next friday」と「friday next week」は言い方が違うので別の表現として比べる（通さない側に倒す）
# 照合する文字列は normalize 済みで空白が無い（「next week」は「nextweek」）。英語の週と曜日の組は空白を任意にする。空白を必須にすると
# 組が切り出されず、「next week friday」が「friday」だけに縮んで「this week friday」に通る。
# 組でない「next week」「this week」「end of」は空白付きのまま（normalize 済みの文字列には当たらない）にし、文字列そのものが quote に
# 現れることを求める（期限の表現を含まない deadline と同じ扱い）。部品として切り出すと、「end of month」が「end of the week」の
# 「end of」に、「next weekend」が「next week」に通り、別々の句の部品を寄せ集めて「end of next week」も通る。
# 「day after tomorrow」も 1 つの表現にする（「明後日」と同じ）。「tomorrow」だけを切り出すと、quote の「the day after tomorrow」が
# deadline の「tomorrow」を裏付けてしまう。findall は左から切り出すので、「day」の位置で長い方が当たり、中の「tomorrow」は残らない。
# 「today」「yesterday」「day before yesterday」も同じく 1 つの表現にする。切り出さないと「today 5pm」が「5pm」だけに縮み、quote の
# 「yesterday at 5pm」が裏付けてしまう
_WEEKDAYS_JA = "月曜|火曜|水曜|木曜|金曜|土曜|日曜"
# 時刻（「午後5時」「17時30分」「5時半」「17:00」）。日付の後に付けば日付と 1 つの表現にする（「の」は挟んでよい。_hint_key が落とす）。
# 日付だけを切り出すと、quote の「11月20日午前9時」が deadline の「11月20日午後5時」を裏付けてしまう（時刻が落ちる）。
# 前の「午前」「午後」（「の」は挟んでよい）は、「5時」にも「5:30」にも含める。外すと、「午前5:30」が「午後5:30」を裏付けてしまう。
# 時刻だけの表現も切り出す（「午後5時」は「午前9時」と別の表現）。「2時間」の「2時」は時刻ではないので当てない
_TIME = r"(?:(?:(?:午前|午後)の?)?(?:\d{1,2}時(?!間)(?:\d{1,2}分|半)?|\d{1,2}:\d{2}))"
# 英語の時刻（「5pm」「9 am」「5:30pm」）。日付・英語の曜日（「next friday 5pm」「tomorrow at 9am」）の後に付けば 1 つの表現にする
# （「at」は挟んでよい。_hint_key が落とす）。別々に切り出すと、quote の「next Friday 9am」が deadline の「next Friday 5pm」を裏付け、
# 別の句の曜日と時刻（「next Friday 9am and Monday 5pm」）を寄せ集めても通ってしまう。_TIME より前に試す（「5:30pm」を「5:30」と
# 切り出して am / pm を落とさない）。12 時間制と 24 時間制（「5pm」と「17:00」）は換算せず、別の表現として比べる（通さない側に倒す）。
# 時刻が前に来る言い方（「5pm next friday」）は時刻と曜日を別々に切り出すので、「next friday 5pm」とは別の表現になる（通さない側）
_TIME_EN = r"\d{1,2}(?::\d{2})? ?(?:am|pm)"
# 日本語の時間帯（「来週金曜午後」の「午後」）。時刻（_TIME）の付かない「午前」「午後」だけで、日付・曜日などの後ろに付くとき
# （_TIME_SUFFIX）に限って 1 つの表現に含める。落とすと、quote の「来週金曜午前」が deadline の「来週金曜午後」を裏付けてしまう
# （英語の時間帯「friday afternoon」を落とさないのと同じ。_EN_UNPAIRED_QUALIFIER）。「午前中」は「午前」まで取る（「中」は期限を変えない）。
# 時間帯だけの表現（日付の付かない「午後」）は切り出さない（何日の午後かを quote から言えない。deadline の「午後」は句として比べる）。
# 「朝」「昼」「夕方」「夜」は含めない。「朝会」「昼休み」「今夜」のように語の中に現れ、時間帯として切り出すと誤って当たる
_TIME_OF_DAY_JA = r"(?:午前|午後)"
# 日付・曜日の後ろに付く時刻と時間帯（「の」は挟んでよい）。日付（「11月20日」「来月20日」）と曜日（「来週金曜」「月曜日」）で共有する。
# 時間帯は時刻の後に試す（「午後5時」は時刻として取り、数字の続かない「午後」だけが時間帯になる）。
# 数字と数字の間の区切りは、照合する文字列（_hint_text）に空白 1 つで残るので、空白も挟んでよい（「2026/12/1 7pm」）。
# 文の終わり（「。」「！」「？」）は改行で残るので挟めない（「明日？午後5時」「11/20。17:00」は別々の表現になる）
# 数字の時刻の前の「at」も挟んでよい（「11/20 at 5pm」「11/20 at 17:00」。英語の日の _EN_DAY_TIME と同じ）。挟めないと日付と時刻に分かれ、別の句の日付と時刻
# （「reviews it 11/20 and calls at 5pm」）を寄せ集めて deadline の「11/20 at 5pm」を裏付け、quote の「11/20 at 5pm」が時刻だけの「5pm」も裏付けてしまう
# 英語の時刻は後ろに英字が続かないところで終わる（_EN_DEADLINE_HINTS の語の境目と同じ）。続けて当てると「明日5pmish」の「5pm」を切り出し、
# 「5pmish」が deadline の「明日5pm」を裏付けてしまう。後ろの数字は見ない（_hint_text は区切りを落とすので、「5pm、11月…」の数字が続く）
_TIME_SUFFIX = rf"(?: ?の?(?:(?:at ?(?=\d))?(?:{_TIME_EN}(?![a-z])|{_TIME})|{_TIME_OF_DAY_JA}))?"
_WEEKDAYS_EN = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
# 英語の日（曜日・週と曜日の組・tomorrow・today・yesterday）。後ろに時刻を付けてよい
_EN_DAY = (
    rf"(?:next|this) ?week ?(?:{_WEEKDAYS_EN})|(?:{_WEEKDAYS_EN}) ?(?:of ?)?(?:next|this) ?week|(?:next|this|last) ?(?:{_WEEKDAYS_EN})|"
    rf"{_WEEKDAYS_EN}|day ?after ?tomorrow|tomorrow|day ?before ?yesterday|yesterday|today"
)
# 英語の日の後ろの時刻は、12 時間制（_TIME_EN）・24 時間制（「17:00」）・日本語の時刻と時間帯（「friday 午後5時」「fridayの17時」「friday午後」）を
# どれも 1 つの表現にする（_TIME_EN を先に試す）。外すと「friday 17:00」が「friday」と「17:00」に分かれ、quote の
# 「friday 9:00 … monday 17:00」「friday 午前9時に確認し、monday 午後5時に提出」の別の句の曜日と時刻を寄せ集めて裏付けてしまう
_EN_DAY_TIME_JOINER = r" ?(?:の ?)?(?:at ?)?"
_EN_DAY_TIME = rf"(?:{_EN_DAY})(?:{_EN_DAY_TIME_JOINER}(?:{_TIME_EN}|{_TIME}|{_TIME_OF_DAY_JA}))?"
_EN_DEADLINE_ALTS = rf"{_EN_DAY_TIME}|next week|this week|end of|eod|eow"
# 3 つ組のスラッシュの日付の終わり。後ろに数字が続くなら、それが時刻の始まり（区切りを書かずに続けた「26/11/205pm」）の
# ときだけ止まる。数字だけで止めると「11/20/2026」が「11/20/20」に縮んで「11/20/2027」と同じ表現になる。
# 区切りのあった「2026/12/1 7pm」は、照合する文字列（_hint_text）に空白が残るので、日と時刻の数字がつながらない
_SLASH_DATE_END = r"(?:(?!\d)|(?=" + _TIME_EN + "|" + _TIME + "))"
# 後ろに時刻を付けてよい日本語・数字の表現：日付（年・元号・相対の年を含む）、日本語の曜日（週の修飾・「日」を含む）、相対の月と日、相対の月の時期、
# 週末、相対の日、月日の付かない相対の年。
# _DEADLINE_HINTS と _ATTACHED_TIME_EN で共有する
_DATE = (
    r"(?:(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{1,2}|元)年|\d{1,4}年|再来年|来年|今年|去年)度?の?)?\d{1,2}月\d{1,2}日|"
    r"(?:再来年|来年|今年|去年)度?の?\d{1,2}/\d{1,2}(?![/0-9])|"
    r"(?:\d{4}|\d{2})/\d{1,2}/\d{1,2}" + _SLASH_DATE_END + r"|\d{1,2}/\d{1,2}/\d{4}" + _SLASH_DATE_END +
    r"|\d{1,2}/\d{1,2}|\d{4}-\d{2}-\d{2})"
)
# 週の修飾には「翌週」も含める。外すと「翌週金曜」が「金曜」に縮み、quote の「金曜」だけで裏付けてしまう
_DAY_JA = rf"(?:(?:再来週|今週|来週|翌週)の?)?(?:{_WEEKDAYS_JA})日?"
# 日付の後ろの曜日（「11月20日金曜」「11月20日の金曜日」）も日付と 1 つの表現にする（時刻と同じ。後ろの時刻もさらに付けてよい）。
# 別々に切り出すと、quote の「11月20日に確認し、金曜に提出」の別の句の日付と曜日を寄せ集めて deadline の「11月20日金曜」を裏付けてしまう。
# 相対の月と日（「来月20日金曜」）の後ろの曜日も同じ
_DATE_WEEKDAY_JA = rf"(?:の?(?:{_WEEKDAYS_JA})日?)?"
_MONTH_DAY_JA = r"(?:再来月|今月|来月)の?\d{1,2}日"
# 相対の月の時期（「来月上旬」「今月の末」）。後ろの時刻（「来月上旬午後5時」）も 1 つの表現にする（日付と同じ）。別々に切り出すと、quote の
# 「今月上旬午後5時」の時刻と別の句の「来月上旬」を寄せ集めて deadline の「来月上旬午後5時」を裏付けてしまう
# 「初旬」（「上旬」の言い換え）も時期に含める。外すと「来月初旬」が「来月」に縮み、quote の「来月中に」が裏付けてしまう。
# 番号の付いた週（「来月第2週」）も時期に含める。外すと「来月」に縮み、quote の「来月第3週」が裏付けてしまう（数字は normalize が半角にそろえる）
# 番号の付いた週の後ろの曜日（「来月第2週金曜」「来月第2週の金曜日」）も 1 つの表現にする（日付の後ろの曜日と同じ）。別々に切り出すと、quote の
# 「来月第2週に確認し、来月第3週金曜に提出」の別の句の週と曜日を寄せ集めて deadline の「来月第2週金曜」を裏付けてしまう
# 番号の付いた月（「11月末」「2027年11月の上旬」）も同じ。外すと「月末」「上旬」に縮み、quote の「12月末」「12月上旬」が裏付けてしまう。
# 年は _NUM_WEEK_JA と同じ形（外すと「2027年11月末」が「11月末」に縮み、quote の「2026年11月末」が裏付けてしまう）
# 末・旬の後ろの曜日（「11月末金曜」「来月上旬の金曜日」）も週と同じく 1 つの表現にする。別々に切り出すと、quote の
# 「11月末に確認し、金曜に提出」の別の句の時期と曜日を寄せ集めて deadline の「11月末金曜」を裏付けてしまう
_MONTH_PERIOD_JA = (
    r"(?:再来月|今月|来月|(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{1,2}|元)年|\d{1,4}年)度?の?)?\d{1,2}月)"
    rf"の?(?:末|初旬|上旬|中旬|下旬|第\d{{1,2}}週){_DATE_WEEKDAY_JA}"
)
# 週末（「来週末」「来週の末」「週末」）も同じ。後ろの時刻（「来週末午後5時」）と 1 つの表現にする
# 週の修飾には「翌週」も含める（_DAY_JA と同じ）。外すと「翌週末」が「週末」に縮み、quote の「週末」だけで裏付けてしまう
_WEEK_END_JA = r"(?:(?:再来週|今週|来週|翌週)の?末|週末)"
# 相対の日（「明日」「明後日」）も同じ。後ろの時刻（「明日午後5時」）と 1 つの表現にする。別々に切り出すと、quote の「明日確認し、
# 明後日午後5時に提出」の別の句の「明日」と時刻を寄せ集めて deadline の「明日午後5時」を裏付けてしまう
# 「今日」「昨日」も同じ。切り出さないと時刻だけの表現に縮み、quote の「昨日午後5時」が deadline の「今日午後5時」を裏付けてしまう。
# 「一昨日」も持つ（無いと「昨日」に縮む）。「本日」は「今日」と同じ表現とみなす（_hint_key）。
# 区切りを落とした文字列では、「基本、日曜に」が「基本日曜に」、「今、日程を」が「今日程を」になる。後ろの「曜」「程」と前の「日」（「日本日…」）で除く
_REL_DAY_JA = r"(?:明後日|明日|(?:一昨日|昨日|今日|(?<!日)本日)(?![曜程]))"
# 月日の付かない相対の年（「来年」「来年11月」「来年の末」「来年度末」「来年度11月末」「来年春」「来年度上期」）。後ろの年度・月・時期（季節・半期を含む）も
# 1 つの表現にする（相対の月の時期と同じ）。
# 表現として切り出さないと _phrase_in の部分一致になり、deadline の「来年」が quote の「再来年」の中に当たる。年だけを切り出すと、
# deadline の「来年11月」が「来年」に縮み、quote の「来年3月」が裏付けてしまう。月日の付いたもの（「来年11月20日」）は _DATE が先に取る
# 後ろの時刻（「来年度末午後5時」）も 1 つの表現にする（相対の月の時期と同じ）。別々に切り出すと、quote の「今年度末午後5時に確認し、
# 来年度末に提出」の別の年の時刻と「来年度末」を寄せ集めて deadline の「来年度末午後5時」を裏付けてしまう
# 月の後ろの番号の付いた週（「来年11月第2週」「来年11月の第2週金曜」）も 1 つの表現にする（相対の月の時期と同じ）。外すと「来年11月」に縮み、
# quote の「来年11月第3週」が裏付けてしまう。月の無い週（「来年第2週金曜」）も同じ（外すと「来年」と「金曜」に分かれ、quote の「来年」と別の句の「金曜」で通る）
# 時期の後ろの曜日（「来年11月末金曜」「来年度末の金曜日」）も 1 つの表現にする（_MONTH_PERIOD_JA の「11月末金曜」と同じ）。外すと「来年11月末」と
# 「金曜」に分かれ、quote の「来年11月末に確認し、金曜に提出」の別の句の時期と曜日を寄せ集めて deadline の「来年11月末金曜」を裏付けてしまう。
# 時期の無い「来年11月金曜」には付けない（_MONTH_PERIOD_JA も時期の無い「11月金曜」には付けない）
_REL_YEAR_JA = (
    rf"(?:再来年|来年|今年|去年)度?(?:(?:の?\d{{1,2}}月)?の?第\d{{1,2}}週{_DATE_WEEKDAY_JA}|(?:の?\d{{1,2}}月)?"
    rf"(?:の?(?:末|初旬|上旬|中旬|下旬|上半期|下半期|上期|下期|前半|後半|春|夏|秋|冬|初め|早々|明け){_DATE_WEEKDAY_JA})?)"
)
# 時期の付かない相対の週・月と月末（「来週」「来月」「月末」）。後ろの時刻（「来月午後5時」）も 1 つの表現にする（相対の月の時期と同じ）。
# 別々に切り出すと、quote の「今月午後5時に確認し、来月に提出」の別の月の時刻と「来月」を寄せ集めて deadline の「来月午後5時」を裏付けてしまう。
# 時期・末の付いたもの（「来月上旬」「11月末」「来週末」）は _MONTH_PERIOD_JA・_WEEK_END_JA が先に取る
_REL_PERIOD_JA = r"(?:再来週|今週|来週|再来月|今月|来月|月末)"
# 絶対の年・月の番号の付いた週（「2027年11月第2週金曜」「11月第2週の金曜日」「第2週金曜」）。年・月・週と後ろの曜日を 1 つの表現にする。
# 切り出さないと「金曜」だけに縮み、quote の「金曜」や「2026年11月第3週金曜」が裏付けてしまう。相対の年・月の付いたもの（「来年11月第2週」
# 「来月第2週」）は _REL_YEAR_JA・_MONTH_PERIOD_JA が先に取る
_NUM_WEEK_JA = (
    rf"(?:(?:(?:令和|平成|昭和|大正|明治)(?:\d{{1,2}}|元)年|\d{{1,4}}年)度?の?)?(?:\d{{1,2}}月の?)?第\d{{1,2}}週{_DATE_WEEKDAY_JA}"
)
_DEADLINE_HINTS = re.compile(
    rf"({_DATE}{_DATE_WEEKDAY_JA}{_TIME_SUFFIX}|{_NUM_WEEK_JA}{_TIME_SUFFIX}|{_TIME_EN}|{_TIME}|"
    rf"{_REL_YEAR_JA}{_TIME_SUFFIX}|"
    rf"{_DAY_JA}{_TIME_SUFFIX}|"
    rf"{_MONTH_DAY_JA}{_DATE_WEEKDAY_JA}{_TIME_SUFFIX}|"
    rf"{_MONTH_PERIOD_JA}{_TIME_SUFFIX}|"
    rf"{_WEEK_END_JA}{_TIME_SUFFIX}|"
    rf"{_REL_DAY_JA}{_TIME_SUFFIX}|"
    rf"{_REL_PERIOD_JA}{_TIME_SUFFIX}|"
    r"年内|初旬|上旬|中旬|下旬|"
    rf"{_EN_DEADLINE_ALTS})",
    re.IGNORECASE,
)
# 英語の候補だけを、正規化前の quote から語の境目つきで切り出す（_deadline_supported）。normalize は空白を落とすので、
# 正規化した文字列では「Simon day」が「simonday」になって「monday」に、「meow」が「eow」に、「deodorant」が「eod」に当たる。
# 「next week」「this week」「end of」はここでは除く（deadline 側の正規化した文字列には当たらず、quote 側だけに出ても使われないが、
# 部品として扱わないことをはっきりさせる）
# 時刻だけの表現（「5pm」）も、時刻の付いた曜日（「next friday 5pm」「friday午後5時」）もここで切り出す。
# 終わりの境目は、英数字どうしが続くときだけ境目でないとみなす（日本語の時刻の後ろの英数字は別の語。「friday午後5時next week」）
_EN_DEADLINE_HINTS = re.compile(
    rf"(?<![a-z0-9])(?:{_EN_DAY_TIME}|{_TIME_EN}|eod|eow)(?:(?<![a-z0-9])|(?![a-z0-9]))",
)
# 切り出した表現の先頭の英語の日と、時刻との間（「monday午後5時」の「monday」）。_quote_hints が、語の途中に当たった日を外すのに使う
_EN_DAY_PREFIX = re.compile(rf"^(?:{_EN_DAY}){_EN_DAY_TIME_JOINER}")
# 日本語の文字の隣の空白。_quote_hints が、英語の表現を切り出す文字列から落とす（日本語の時刻の書き方「午後 5 時」を問わない）。
# 英数字どうしの間の空白は語の境目なので残す
_SPACE_BESIDE_JA = re.compile(r"(?<=[^\x00-\x7f]) | (?=[^\x00-\x7f])")
# 日付の後ろの英語の時刻（「11月20日5pm」の「5pm」）。_quote_hints が、日本語・数字の表現から英字を含むものを捨てるときに、
# これだけは英字として数えない（日付と 1 つの表現なので、捨てると同じ日付・時刻の quote でも通らない）
_TRAILING_TIME_EN = re.compile(rf"{_TIME_EN}$")
# 正規化前の quote（_spaced）で、日付・日本語の曜日・相対の月と日・相対の月の時期・週末・相対の日・相対の年・相対の週と月の後ろに付いた英語の時刻（「11/20 5pm」「金曜日の 5pm」「明日 5pm」「来月 5pm」）。
# 日本語・数字の表現を切り出す文字列（_hint_text）では日付と 1 つの表現（「11/20 5pm」）になるので、_quote_hints は英語の表現を切り出す前にこの時刻を
# 落とす。落とさないと、同じ時刻が時刻だけの表現（「5pm」）としても数えられ、quote の「11/20 5pm」が deadline の「5pm」を裏付けてしまう。
# 区切りは _spaced で空白 1 つになり、「の」と「at」は挟んでよい（_TIME_SUFFIX と同じ。「11/20 at 5pm」の「5pm」も日付に付いた時刻）
_ATTACHED_TIME_EN = re.compile(rf"((?:{_DATE}|{_NUM_WEEK_JA}|{_DAY_JA}|{_MONTH_DAY_JA}|{_MONTH_PERIOD_JA}|{_WEEK_END_JA}|{_REL_DAY_JA}|{_REL_YEAR_JA}|{_REL_PERIOD_JA}) ?(?:の ?)?(?:at ?)?){_TIME_EN}")
# 期限の表現を切り出した残りの、組にならなかった英語の修飾（normalize 済みで空白が無い。_deadline_supported）。
# 週・月・年（「next month 5pm」「this year」）と時間帯（「friday afternoon」の「afternoon」）は表現として切り出さないので、
# 残っていれば deadline 全体を句として求める（時間帯を落とすと、quote の「friday morning」が「friday afternoon」を裏付ける）。
# 日本語の助詞・語（「来週中に11月20日」の「中に」）は対象にしない（表現の間に挟まる語で、期限を変えない）。
# 「last」の週・月・年（「friday last week」）も組として切り出さないので、残れば deadline 全体を句として求める（曜日だけに縮めない）
_EN_UNPAIRED_QUALIFIER = re.compile(r"(?:next|this|last)(?:week|month|year)|morning|afternoon|evening|night|noon")
# 英語の月名（略記を含む）と序数（「20th」）。月名の日付（「November 20」「20 Nov」）は期限の表現として切り出さない。切り出した曜日・時刻だけで比べると、
# quote の「Friday, November 27」が deadline の「Friday, November 20」を裏付ける。残っていれば deadline 全体を句として求める（_has_unmatched_date）
_MONTHS_EN = {name[:3]: name for name in ("january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december")}
_MONTH_EN = re.compile(rf"(?<![a-z])(?:{'|'.join(_MONTHS_EN.values())}|{'|'.join(_MONTHS_EN)}|sept)(?![a-z])")
# 英語の略記の曜日（「Fri. 5pm」の「Fri」）。期限の表現には足さない（切り出すのは空白の無い文字列なので、「month」の「mon」に当たる）。
# 切り出した時刻・日付だけで比べると、quote の「Mon. 5pm」が deadline の「Fri. 5pm」を裏付けるので、月名と同じく deadline 全体を句として求める
_WEEKDAY_ABBREVIATIONS_EN = ("mon", "tue", "tues", "wed", "weds", "thu", "thur", "thurs", "fri", "sat", "sun")
_WEEKDAY_ABBR_EN = re.compile(rf"(?<![a-z])(?:{'|'.join(_WEEKDAY_ABBREVIATIONS_EN)})(?![a-z])")
_ORDINAL_EN = re.compile(r"(?<![a-z0-9])(\d{1,2})(?:st|nd|rd|th)(?![a-z0-9])")
_AT_BEFORE_TIME = re.compile(r"(?<![a-z0-9])at (?=\d)")
# 曜日・相対の日と、月日の日付が並んだ組（「Friday 11/20」「Friday, 11/20」「金曜11/20」「11/20 (Friday)」。間の時刻は飛ばす）。_day_dates が使う。
# 期限の表現としては別々に切り出すので（「Friday 11/20」は「Friday」だけ・「11/20」だけの deadline も裏付ける）、並びはここで別に確かめる。
# 確かめないと、quote の「Friday に確認し、11/20 に提出」の別の句の曜日と日付を寄せ集めて deadline の「Friday 11/20」を裏付けてしまう。
# 左から重ねずに切り出す（「Monday 11/20, Friday 11/27」の「11/20, Friday」を組にしない）。読点（_day_dates が改行で残す）を挟む並びは、後ろの方が
# 読点を挟まずに自分の相手を持つなら組にしない（「11/19, Friday 11/20」の Friday は 11/20 の、「Friday, 11/23 (Monday)」の 11/23 は Monday の相手）。
# 日付が先のときの曜日は、途中まで縮めて当て直さない（(?>…)）
_DAY = rf"(?:(?<![a-z0-9])(?:{_EN_DAY})(?![a-z])|{_DAY_JA}|{_REL_DAY_JA})"
_DAY_DATE_JOINER = r" ?[-–—:の]? ?"
_DAY_TO_DATE = (
    rf"(?:{_EN_DAY_TIME_JOINER}(?:{_TIME_EN}|{_TIME}|{_TIME_OF_DAY_JA}))? ?"
    rf"(?:\n(?!{_DAY_DATE_JOINER}{_DATE}{_TIME_SUFFIX}{_DAY_DATE_JOINER}{_DAY}))?{_DAY_DATE_JOINER}"
)
_DAY_DATE = re.compile(
    rf"({_DAY}){_DAY_TO_DATE}({_DATE})(?![0-9/])|"
    rf"(?<![0-9/])({_DATE}){_TIME_SUFFIX}(?:{_DAY_DATE_JOINER}({_DAY})|\n((?>{_DAY}))(?!{_DAY_TO_DATE}{_DATE}))"
)
# 時刻の隣のタイムゾーン（「5pm JST」「17:00 GMT+9」「17:00+09:00」「5pm Pacific time」「午後5時（日本時間）」「日本時間の午後5時」）。_zoned_times が使う。
# 期限の表現には足さない（英字の有無で日本語・数字の表現と英語の表現を分けている。_is_japanese_hint）ので、組はここで別に確かめる。
# 確かめないと、quote の「5pm PST」が deadline の「5pm JST」を裏付けてしまう。換算はしない（「JST」と「UTC+9」「日本時間」は別の表現）。
# 「-05:00」は時刻の範囲（「10:00-11:00」）と見分けられないので、「UTC」「GMT」の付いたものだけを取る
# カタカナの地名は続きの先頭からだけ当てる（途中からも当てると、長いカタカナの列で照合の時間が延びる）
_ZONES_EN = (
    "utc|gmt|jst|kst|ist|cst|hkt|sgt|pht|ict|wib|pkt|npt|gst|msk|trt|sast|cet|cest|eet|eest|bst|est|edt|cdt|mst|mdt|pst|pdt|"
    "akst|akdt|hst|hdt|nst|ndt|brt|aest|aedt|acst|acdt|awst|nzst|nzdt"
)
_ZONE_JA = (
    r"(?:(?:日本|東京|韓国|中国|北京|上海|香港|台湾|台北|北米|米国?|英国?|欧州|豪州?|[独仏韓印]|現地|当地|東部|中部|西部|山岳部?|太平洋|大西洋|中央|(?<![ァ-ヶー])[ァ-ヶー]{2,12}){1,3}(?:標準|夏)?時間"
    r"|(?:日本|北米|米国?|英国?|欧州|豪州?|中国|中央|東部|中部|山岳部?|太平洋|(?<![ァ-ヶー])[ァ-ヶー]{2,12}){0,3}(?:協定世界|世界標準|標準|世界)時)"
)
_ZONE_AFTER = re.compile(
    rf" ?(?:まで(?:に)?)?の?(?:in )?((?:(?:utc|gmt) ?[+-](?:1[0-4]|0?\d)(?::?\d{{2}})?|\+\d{{2}}:?\d{{2}}|{_ZONES_EN}|[ecmp]t|z|(?:[a-z]+ ){{1,3}}time|"
    rf"(?:pacific|eastern|central|mountain)(?: (?:standard|daylight))?)(?![a-z0-9]|:\d)|{_ZONE_JA})"
)
_ZONE_BEFORE = re.compile(rf"((?<![a-z0-9])(?:{_ZONES_EN})|{_ZONE_JA}) ?[のでは]? ?$")
_ENDS_WITH_TIME = re.compile(rf"(?:{_TIME_EN}|{_TIME})$")
# 時刻の隣に無くて組にできないタイムゾーン（「5pm Friday EST」「Tokyo time 5pm」）と、時刻の直後の、大文字で始まる知らない語（「5pm XYZ」「5pm New York」
# 「17:00 Asia/Tokyo」。小文字にする前の文字列で探す）。どちらかが残っていれば deadline 全体を句として求める（_has_unpaired_zone）。
# 時刻の後ろにふつうに続く、タイムゾーンではない語（「17時MTG」「5pm Friday」）は除く（_NOT_ZONES。除かないと、タイムゾーンの無い期限まで句の一致を求める）
_LONE_ZONE = re.compile(rf"(?<![a-z0-9])(?:{_ZONES_EN}|[a-z]+ time)(?![a-z0-9])|{_ZONE_JA}")
_UNKNOWN_ZONE = re.compile(r"(?::\d{2}\s?(?i:[ap]\.?m\.?)|\d\s?(?i:[ap]\.?m\.?)|:\d{2}|[時分半])[\s(]{0,3}([A-Z][A-Za-z]+(?:[ /_][A-Z][A-Za-z]+)*)")
_NOT_ZONES = frozenset(
    ("am pm eod eow cob asap mtg pr qa meeting call review deadline zoom teams slack meet sharp today tomorrow tonight yesterday next this last "
     "by on at in or and to until till before after from for the end of").split()
) | frozenset(_WEEKDAYS_EN.split("|")) | frozenset(_WEEKDAY_ABBREVIATIONS_EN)
# 英語の「曜日 + 週」（「friday next week」。後ろの時刻はそのまま残す）。比べる形を「週 + 曜日」にそろえる（_hint_key）
_EN_DAY_THEN_WEEK = re.compile(rf"({_WEEKDAYS_EN})(?:of)?(next|this)week(.*)")


# 数字と数字の間の区切り（空白・「の」・時刻の前の「at」。_hint_text が残した空白）。_hint_key が空白 1 つにそろえる。
# 「at」を区切りとして残さず落とすと、「12/1 at 17:00」が「12/117:00」になり、「12/11 at 7:00」と同じ形になる
# 切り出した表現の中の空白は続かない（_hint_text・_spaced が 1 つにそろえてある）ので、空白は 1 つだけ見る
_DIGIT_JOINER = re.compile(r"(?<=[0-9])(?:\s?(?:の|at)\s?|\s)(?=[0-9])")


def _hint_key(hint: str) -> str:
    """切り出した期限の表現を比べる形にする。大文字小文字・空白・「の」（「来週の金曜」）・時刻の前の「at」を落とし、「曜日」を「曜」に、「本日」を「今日」に、英語の曜日と週の順序をそろえる。
    数字と数字の間の区切り（「2026/12/1 7pm」「2026/12/1の7pm」）だけは空白 1 つにそろえて残す（落とすと「2026/12/17pm」と同じ形になる）"""
    joined = _DIGIT_JOINER.sub(" ", hint.lower())
    key = re.sub(r"at(?=\d|午)", "", re.sub(r"(?<![0-9])\s+|\s+(?![0-9])|の", "", joined)).replace("曜日", "曜").replace("本日", "今日")
    m = _EN_DAY_THEN_WEEK.fullmatch(key)
    return f"{m.group(2)}week{m.group(1)}{m.group(3)}" if m else key


def parse_draft(content: str) -> MeetingSummaryDraft:
    """段 1〜2。"""
    try:
        data = json.loads(content)
    except (ValueError, RecursionError) as e:      # JSONDecodeError（ValueError の子）と、読み取りの上限（整数の桁数・入れ子の深さ）を超えた出力
        raise SchemaValidationError(f"not JSON: {e}") from e
    try:
        return MeetingSummaryDraft.model_validate(data)
    except ValidationError as e:
        # 入力（LLM の出力）は載せない。会議の中身が last_error に残り、深い入れ子では文字列にするだけで RecursionError になる
        raise SchemaValidationError(f"schema mismatch: {e.errors(include_input=False)[:3]}") from e


class SegmentIndex:
    """transcript の行に出した短縮 ID（segment_refs。衝突時は長くする。基本設計 §11.5）→ 完全 ID と正規化テキスト。"""

    def __init__(self, segments: dict[str, str]) -> None:
        self.full_by_short = {short: full for full, short in segment_refs(segments).items()}
        self.norm_by_full: dict[str, str] = {}
        # evidenceSpan は「セグメント本文の文字位置」なので、正規化後ではなく
        # 生テキストに対して照合する必要がある（normalize は句読点を落とし長さを変える）
        self.raw_by_full: dict[str, str] = {}
        for full, text in segments.items():
            self.raw_by_full[full] = text
            self.norm_by_full[full] = normalize(text)

    def resolve(self, ref: str) -> str | None:
        """完全 ID か、行に出した短縮 ID とちょうど一致するときだけ解決する。

        長い ID を切り詰めて短縮 ID と比べない。LLM が作った実在しない ID が、先頭の同じ別の行の引用になる。
        """
        if ref in self.norm_by_full:
            return ref
        return self.full_by_short.get(ref)

    def text_of(self, ids: list[str]) -> str:
        return " ".join(self.norm_by_full.get(i, "") for i in ids)

    def raw_of(self, segment_id: str) -> str | None:
        return self.raw_by_full.get(segment_id)


def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) >= 2 else ({s} if s else set())


def _supported_by(claim: str, quote_norm: str, threshold: float = 0.5) -> bool:
    """claim が quote に裏付けられているかの決定的な近似（v4.0 §66.2 段階2）。

    完全一致を求めると言い換え・要約表現がすべて落ち、含意判定をLLMに任せると
    検証がLLMの出力に依存して意味を失う。claim の文字バイグラムのうち quote に
    現れる割合を見る。全く別の内容を書いた場合は 0 になり、要約的な言い換えは通る。
    落ちた項目は破棄ではなく「要確認送り」（v4.0 §66.2）なので、閾値は控えめにする。

    測るのは語彙の重なりであって含意ではない。quote を否定・反転した claim（「据え置きで決定」に対する
    「据え置きを見送り」、「予定です」に対する「予定ではない」）も、文字の多くが重なれば通る。否定・極性の検査は
    入れない（日本語の否定は語尾・助詞・語彙の言い換えで表れ、決定的な規則では誤検出と見逃しが多い）。
    逐語の quote と根拠位置は段階2 の前段で保証され、UI は採用した項目ごとに根拠リンク（sourceSegmentIds から
    Transcript の該当行へスクロール。基本設計 §18）を出すので、矛盾は利用者が元発言と照らして気づく前提とする
    （基本設計 §12.5 段 3a の既知の制限）
    """
    grams = _bigrams(normalize(claim))
    if not grams:
        return False
    return len(grams & _bigrams(quote_norm)) / len(grams) >= threshold


def _deadline_supported(deadline: str, quote: str) -> bool:
    """deadline が quote に裏付けられているか（段 5）。quote に期限らしい表現があるだけでは通さない。

    deadline に期限の表現（_DEADLINE_HINTS）があれば、そのすべてが quote にも現れることを求める
    （「来週中に11月20日」は「来週」と「11月20日」の両方。quote の「来週」は deadline の「月末」「11月20日」を裏付けない）。
    「来週金曜」のような週と曜日の組は 1 つの表現で、比べるのは _hint_key でそろえた形（「来週の金曜」も同じ）。
    日付と時刻（「11月20日午後5時」）も 1 つの表現で、quote の「11月20日午前9時」は通らない。日付・曜日などの後ろの日本語の時間帯
    （「来週金曜午後」。_TIME_OF_DAY_JA）も同じで、quote の「来週金曜午前」や「来週金曜に確認し、午後に提出」の寄せ集めでは通らない。日付と曜日（「11月20日金曜」）も同じで、
    quote の「11月20日に確認し、金曜に提出」の寄せ集めでは通らず、曜日の付いた quote は曜日の無い deadline「11月20日」も裏付けない。曜日と時刻（「来週金曜9時」）・
    相対の月と日（「来月20日」。後ろの曜日「来月20日金曜」も含む）・番号の付いた週と曜日（「来月第2週金曜」。絶対の年・月の「2027年11月第2週金曜」「11月第2週金曜」、月の無い「来年第2週金曜」も含む）・月の時期と曜日（「11月末金曜」）・「翌週金曜」「翌週末」も同じで、quote の別の句の曜日と時刻や、「来月21日」の「来月」では通らない。
    英語の「last friday」も 1 つの表現で、quote の「friday」では通らない。英語の時刻も同じで、
    曜日・日付と時刻（「next friday 5pm」「friday 17:00」「11/20 5pm」。「at」の有無は問わない）を 1 つの表現として比べ、quote の「next Friday 9am」や
    「friday 9:00 … monday 17:00」の寄せ集めは通らない。英語の曜日・日と日本語の時刻・時間帯（「friday 午後5時」「friday午後」）も同じ。
    表現を部分文字列で比べないのは、「来週」が「再来週」の中に現れるため（findall で切り出すと、「再」の位置で当たるのは
    「再」で始まる候補（「再来週」「再来週末」「再来月」「再来月末」「再来年」「再来年11月20日」）だけなので、それぞれ 1 つの表現になる）。
    月日の付かない相対の年（「来年」「来年末」「来年11月」「来年春」「来年11月第2週」。時期の後ろの曜日「来年11月末金曜」も含む）も 1 つの表現で、quote の「再来年」「来年3月」「来年秋」「来年11月第3週」や、別の句の曜日（「来年11月末に確認し、金曜に提出」）では通らない。
    年度（「来年度11月20日」「来年度11月」「2027年度11月末」）も 1 つの表現で、quote の別の句の年度と月日（「来年度に確認し、11月20日に提出」）や、「度」の無い「来年11月20日」では通らない。
    日付・日本語の表現に付いた英語の時刻は語の境目で終わり、quote の「明日5pmish」は「明日5pm」を裏付けない。
    どの表現も文の終わり（「。」「！」「？」「.」。_sentences）をまたがない。quote の「Friday. 5pm is the call」は「Friday 5pm」を裏付けない
    （「Fri.」「Nov.」「p.m.」の略記の「.」は文の終わりではない）。quote の「来年11月末。金曜に提出」「明日？午後5時」「11/20。17:00」は
    別の文の時期と曜日・日と時刻・日付と時刻なので、deadline の「来年11月末金曜」「明日午後5時」「11/20 17:00」を裏付けない（読点「来年11月末、金曜」は同じ文として問わない）。
    quote の英語の表現は、正規化前の quote で語として現れるものだけを数える（_quote_hints。正規化すると語の境目が消え、
    「Simon day」が「monday」に当たる）。
    曜日・相対の日と月日の日付を並べた deadline（「Friday 11/20」「金曜11/20」）は、表現のすべてに加えて、その 2 つが quote でも並んでいることを求める
    （_day_dates。語順・区切りは問わない）。quote の「Friday に確認し、11/20 に提出」や「Monday 11/20, Friday 11/27」の寄せ集めは通らない。
    時刻にタイムゾーンの付いた deadline（「5pm JST」「11月20日午後5時（日本時間）」）は、quote の同じ時刻にも同じタイムゾーンが付いていることを求める（_zoned_times）。
    quote の「5pm PST」「5pm」や、「5pm JST, 6pm PST」の寄せ集め（「6pm JST」）では通らない。換算はしない（「5pm UTC+9」は「5pm JST」を裏付けない）。
    タイムゾーンの無い deadline は、quote に付いていても通す（_plain_dates の年と同じ。落とすと「日本時間の午後5時」を「午後5時」と書いた項目まで消える）。既知の制限とする。
    列挙に無い漢字の地名（「広州時間」）は「終了時間」などと見分けられないので、タイムゾーンとして確かめない（これも既知の制限）
    相対表現を日付に換算した deadline（quote は「来週」、deadline は「11月20日」）は通さない。換算の基準
    （会議の日付・タイムゾーン）をこの検証は持たず、換算の正しさを確かめられない。
    期限の表現を含まない deadline（「次回の定例まで」）は、正規化した文字列がそのまま quote に現れることを求める。
    英数字で始まる・終わる deadline は、quote の中でも英数字に挟まれない句全体として現れることを求める（_phrase_in）。
    期限の表現と、組にならない週・月・年・時間帯の修飾（「next week 5pm」「5pm next week」「next month 5pm」「friday afternoon」）を併せ持つ deadline は、表現のすべてに加えて
    deadline 全体が句として quote に現れることを求める（時刻だけで比べると修飾が落ち、quote の「this week 5pm」「this month 5pm」が通る）。
    相対の月の時期・週末・相対の日・相対の年・相対の週と月と時刻（「来月上旬午後5時」「来週末午後5時」「明日午後5時」「今日午後5時」「来年度末午後5時」「来月午後5時」）も 1 つの表現で、quote の「今月上旬午後5時」の時刻と別の句の「来月上旬」、
    「明日確認し、明後日午後5時に提出」の「明日」と時刻、「今年度末午後5時に確認し、来年度末に提出」の別の年の時刻、
    「今月午後5時に確認し、来月に提出」の別の月の時刻では通らない。
    部分文字列で比べると、「next week」が「next weekend」の、「end of month」が「end of monthly」の先頭に当たる。
    期限の表現として切り出せない日付（英語の月名の日付「Friday, November 20」、序数「Friday the 20th」、略記の曜日「Fri. 5pm」、曜日に添えた日「来週金曜(20日)」）が残る
    deadline も、表現のすべてに加えて deadline 全体が句として現れることを求める（_has_unmatched_date。曜日だけで比べると、quote の
    「Friday, November 27」が通る）。月名の略記・序数・時刻の前の「at」の違いは問わない（_plain_dates）。
    quote は正規化前のもの（正規化は空白を落とし、語の境目が分からなくなる）。

    確かめるのは期限の表現が quote にあることで、その期限がこの項目のタスクに掛かることではない。1 つの quote に
    複数のタスクと期限がある（「今月上旬に確認し、来月下旬に提出」）と、別のタスクの期限も通る。担当者（段 4）も同じ。
    どの期限・人がどのタスクに掛かるかは係り受けの解析が要り、決定的な規則では誤検出と見逃しが多いので、既知の制限とする
    （基本設計 §12.5 段 4・5。段 3a (4) の否定と同じ扱い。UI の根拠リンクで利用者が元発言と照らす）
    期限表現の前後の向き・範囲の語（「まで」「以降」「から」「以前」「by」「after」）も比べない。deadline の「11月20日まで」は
    quote の「11月20日以降」でも通る（同じ「11月20日」を裏付けとみなす）。向きは期限表現の外の助詞・語で表れ、言い換え（「以後」「より後」
    「を過ぎてから」）も多いので、決定的な規則では誤検出と見逃しが多い。段 3a (4) の否定・極性と同じ理由で既知の制限とする
    """
    d = normalize(deadline)
    wanted = {_hint_key(m) for m in _DEADLINE_HINTS.findall(_hint_text(deadline))}
    if not wanted:
        return _phrase_in(_spaced_sentences(deadline), _spaced_sentences(quote))
    # 時刻に付いたタイムゾーンは表現として切り出されない。落とすと、quote の「5pm PST」が deadline の「5pm JST」を裏付ける
    if not _zoned_times(deadline) <= _zoned_times(quote):
        return False
    # 組にならない週・月・年・時間帯の修飾（「next week 5pm」の「next week」、「friday afternoon」の「afternoon」）は表現として切り出されないので、
    # 時刻だけで比べると修飾が落ち、quote の「this week 5pm」「this month 5pm」が通る。残っていれば deadline 全体が句として quote に
    # 現れることも求める（期限の表現を含まない deadline と同じ扱い）
    if _EN_UNPAIRED_QUALIFIER.search(_DEADLINE_HINTS.sub("", d)):
        return wanted <= _quote_hints(quote) and _phrase_in(_spaced_sentences(deadline), _spaced_sentences(quote))
    # 期限の表現として切り出せない日付（「Friday, November 20」の「November 20」、「来週金曜(20日)」の「20日」）や、組にできないタイムゾーンが残るときも同じ
    if _has_unmatched_date(deadline) or _has_unpaired_zone(deadline):
        return wanted <= _quote_hints(quote) and _phrase_in(_plain_dates(deadline), _plain_dates(quote))
    return wanted <= _quote_hints(quote) and _day_dates(deadline) <= _day_dates(quote)


def _day_dates(text: str) -> set[tuple[str, str]]:
    """並んで現れる（曜日・相対の日, 月日の日付）の組（_DAY_DATE）。どちらも _hint_key でそろえ、語順は問わない。文の終わりはまたがない。"""
    pairs: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        joined = "\n".join(_spaced(part).strip() for part in re.split("[,、]", sentence))
        for day, date, date_first, day_last, day_after_comma in _DAY_DATE.findall(_SPACE_BESIDE_JA.sub("", joined)):
            pairs.add((_hint_key(day or day_last or day_after_comma), _hint_key(date or date_first)))
    return pairs


def _zoned_times(text: str) -> set[tuple[str, str]]:
    """時刻で終わる期限の表現と、その隣（後ろを優先）のタイムゾーンの組。日付・曜日の付いた時刻は、付いたままの表現（_hint_key）で組にする。
    前の時刻の後ろに付いたタイムゾーン（「5pm JST, 6pm PST」の「JST」）は、次の時刻の前に付いたものとはみなさない。文の終わりはまたがない。"""
    pairs: set[tuple[str, str]] = set()
    for sentence in _sentences(text):
        s = _SPACE_BESIDE_JA.sub("", _spaced(sentence))
        used = 0
        for hint in _DEADLINE_HINTS.finditer(s):
            if _ENDS_WITH_TIME.search(hint.group(0)) is None:
                continue
            after = _ZONE_AFTER.match(s, hint.end())
            zone = after or _ZONE_BEFORE.search(s, used, hint.start())
            if zone is not None:
                pairs.add((_hint_key(hint.group(0)), zone.group(1).removesuffix(" time").replace(" ", "")))
            used = after.end() if after is not None else hint.end()
    return pairs


def _has_unpaired_zone(deadline: str) -> bool:
    """時刻のある deadline に、時刻との組（_zoned_times）にできないタイムゾーンがあるか。あれば、切り出した表現だけではタイムゾーンを確かめていない。"""
    if not any(_ENDS_WITH_TIME.search(m) for m in _DEADLINE_HINTS.findall(_hint_text(deadline))):
        return False
    paired = {zone for _, zone in _zoned_times(deadline)}
    found = [m.group(0).removesuffix(" time") for m in _LONE_ZONE.finditer(_spaced(deadline))]
    for m in _UNKNOWN_ZONE.finditer(unicodedata.normalize("NFKC", deadline)):
        found.append("".join(itertools.takewhile(lambda word: word not in _NOT_ZONES, re.split("[ _]", m.group(1).lower()))))
    return any(z != "" and not any(z in p or p in z for p in paired) for z in found)


def _has_unmatched_date(deadline: str) -> bool:
    """期限の表現を切り出した残りに、数字か、英語の月名・略記の曜日（「Fri.」）があるか。あれば、切り出した表現（曜日・時刻）だけでは日付を確かめていない。"""
    rest = _DEADLINE_HINTS.sub(" ", _hint_text(deadline))
    return re.search(r"[0-9]", rest) is not None or any(p.search(_spaced(deadline)) for p in (_MONTH_EN, _WEEKDAY_ABBR_EN))


def _plain_dates(text: str) -> str:
    """英語の日付の書き方の違いをそろえる：月名は先頭 3 文字、序数は数字だけ（「November 20th」→「nov 20」）、時刻の前の「at」は落とす
    （_hint_key と同じ）。日と月の順序（「20 November」と「November 20」）はそろえず、別の書き方として比べる（通さない側に倒す）。
    年は、deadline にあれば quote にも求める。deadline に無ければ問わない（句の一致なので、quote の「November 20, 2026」は「November 20」を含む）。"""
    s = _MONTH_EN.sub(lambda m: m.group(0)[:3], _spaced_sentences(text))
    return _AT_BEFORE_TIME.sub("", _ORDINAL_EN.sub(r"\1", s))


def _quote_hints(quote: str) -> set[str]:
    """quote の期限の表現（_hint_key でそろえた形）。どの表現も文の終わりをまたがない（_sentences）。

    日本語・数字の表現は正規化した文字列（_hint_text。文の終わりは改行で、数字と数字の間の区切りは空白で残す）から切り出す（区切りの違い「来週、金曜」を問わず、文の終わりはまたがない）。英語の表現（英字を含むもの）は
    そこから捨て、正規化前の quote（_spaced。区切りを空白に置き換える）から語の境目つきで切り出す（_EN_DEADLINE_HINTS）。
    正規化した文字列では語の境目が分からず、「Simon day」が「monday」に、「meow」が「eow」に当たる。
    日付・日本語の曜日に付いた英語の時刻（「11/20 5pm」の「5pm」）は日本語の表現（「11/20 5pm」）が使ったので、英語の表現からは除く
    （_ATTACHED_TIME_EN。除かないと時刻だけの deadline「5pm」を裏付ける）。別の句の時刻だけの表現（「11/20 9am、確認は5pm」の「5pm」）と、
    別の文の時刻（「11/20。5pm」の「5pm」）は残す
    """
    english = {_hint_key(m) for sentence in _sentences(quote)
               for m in _EN_DEADLINE_HINTS.findall(_SPACE_BESIDE_JA.sub("", _ATTACHED_TIME_EN.sub(r"\1", _spaced(sentence))))}
    # 語の途中に当たった英語の日（「Simon day 午後5時」の「monday午後5時」）は外し、後ろの時刻を時刻だけの表現として数える
    hints = (m if _hint_key(m) in english else _EN_DAY_PREFIX.sub("", m) for m in _DEADLINE_HINTS.findall(_hint_text(quote)))
    return english | {_hint_key(m) for m in hints if _is_japanese_hint(m)}


def _is_japanese_hint(hint: str) -> bool:
    """日本語・数字の表現か。英字を含むものは英語の表現（_EN_DEADLINE_HINTS が語の境目つきで切り出す）。
    日付の後ろの英語の時刻（「11月20日5pm」）と時刻の前の「at」（「11/20at17:00」）だけは日付と 1 つの表現なので、英字として数えない
    （時刻だけの「5pm」は英語の表現）。"""
    rest = _TRAILING_TIME_EN.sub("", re.sub(r"at ?(?=\d)", " ", hint))
    return rest != "" and not re.search(r"[a-z]", rest)


# normalize（merge/normalize.py の _PUNCT）が落とす文字。_phrase_in は落とさずに空白へ置き換え、語の境目として残す
_SEPARATORS = re.compile(r"[。、，．,.!?！？「」()（）\[\]【】…・\s　]+")


# 数字と数字の間と、「am」「pm」と英字の間にある区切り（_SEPARATORS と同じ文字の並び）。_hint_text が空白 1 つで残す。
# 後者を落とすと、「11/20 at 5pm sharp」が「5pmsharp」になり、時刻が語の境目で終わらない（_TIME_SUFFIX の「5pmish」と見分けられない）
_DIGIT_GAP = re.compile(rf"(?<=[0-9]){_SEPARATORS.pattern}(?=[0-9])|(?<=[ap]m){_SEPARATORS.pattern}(?=[a-z])")


# 文の終わり（NFKC 後。「！」「？」は半角に、半角の「｡」は「。」になる）。
_SENTENCE_END = re.compile(r"[。!?]+")
# 「.」（「．」も NFKC で「.」になる）は、後ろが空白・文末（閉じる引用符・括弧は挟んでよい）か、英字の後ろの数字（「Friday.5pm」）のときだけ
# 文の終わりの候補にする。数字の間（「2026.12.1」）と語の中（「p.m」）は含めない。前の語（1 つ目の組）が略記なら文の終わりではない（_sentences）。
# 前の語は末尾の 6 文字まで取る。略記は長くて 5 文字（「thurs」）なので、6 文字取れた語は略記ではない。長さを限らないと、長い英字の列で照合の時間が延びる
_PERIOD = re.compile(r"([a-z]{0,6})\.(?=[\"'”’)\]」』]{0,8}(?:\s|$)|(?<=[a-z]\.)[0-9])")
# 数字の後ろの「a.m.」「p.m.」（「5 p.m.」「5:30 P.M.」。NFKC・小文字の後）。「.」を取って「am」「pm」にそろえる（_sentences）
_DOTTED_AM_PM = re.compile(r"(?<=\d)(\s{0,3})([ap])\.\s{0,3}m(?:\.|(?![a-z0-9]))")
# 「.」を付けて書く略記：月名と曜日。1 文字の語（「p.m.」の「m」）も略記として扱う。「may」は略記ではなく月名そのものなので除く
_ABBREVIATIONS_EN = (frozenset(_MONTHS_EN) - frozenset(_MONTHS_EN.values())) | frozenset(
    ("sept", *_WEEKDAY_ABBREVIATIONS_EN))


def _sentences(text: str) -> list[str]:
    """NFKC・小文字にして文に分ける。別の文の曜日と時刻（「Friday. 5pm is the call」）を寄せ集めて 1 つの期限にしないために使う。

    時刻の「5 p.m.」は、ここで「5 pm」にそろえる。期限の表現を切り出す文字列（_hint_text・_spaced）はどちらもここを通る。そろえないと、
    区切りを空白に置き換える _spaced では「5 p m」になって時刻と読めず、quote をそのまま写した期限まで落とす
    """
    def end(m: re.Match[str]) -> str:
        word = m.group(1)
        return m.group(0) if len(word) == 1 or word in _ABBREVIATIONS_EN else word + "。"
    lowered = _DOTTED_AM_PM.sub(r"\1\2m", unicodedata.normalize("NFKC", text).lower())
    return _SENTENCE_END.split(_PERIOD.sub(end, lowered))


def _hint_text(text: str) -> str:
    """期限の表現を切り出す文字列。normalize と同じ形にし、文の終わりを改行 1 つで、数字と数字の間・英語の時刻と英字の間の区切りを空白 1 つで残す。

    normalize は区切りを落とすので、「2026/12/1 7pm」が「2026/12/17pm」になり、日と時刻の数字がつながって 17 日と読める
    （quote の「2026/12/17」が裏付けてしまう）。「12/1 17:00」も「12/117:00」になり「12/11」と「7:00」に切れる。
    文の終わり（「。」「！」「？」「.」。_sentences）も落とすと、quote の「来年11月末。金曜に提出」が「来年11月末金曜」になり、別の文の時期と曜日を
    寄せ集めて deadline の「来年11月末金曜」を裏付けてしまう。空白で残すと、時刻の前の空白を許す表現（_TIME_SUFFIX の「明日 午後5時」、
    数字の間の「11/20 17:00」）が文をまたいでつながるので、どの表現も当てない改行で残す。読点・「の」は従来どおり落とす（「来週、金曜」を問わない）。
    deadline と quote の両方をこれで切り出し、_hint_key が数字の間の区切りの書き方（空白・読点・「の」）を空白 1 つにそろえる
    """
    return "\n".join(" ".join(_SEPARATORS.sub("", part) for part in _DIGIT_GAP.split(sentence)) for sentence in _sentences(text))


def _spaced(quote: str) -> str:
    """normalize と同じ NFKC・小文字にし、normalize が落とす区切りを空白に置き換える（語の境目を残す）。"""
    return _SEPARATORS.sub(" ", unicodedata.normalize("NFKC", quote).lower())


def _spaced_sentences(text: str) -> str:
    """_spaced を文ごとに行い、文の終わりを改行 1 つで残す（_phrase_in が比べる形）。"""
    return "\n".join(s for s in (_spaced(sentence).strip() for sentence in _sentences(text)) if s)


def _is_ascii_alnum(c: str) -> bool:
    return c.isascii() and c.isalnum()


def _phrase_in(phrase: str, quote: str) -> bool:
    """phrase が、quote に句全体として現れるか。どちらも _spaced_sentences でそろえた形で渡す。

    比べるのは normalize と同じ形（NFKC・小文字・区切りの無視）なので、区切りの位置の違い（「next week」と「nextweek」）は問わない。
    文の終わりは、phrase にもあるときだけまたぐ（「November 20. 5pm is the call」は「november 20 5pm」に当たらない）。
    phrase の先頭・末尾が英数字なら、quote の中でその外側が英数字でないことを求める（「next week」は「next weekend」に当たらない）。
    日本語は語の境目を文字から決められないので、先頭・末尾が英数字でなければ外側を見ない（「次回の定例まで」は「次回の定例までに」に当たる）
    """
    if phrase == "":
        return False
    body = " *\n *".join(" *".join(re.escape(c) for c in sentence if c != " ") for sentence in phrase.split("\n"))
    before = r"(?<![a-z0-9])" if _is_ascii_alnum(phrase[0]) else ""
    after = r"(?![a-z0-9])" if _is_ascii_alnum(phrase[-1]) else ""
    return re.search(before + body + after, quote) is not None


# ラテン文字（アクセント付きを含む。NFKC・小文字の後）と数字。名前がこの文字で始まる・終わるときだけ、外側にこの文字が続かないことを求める（_name_in）
_LATIN_ALNUM = r"[a-z0-9\u00df-\u00f6\u00f8-\u024f\u1e00-\u1eff]"


def _name_in(name: str, quote: str) -> bool:
    """担当者の name が、quote に名前として現れるか（段 4）。

    normalize は空白を落とすので、その形の部分文字列で比べると、「Ken」が「token」に、「Ina」が「in a」に当たる。区切りを空白で残した形（_spaced）で比べ、
    ラテン文字の名前は、語の途中・語をまたいだ並びでは通さない（「Suzukiさん」「Ken's」は通る。日本語の文字と記号は語の境目）。
    期限の _phrase_in は使わない（文字の間のどこにでも空白を許すので、「in a」が「Ina」に当たる）。
    日本語は語の境目を文字から決められないので部分文字列で比べ（「田中」は「田中さん」に当たる）、日本語の文字の隣の空白・中黒の有無は問わない
    （「田中 太郎」と「田中太郎」）。文の終わりでは分けない（分けると「Dr. Smith」が「Dr Smith」に当たらない）
    """
    s = _spaced(name).strip()
    if s == "":
        return False
    latin = re.compile(_LATIN_ALNUM)
    parts = [re.escape(s[0])]
    for i in range(1, len(s)):
        if s[i] == " ":
            continue
        gap = s[i - 1] == " "
        before = s[i - 2] if gap else s[i - 1]      # _spaced は区切りの並びを空白 1 つにする
        joiner = (" " if gap else "") if latin.match(before) and latin.match(s[i]) else " ?"
        parts.append(joiner + re.escape(s[i]))
    head = f"(?<!{_LATIN_ALNUM})" if latin.match(s[0]) else ""
    tail = f"(?!{_LATIN_ALNUM})" if latin.match(s[-1]) else ""
    return re.search(head + "".join(parts) + tail, _spaced(quote)) is not None


def _resolved_span(span: EvidenceSpan, index: SegmentIndex) -> EvidenceSpan:
    """保存する根拠位置の segmentId を完全 ID にする（sourceSegmentIds と同じ形。位置はそのまま。§11.5）。

    LLM は短縮 ID で返す。短縮 ID のまま保存すると、「evidenceSpan.segmentId は sourceSegmentIds のどれか」が成り立たない。
    採用する項目は _check_evidence で解決できることを確かめ済み
    """
    full = index.resolve(span.segmentId)
    return span if full is None else span.model_copy(update={"segmentId": full})


def _check_evidence(ids: list[str], quote: str, span: EvidenceSpan, index: SegmentIndex) -> tuple[str, list[RejectionReason]]:
    """戻り値は (正規化済み quote, 却下理由)。ids は解決済みの完全IDであること。"""
    reasons: list[RejectionReason] = []
    # LLM には短縮IDを渡しているので、span 側も同じ解決を通す（§11.5）
    target = index.resolve(span.segmentId)
    if target is None or target not in ids:
        # 引用していないセグメントを根拠位置に指定させない
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    raw = index.raw_of(target)
    if raw is None:
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    if not (0 <= span.start < span.end <= len(raw)):
        return "", ["EVIDENCE_SPAN_MISMATCH"]
    if quote == "":
        return "", ["QUOTE_NOT_VERBATIM"]
    if quote not in raw:
        reasons.append("QUOTE_NOT_VERBATIM")          # 逐語一致しない＝本文にない文を引用した
    elif raw[span.start:span.end] != quote:
        reasons.append("EVIDENCE_SPAN_MISMATCH")      # 本文にはあるが位置指定が別の場所
    return normalize(quote), reasons


def _check_ids(ids: list[str], index: SegmentIndex, unresolved: list[str]) -> tuple[list[str], list[RejectionReason]]:
    if not ids:
        return [], ["SEGMENT_ID_EMPTY"]
    resolved: list[str] = []
    reasons: list[RejectionReason] = []
    for ref in ids:
        full = index.resolve(ref)
        if full is None:
            unresolved.append(ref)
            if "SEGMENT_ID_NOT_FOUND" not in reasons:
                reasons.append("SEGMENT_ID_NOT_FOUND")
        else:
            resolved.append(full)
    return resolved, reasons


def validate(draft: MeetingSummaryDraft, index: SegmentIndex) -> tuple[MeetingSummaryDraft, list[RejectedItem], list[str]]:
    """段 3〜7。戻り値は (採用分, rejected, unresolved ids)。

    決定事項・ActionItem は段階2（v4.0 §66.2）を通ったものだけを採用分に載せる。
    落ちた項目は rejected に入り、呼び出し側が「要確認」として利用者に提示する。
    MeetingSummary として確定するのはこの採用分だけである。
    """
    unresolved: list[str] = []
    rejected: list[RejectedItem] = []
    seen: set[tuple[str, str]] = set()      # 採用した項目だけを入れる。落ちた項目を入れると、同じ内容の後の正しい項目まで重複として落ちる

    topics: list[SummaryTopic] = []
    for t in draft.topics:
        ids, reasons = _check_ids(t.sourceSegmentIds, index, unresolved)
        key = ("topic", normalize(t.title))
        if key in seen:
            reasons.append("DUPLICATE")
        if reasons:
            rejected.append(RejectedItem(kind="topic", item=t.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            topics.append(SummaryTopic(title=t.title, description=t.description, sourceSegmentIds=ids))

    decisions: list[SummaryDecision] = []
    for d in draft.decisions:
        ids, reasons = _check_ids(d.sourceSegmentIds, index, unresolved)
        quote_norm, quote_reasons = _check_evidence(ids, d.quote, d.evidenceSpan, index)
        reasons.extend(quote_reasons)                               # 段階2（v4.0 §66.2）
        if not quote_reasons and not _supported_by(d.text, quote_norm):
            reasons.append("CLAIM_NOT_SUPPORTED")
        key = ("decision", normalize(d.text))
        if key in seen:
            reasons.append("DUPLICATE")
        if reasons:
            rejected.append(RejectedItem(kind="decision", item=d.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            decisions.append(SummaryDecision(text=d.text, sourceSegmentIds=ids, quote=d.quote,
                                             evidenceSpan=_resolved_span(d.evidenceSpan, index)))

    actions: list[SummaryActionItem] = []
    for a in draft.actionItems:
        ids, reasons = _check_ids(a.sourceSegmentIds, index, unresolved)
        quote_norm, quote_reasons = _check_evidence(ids, a.quote, a.evidenceSpan, index)
        reasons.extend(quote_reasons)
        # 担当者・期限は引用元セグメント全体ではなく quote に現れることを求める。
        # セグメント全体を根拠にすると、同じセグメントに出てくる別人の名前を
        # 担当者として書いた項目が通ってしまう（v4.0 §66.1 の典型的な失敗）
        # どちらも正規化前の quote で比べる（語・句の境目を見る。_name_in・_deadline_supported）。根拠位置で落ちた（quote_norm が空）なら quote を根拠にしない
        evidence = a.quote if quote_norm else ""
        if a.assignee and not _name_in(a.assignee, evidence):
            reasons.append("ASSIGNEE_NOT_IN_TRANSCRIPT")            # 段 4（v4.0 §63）
        if a.deadline and not _deadline_supported(a.deadline, evidence):
            reasons.append("DEADLINE_NOT_IN_TRANSCRIPT")            # 段 5
        if not quote_reasons and not _supported_by(a.task, quote_norm):
            reasons.append("CLAIM_NOT_SUPPORTED")
        key = ("action", normalize(a.task))
        if key in seen:
            reasons.append("DUPLICATE")                             # 段 6
        if reasons:
            rejected.append(RejectedItem(kind="actionItem", item=a.model_dump(), reasons=reasons))
        else:
            seen.add(key)
            actions.append(SummaryActionItem(task=a.task, assignee=a.assignee, deadline=a.deadline, sourceSegmentIds=ids,
                                             quote=a.quote, evidenceSpan=_resolved_span(a.evidenceSpan, index)))

    if not draft.summary.strip():                                   # 段 7
        raise BusinessValidationError("summary is empty")
    accepted = MeetingSummaryDraft(summary=draft.summary, topics=topics, decisions=decisions, actionItems=actions)
    return accepted, rejected, unresolved


def to_dict(obj: Any) -> dict[str, Any]:
    return obj.model_dump() if hasattr(obj, "model_dump") else dict(obj)
```

## 19.5 Map-Reduce `llm/map_reduce.py`

予算（`(num_ctx − 出力の分) × fill_ratio`）はトークンで数え、文字の種類ごとの多めの見積もり（`estimate_tokens`）で比べる：英字と空白は 3 文字で 1、日本語・数字・記号は 1 文字で 1。以前は「3 文字で 1 トークン」で数えていたが、日本語の文字起こしの行は 1 トークンあたり 1.4〜1.8 文字しか無く（Qwen2.5・Qwen3・Llama 3.1・Gemma 2 のトークナイザで 2026-12-28 に測った）、8,192 の `num_ctx` で 11,059 文字の窓は約 7,700 トークンになる。出力の 2,048 と合わせて超えるので、Ollama が入力を黙って切り、長い会議の決定事項が消えていた。直した見積もりは、同じ 4 つのトークナイザの実測の 1.05〜1.4 倍になる。引き換えに、日本語の会議は窓が 2〜3 倍に増え、要約の時間も延びる。Reduce の 1 回に入る区間の数も減る（8,192 の `num_ctx` で、話題 4・決定 2・作業 3 の区間の要約なら 2 つ、話題 6・決定 3・作業 5 なら 1 つも組めない）。組めなければ下のとおり LLM を通さずにつなぐので、項目の多い長い会議では、重複の統合と全体の要約文の書き直しが行われない。黙って切られて決定事項が消えるよりはよいとして受け入れる。実際の LLM での頻度は 2-f の実機確認で見る。難しい漢字や絵文字ばかりの文は 1 文字で 2 トークンを超えることがあり、その分は `fill_ratio`（0.6）の余裕で受ける。

Reduce の要求も、Map と同じ予算に収める。Reduce は指示文（`system_prompt` と `reduce_prompt`）も数える。全区間を 1 回でまとめると、長い会議では `num_ctx` を超え、Ollama が入力を黙って切る（切られた区間の決定事項が、エラーにならずに消える）。

* 隣り合う区間の要約を、予算に収まる組にまとめて縮約し、1 つの組に収まるまで段階を繰り返す（`group_partials`）。2 つ以上の組は 1 つに減るので、件数は段階ごとに必ず減る。組めなかった区間は、作り直さずに次の段階へ渡す。
* 隣り合うどの 2 つも 1 回に入らなければ、LLM を通さずにつなぐ（`concatenate_partials`）。要約の文章は統合されないが、項目と根拠は元のまま残る。予算を超えて送ることも、失敗（再試行しない `SCHEMA_VALIDATION`）にすることもしない。
* どの段階でも `sourceSegmentIds`・`quote`・`evidenceSpan` を元のまま引き継ぐよう指示する（`reduce_prompt`）。LLM が書き換えた項目は、最後の検証（§19.4 段 3・3a）が「要確認」に落とす。

```python
# minutes_local/llm/map_reduce.py
"""長い会議の分割（基本設計 §12.3）。窓が 1 つなら Reduce を省く。Reduce の入力が予算を超えるなら、段階を分けてまとめる。"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass

from ..jobs.retry import SchemaValidationError
from .prompts import map_prompt, reduce_prompt, system_prompt
from .provider import LLMRequest, SummaryProvider
from .schema import MeetingSummaryDraft, draft_json_schema
from .validate import parse_draft

OUTPUT_RESERVE_TOKENS = 2048
LETTERS_PER_TOKEN = 3        # 英字と空白。英文の実測は 4〜5 文字で 1 トークン
_LETTERS = re.compile(r"[A-Za-z \t\n]")


def estimate_tokens(text: str) -> int:
    """text のトークン数の多めの見積もり。英字と空白は 3 文字で 1、ほか（日本語・数字・記号）は 1 文字で 1 と数える。

    モデルのトークナイザは Ollama の API から使えないので、文字の種類で見積もる。少なく見積もると num_ctx を超え、Ollama が入力を黙って切る。
    Qwen2.5・Qwen3・Llama 3.1・Gemma 2 のトークナイザで数えると、文字起こしの行（日本語）は 1 トークンあたり 1.4〜1.8 文字で、この見積もりは
    実測の 1.05〜1.4 倍になる（2026-12-28）。難しい漢字や絵文字ばかりの文は 1 文字で 2 トークンを超えるので、その分は fill_ratio の余裕で受ける
    """
    letters = len(_LETTERS.findall(text))
    return len(text) - letters + math.ceil(letters / LETTERS_PER_TOKEN)


@dataclass(frozen=True)
class SynthesisResult:
    draft: MeetingSummaryDraft
    raw: str
    map_windows: int
    schema_retries: int


def split_windows(lines: list[str], max_tokens: int) -> list[list[str]]:
    """発話境界（行）で切る。1 行が max_tokens（estimate_tokens）を超えても分割しない。"""
    windows: list[list[str]] = []
    cur: list[str] = []
    size = 0
    for ln in lines:
        tokens = estimate_tokens(ln + "\n")
        if cur and size + tokens > max_tokens:
            windows.append(cur)
            cur, size = [], 0
        cur.append(ln)
        size += tokens
    if cur:
        windows.append(cur)
    return windows


def group_partials(partials: list[str], system: str, max_tokens: int) -> list[list[str]]:
    """隣り合う区間の要約を、指示文（system と reduce_prompt）を含めて max_tokens に収まる組にまとめる。1 つで超えるものは単独の組にする。"""
    groups: list[list[str]] = []
    for p in partials:
        if groups and estimate_tokens(system + reduce_prompt([*groups[-1], p])) <= max_tokens:
            groups[-1].append(p)
        else:
            groups.append([p])
    return groups


def concatenate_partials(partials: list[str]) -> MeetingSummaryDraft:
    """区間の要約を LLM を通さずにつなぐ。項目と根拠は元のまま残り、同じ内容の項目は検証（validate の DUPLICATE）が落とす。"""
    drafts = [parse_draft(p) for p in partials]
    return MeetingSummaryDraft(
        summary="\n".join(d.summary for d in drafts), topics=[t for d in drafts for t in d.topics],
        decisions=[x for d in drafts for x in d.decisions], actionItems=[a for d in drafts for a in d.actionItems],
    )


async def _generate_with_retry(provider: SummaryProvider, model: str, system: str, user: str,
                               num_ctx: int) -> tuple[MeetingSummaryDraft, str, int]:
    retries = 0
    temperature = 0.2
    while True:
        resp = await provider.generate(LLMRequest(model, system, user, draft_json_schema(), temperature, num_ctx))
        try:
            return parse_draft(resp.content), resp.content, retries
        except SchemaValidationError:
            if retries >= 1:
                raise
            retries += 1
            temperature = 0.0


async def synthesize(provider: SummaryProvider, model: str, language: str, transcript_text: str,
                     model_ctx_tokens: int, fill_ratio: float) -> SynthesisResult:
    lines = transcript_text.splitlines()
    max_tokens = max(int((model_ctx_tokens - OUTPUT_RESERVE_TOKENS) * fill_ratio), 200)
    windows = split_windows(lines, max_tokens)
    sys_p = system_prompt(language)
    num_ctx = model_ctx_tokens
    retries = 0

    if len(windows) == 1:
        draft, raw, r = await _generate_with_retry(provider, model, sys_p, map_prompt("\n".join(windows[0]), 0, 1), num_ctx)
        return SynthesisResult(draft, raw, 1, r)

    partials: list[str] = []
    for i, w in enumerate(windows):
        draft, raw, r = await _generate_with_retry(provider, model, sys_p, map_prompt("\n".join(w), i, len(windows)), num_ctx)
        retries += r
        partials.append(json.dumps(draft.model_dump(), ensure_ascii=False))
    # 全区間を 1 回でまとめると、長い会議では num_ctx を超え、Ollama が入力を黙って切る（切られた区間の決定事項が消える）。
    # 予算に収まる組ごとにまとめ、1 つの組に収まるまで繰り返す。2 つ以上の組は必ず 1 つに減るので、件数は段階ごとに減る
    while True:
        groups = group_partials(partials, sys_p, max_tokens) or [[]]     # 発言の無い会議（区間 0 件）も、空の入力で 1 回だけ生成する
        if len(groups) == len(partials):
            # どの隣り合う 2 つも 1 回に入らず、これ以上まとめられない。予算を超えて送らずにつなぐ
            draft = concatenate_partials(partials)
            return SynthesisResult(draft, draft.model_dump_json(), len(windows), retries)
        reduced: list[str] = []
        for g in groups:
            if len(g) == 1:
                reduced.append(g[0])       # 組めなかった区間は、作り直さずに次の段階へ渡す
                continue
            draft, raw, r = await _generate_with_retry(provider, model, sys_p, reduce_prompt(g), num_ctx)
            retries += r
            if len(groups) == 1:
                return SynthesisResult(draft, raw, len(windows), retries)
            reduced.append(json.dumps(draft.model_dump(), ensure_ascii=False))
        partials = reduced
```

## 19.6 モデル注記 `llm/caveats.py`

```python
# minutes_local/llm/caveats.py
"""基本設計 §12.6。モデル名のパターンで引く静的テーブル。実測で更新する。"""
from __future__ import annotations

import re

STT_CAVEATS: list[tuple[str, str]] = [
    (r"^(tiny|base)$", "STT: 日本語の固有名詞・数字の誤認識が多いモデルです。専門用語は用語リストに登録してください。"),
    (r"^(small|medium)$", "STT: 話者交代の直後の単語を落とすことがあります。"),
]
# 大きさの表記は全体で比べる（「13b」の「3b」、「27b」の「7b」に当てない。境目は hw/tiers.py の _LLM_SIZE と同じ）
LLM_CAVEATS: list[tuple[str, str]] = [
    (r"(?<![a-z0-9.])(1\.5b|3b)(?![a-z0-9])", "LLM: 担当者・期限の抽出精度が低く、除外率が高くなります。決定事項は要約より信頼できます。"),
    (r"(?<![a-z0-9.])(7b|8b)(?![a-z0-9])", "LLM: 長い会議では区間をまたぐ話題の統合が弱いことがあります。"),
]
GENERAL = "各項目の根拠（sourceSegmentIds）を必ず確認してください。"


def caveats_for(stt_model: str | None, llm_model: str | None) -> list[str]:
    out: list[str] = []
    for pat, msg in STT_CAVEATS:
        if stt_model and re.search(pat, stt_model):
            out.append(msg)
    for pat, msg in LLM_CAVEATS:
        if llm_model and re.search(pat, llm_model.lower()):
            out.append(msg)
    out.append(GENERAL)
    return out
```

---

# 20. ジョブハンドラ `jobs/handlers.py`

4 種のジョブの本体。ML 処理は `db.write()` の外で行い、結果の書き込みだけをトランザクションに入れる。

VAD・STT の音声の読み取りは、欠損・破損（`InvalidWavError`）だけでなく `OSError`（権限・I/O エラー・ディレクトリになっている等）も `_recover_unreadable_chunk` に渡し、確かめ直しても読めなければ `missing` にする。そのまま上げると `INTERNAL` として回数切れまで再試行し、Chunk は無事と記録されたままになる（ブラウザの再送で直せることが分からない）。打ち切り（`JobTimeoutError`）と枠が無いとき（`ReadSlotBusyError`）は `OSError` ではないので、従来どおり `missing` にせず再試行する。

ハンドラが作った後続のジョブ（VAD の transcribe、STT の merge、merge の要約）は、作ったトランザクションの中でイベントを確定し（`_created_job_events`）、コミットの後に `pending` で流す（`_publish_committed`）。コミットの後に DB を読み直さず、配信の失敗は記録だけして Runner へ伝えない（§13）。

```python
# minutes_local/jobs/handlers.py
"""vad_chunk / transcribe_chunk / merge_transcript / synthesize_minutes。"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
from collections.abc import Callable
from concurrent.futures import Future
from typing import TypeVar

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Job, Segment, SummaryVersion
from ..llm.caveats import caveats_for
from ..llm.map_reduce import synthesize
from ..llm.prompts import PROMPT_VERSION
from ..llm.schema import MeetingSummary, SummaryValidationReport
from ..llm.validate import SegmentIndex, validate
from ..merge.merger import format_for_llm, render_lines, run_merge
from ..merge.normalize import normalize
from ..stt.confidence import confidence
from ..stt.overlap import build_input, to_absolute
from ..stt.provider import STTRequest
from ..storage.files import InvalidWavError, read_pcm, sha256_hex
from . import pipeline
from .context import AppContext
from .events import jobs_event
from .retry import InvalidAudioError, JobTimeoutError, ModelMissingError, ProviderUnreachableError, ReadSlotBusyError, normalize_exception
from .runner import JobEvent, JobRunner
from .selection import may_overlap, refresh_llm, refresh_stt

log = logging.getLogger(__name__)

DEFAULT_LLM_CTX_TOKENS = 8192
# VAD・STT が音声を読めなかった後、書き込みロックの下で保存済みファイルを確かめ直す読み取りの上限（秒）。超えたら missing にせず TIMEOUT にする。
# 名前は VAD のままだが、確かめ直し（_recover_unreadable_chunk）と枠（_recheck_slots）は VAD と STT で共有する
VAD_RECHECK_TIMEOUT_S = 10.0
# 確かめ直しの読み取りは既定の executor（asyncio.to_thread。VAD・STT なども使う）ではなく、専用の上限付きのスレッドで行う。
# 打ち切った読み取りのスレッドは止められないので、終わるまで枠を占めたままにする。枠が無ければ読み取りを始めずに打ち切り扱いにする
# （取り外し中の記憶装置で止まった読み取りが積み重なり、共有の executor を使い切って他のジョブまで止めないため）
VAD_RECHECK_MAX_WORKERS = 2
# 読み取りのスレッドはデーモンにする（ThreadPoolExecutor は使わない）。ThreadPoolExecutor のワーカーは終了時に join されるので、
# 打ち切った後も止まったままの読み取りがあると、サーバーの終了（インタープリタの終了）がその読み取りを待って止まる。
# デーモンのスレッドは読むだけで何も書かないので、終了時に置き去りにしてよい。同時に動く数は _recheck_slots が抑える
_recheck_slots = threading.BoundedSemaphore(VAD_RECHECK_MAX_WORKERS)
# ジョブ（VAD・STT・圧縮）の最初の音声の読み取りの上限（秒）と枠。普段は 1 秒未満。読み取りはイベントループの外のデーモンのスレッドで行う（_read_off_loop）。
# 確かめ直し（VAD_RECHECK_* / _recheck_slots）とは枠を分ける。共有すると、普段の読み取りが確かめ直しの枠を埋める。
# 普段同時に読むのは Runner の数（max_concurrent_stt）まで（ハンドラは 1 つずつ読む）。Runner の本数は config.MAX_CONCURRENT_STT_LIMIT（4）までに
# 抑えてあり（settings テーブルの範囲外の値は with_overrides が捨てる）、この枠より小さい。枠が尽きるのは止まった読み取りが溜まったときだけ
# （そのときのジョブは読み取りを始めずに ReadSlotBusyError で、回数を使わずに待つ。STT が Overlap に使う前の Chunk の読み取りは待たずに Overlap なしで続ける）
CHUNK_READ_TIMEOUT_S = 30.0
CHUNK_READ_MAX_WORKERS = 8
_read_slots = threading.BoundedSemaphore(CHUNK_READ_MAX_WORKERS)
_T = TypeVar("_T")


def _sampled_for_stt(chunk: AudioChunk, ratio: float) -> bool:
    """無音と判定した Chunk を、判定の誤りを測るために STT に回すか（設定 vad_sampling_ratio。基本設計 §13.2）。0 なら回さず、1 ならすべて回す。
    乱数ではなく Chunk の ID で決める（VAD をやり直しても同じ結果になる）。"""
    return int(sha256_hex(chunk.id.encode())[:8], 16) < ratio * 2**32


async def handle_vad(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
    if ctx.vad is None:
        # モデル未配置：ブラウザ側の has_voice をそのまま採用し、vad_source は browser_rms のまま。
        # 例外を投げずに戻るので runner は processing_jobs.status を completed にし、§9.5 の
        # transcribe_chunk 生成へ進む。skipped は audio_chunks.stt_status 専用の値であり、
        # processing_jobs.status には存在しない（基本設計 §13.1）。
        # モデル配置を待って再試行する設定では、ここで ModelMissingError を投げて retrying にする。
        async with ctx.db.write() as conn:
            # lease が失効していれば書かない（基本設計 §9.3）。検査と書き込みは同じトランザクションで行う
            if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
                return None
            to_stt = chunk.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
            _, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn))
            events = _created_job_events(conn, created)
        _publish_committed(ctx, events)
        return None
    try:
        pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256), chunk.id)
    except (InvalidWavError, OSError) as e:   # 権限・I/O エラーも欠損・破損と同じ扱い。打ち切り・枠が無いとき（JobTimeoutError）は OSError ではないので通す
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    result = await asyncio.to_thread(ctx.vad.detect, pcm)
    async with ctx.db.write() as conn:
        # 失効した旧ワーカーが書くと、failed の vad ジョブを残したまま Chunk が進む。再試行の VAD は
        # 完了済みの Chunk を queued に戻し、transcribe ジョブは既存なので作り直されず止まる
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        # 既に適用済み（再試行で queued / completed の Chunk に来た）なら、VAD の値も書き換えない。
        # サンプリングで STT に回す無音の Chunk も、has_voice には VAD の判定（無音）を残す
        to_stt = result.has_voice or _sampled_for_stt(chunk, ctx.settings.vad_sampling_ratio)
        applied, created = pipeline.on_vad_completed(conn, chunk, to_stt, _stt_model_for(ctx, job.meeting_id, conn))
        if applied:
            repo.update_chunk(conn, chunk.id, has_voice=result.has_voice, server_vad_score=result.voiced_ratio,
                              vad_source="server_silero")
        events = _created_job_events(conn, created)
    # 作った transcribe はコミットの後に流す（handle_transcribe の merge と同じ。流さないと lease されるまでイベントに出ない）
    _publish_committed(ctx, events)
    return None


async def _recover_unreadable_chunk(ctx: AppContext, job: Job, chunk: AudioChunk, error: Exception) -> bytes:
    """ジョブ（VAD・STT）が Chunk の音声を読めなかった後の扱い。修復済みならその PCM を返し、そうでなければ例外を投げる。

    読めなければ（lease が現行なら）missing にして InvalidAudioError、確かめ直しを打ち切ったら missing にせず JobTimeoutError。
    missing と一緒にジョブも failed にする（repo.mark_job_unreadable）。Runner は、投げた例外から残りの記録（所要時間・計測値）を行う。
    lease が失効していれば何も書かずに InvalidAudioError（旧ワーカーの報告は finish_job の fencing が無視する）
    """
    repaired: bytes | None = None
    recheck_failure: str | None = None
    async with ctx.db.write() as conn:
        # 成功時と同じく、失効した旧ワーカーは Chunk を書かない（基本設計 §9.3）。例外はそのまま投げる。
        # 確かめずに missing にすると、失効した旧ワーカーが、修復済みで再試行中の Chunk を missing にしうる
        if repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            # 読めなかった後・このロックを取る前に再 PUT の修復（書き込みロックの下で書き戻す。§21.2）が入っていれば、
            # ファイルは無事。同じトランザクションで行を読み直して照合し、無事なら missing にせずジョブを続ける。
            # 確かめずに missing にすると、修復した Chunk を欠損と記録し、再試行しない INVALID_AUDIO でジョブが止まる
            current = repo.get_chunk(conn, chunk.id)
            # 読み取りは書き込みロックを持ったまま行う。修復も同じロックの下で書き戻すので、確かめてから missing を書くまでに
            # 割り込まない（行だけを読み直すのでは足りない。修復は同じパス・同じ sha256 で書き戻すことがある）。
            # 読み取りが止まる（取り外し中の記憶装置など）と、ロックを待つ書き込み（PUT・他のジョブ）がすべて止まるので、
            # VAD_RECHECK_TIMEOUT_S で打ち切る。打ち切ったら、無事かは分からないので missing にせず、ロックを手放してから
            # JobTimeoutError（TIMEOUT。Runner が再試行する）にする。読み取りのスレッドは止められないが、読むだけで何も書かない。
            # 止まったスレッドが共有の executor を埋めないよう、専用の上限付きのスレッドで読む（_recheck_stored_pcm）
            if current is not None:
                try:
                    repaired = await _recheck_stored_pcm(ctx, current)
                except TimeoutError as te:
                    recheck_failure = str(te) or f"stored audio recheck exceeded {VAD_RECHECK_TIMEOUT_S:.0f}s"
            if repaired is None and recheck_failure is None:
                repo.update_chunk(conn, chunk.id, save_status="missing")
                repo.mark_job_unreadable(conn, job.id, job.lease_owner or "", job.attempts, str(error))
                if job.job_type == "transcribe_chunk":
                    # この後に落ちると Runner の後続処理（on_job_failed）は走らない。Chunk が queued のままだと、除外しても merge が作られない
                    pipeline.on_transcribe_failed(conn, chunk)
    if recheck_failure is not None:
        raise JobTimeoutError(recheck_failure) from error
    if repaired is None:
        raise InvalidAudioError(str(error)) from error
    return repaired


def _read_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """保存済みの WAV を読み、sha256 まで照合する。読めなければ None（pipeline.chunk_file_intact と同じ規則：欠損・破損・OSError）。"""
    try:
        return read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256)
    except (InvalidWavError, OSError):
        return None


def _start_daemon_read(fn: Callable[[], _T], name: str) -> Future[_T]:
    """fn（音声の読み取り。_write_off_loop は書き込み）をデーモンのスレッドで始め、その結果を Future で返す。

    asyncio.wait_for の打ち切りで Future が取り消されたら（まだ始まっていなければ）読まずに終わる。
    fn の例外は Future に入れ、呼び出し側の await で投げ直す（握りつぶさない）。
    既定の executor（asyncio.to_thread）は使わない。止まった読み取りのスレッドが VAD・STT の to_thread を埋め、終了時の join でサーバーの停止も止める
    """
    future: Future[_T] = Future()

    def run() -> None:
        if not future.set_running_or_notify_cancel():
            return
        try:
            result = fn()
        except BaseException as exc:
            future.set_exception(exc)
            return
        future.set_result(result)

    threading.Thread(target=run, name=name, daemon=True).start()
    return future


async def _read_off_loop(fn: Callable[[], _T], what: str, slots: threading.BoundedSemaphore | None = None,
                         timeout_s: float | None = None) -> _T:
    """ジョブの音声の読み取り（sha256 の照合・復号を含む）を、イベントループの外のデーモンのスレッドで行う。

    ループで読むと、止まった記憶装置（取り外し中など）の読み取りが API・SSE・heartbeat まで止める。
    timeout_s（省略すれば CHUNK_READ_TIMEOUT_S）で打ち切って JobTimeoutError（TIMEOUT。Runner が再試行する）にする。無事か分からないので missing にしない。
    枠（slots。省略すればジョブの _read_slots、起動時の照合は sweeper._resume_read_slots、PUT・確定の確かめ直しと同期は routes_phase1._put_recheck_slots ほか）は読み取りのスレッドが実際に終わったときに返す。
    枠が無ければ読み取りを始めずに ReadSlotBusyError にする
    （枠が空くのを待たない。待つと、止まった読み取りが枠を占める間、待つ Runner も止まる）。ReadSlotBusyError は TIMEOUT として記録し、
    回数（max_attempts）を使わずに 5 分ごとに再試行する（ジョブのファイルを読んでいないので、無事なファイルのジョブを回数切れにしない）。
    確かめ直しの _recheck_stored_pcm の枠が無いときは回数を使う（そのジョブのファイルは最初の読み取りで読めなかった）。
    ただし handle_transcribe が Overlap に使う前の Chunk の読み取りは、打ち切りと同じく呼び出し側が捕まえて Overlap なしで続ける（再試行しない）。
    fn の例外（InvalidWavError・OSError）はそのまま投げ直す
    """
    slots = _read_slots if slots is None else slots   # 返す先を取った時点のものに固定する
    limit_s = CHUNK_READ_TIMEOUT_S if timeout_s is None else timeout_s
    if not slots.acquire(blocking=False):
        raise ReadSlotBusyError(f"chunk read skipped: all read workers are busy ({what})")
    try:
        future = _start_daemon_read(fn, "chunk-read")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    read = asyncio.wrap_future(future)
    try:
        done, _pending = await asyncio.wait({read}, timeout=limit_s)
    except BaseException:
        read.cancel()   # 呼び出し側の取り消し。読み取りのスレッドは止められないので、結果を捨てる
        raise
    if not done:
        # 上限の時点で終わっていなければ、その後に何で終わっても打ち切り（JobTimeoutError）にする。
        # 上限の後に Future の状態を見ると、直後に失敗で終わった読み取りの OSError（TimeoutError を含む）を投げ直し、
        # 呼び出し側の except OSError が打ち切りを読めないファイルとして確かめ直しへ進めてしまう
        read.cancel()   # 後から終わった結果・例外は捨てる（取り出されない例外の警告を出さない）
        raise JobTimeoutError(f"chunk read exceeded {limit_s:.0f}s: {what}")
    # 上限の前に終わった。読み取り自体の例外（InvalidWavError・OSError。ETIMEDOUT の TimeoutError も）はそのまま投げ直す
    return read.result()


async def _write_off_loop(fn: Callable[[], _T]) -> _T:
    """録音・控えの書き込みを、イベントループの外のデーモンのスレッドで行い、終わるまで待つ。書き込みロックの中で呼ぶ。

    ループで書くと、止まった記憶装置（取り外し中など）が、読み取りの API・SSE まで止める。読み取り（_read_off_loop）と違って上限を付けず、
    呼び出し側が取り消されても、終わるまで抜けない。書き込みのスレッドは止められないので、先に抜けてロックを手放すと、その間に削除・作り直しされた
    会議の場所へ、後からの rename が前の録音を置く。取り消しは、終わった後に伝える（取り消しは終わるまで何度も届きうるので、そのたびに待ち直す）
    """
    work = asyncio.wrap_future(_start_daemon_read(fn, "storage-write"))
    cancelled: asyncio.CancelledError | None = None
    while not work.done():
        try:
            await asyncio.wait({work})
        except asyncio.CancelledError as e:
            cancelled = e
    if cancelled is not None:
        if work.exception() is not None:      # 取り出さない例外の警告を出さず、記録に残す
            log.error("a write failed after its request was cancelled: %s", work.exception())
        raise cancelled
    return work.result()


async def _recheck_stored_pcm(ctx: AppContext, chunk: AudioChunk) -> bytes | None:
    """_read_stored_pcm を専用のスレッドで行い、VAD_RECHECK_TIMEOUT_S で打ち切る（TimeoutError）。

    枠（VAD_RECHECK_MAX_WORKERS）は読み取りのスレッドが実際に終わったときに返す。打ち切った後もスレッドが止まっている間は返さない。
    枠が無ければ読み取りを始めずに TimeoutError にする（呼び出し側は打ち切りと同じく missing にせず再試行に回す）。
    枠が空くのを待たない。枠が無いときも打ち切りと同じ JobTimeoutError（TIMEOUT）で、回数（max_attempts）を 1 回使う。
    回数を使わない待ちにすると、止まった読み取りが枠を占め続ける間、VAD ジョブが回数切れにならずに再試行を繰り返す
    （_read_off_loop の枠が無いとき（ReadSlotBusyError。回数を使わない）と違い、このジョブのファイルは最初の読み取りで読めなかった）
    """
    slots = _recheck_slots   # 返す先を取った時点のものに固定する
    if not slots.acquire(blocking=False):
        raise TimeoutError("stored audio recheck skipped: all recheck workers are busy")
    try:
        future = _start_daemon_read(lambda: _read_stored_pcm(ctx, chunk), "vad-recheck")
    except BaseException:
        slots.release()
        raise
    future.add_done_callback(lambda _f: slots.release())
    return await asyncio.wait_for(asyncio.wrap_future(future), VAD_RECHECK_TIMEOUT_S)


def _stt_model_for(ctx: AppContext, meeting_id: str, conn) -> str | None:  # type: ignore[no-untyped-def]
    m = repo.get_meeting(conn, meeting_id)
    if m is not None and m.stt_model_used:
        return m.stt_model_used
    return ctx.models.stt.name if ctx.models.stt else None


def _created_job_events(conn: sqlite3.Connection, job_id: str | None) -> list[JobEvent]:
    """ハンドラのトランザクションで作ったジョブのイベント（作っていなければ空）。Runner と同じく、書き込みトランザクションの中で読んで確定し、
    コミットの後に _publish_committed で流す（§13）。コミットの後に読み直すと、その失敗で pending のイベントが流れない"""
    return [] if job_id is None else JobRunner._job_events(conn, job_id)


def _publish_committed(ctx: AppContext, events: list[JobEvent]) -> None:
    """ハンドラが書き込みをコミットした後のイベントを流す。DB は読まない。

    配信の失敗を Runner へ伝えると、終わった試行が失敗として記録され再試行される（completed にした行も、lease が残っている間は retrying に戻る）。
    記録だけして続ける（購読側は再接続時の補完で追いつく。§13）。Exception だけを捕まえ、CancelledError は止めない
    """
    for meeting_id, event in events:
        try:
            ctx.events.publish(meeting_id, event)
        except Exception:
            log.exception("failed to publish a %s event after commit", event["type"])


async def handle_transcribe(ctx: AppContext, job: Job) -> str | None:
    with ctx.db.read() as conn:
        chunk = pipeline.job_of_chunk(conn, job)
        meeting = repo.get_meeting(conn, job.meeting_id)
        prev = repo.get_chunk_by_key(conn, chunk.meeting_id, chunk.source, chunk.sequence_no - 1)
    if meeting is None:
        raise InvalidAudioError("meeting missing")
    if ctx.models.stt is None:
        refresh_stt(ctx)   # 起動後に配置・取得したモデルを拾う。起動時の選定のままだと、再起動するまで待ち続ける
    model_name = job.model_name or meeting.stt_model_used or (ctx.models.stt.name if ctx.models.stt else None)
    if model_name is None:
        raise ModelMissingError("no STT model available")
    async with ctx.db.write() as conn:
        # lease の判定（Runner.allowed_types）の後に、使うモデル（上の refresh_stt）や LLM の選定が変わっていれば、実行中の要約と一緒に載るとは限らない。
        # 載らなければ始めずに待機へ戻す（試行回数も戻す）。要約が終わるまで lease されないので、取り直しは繰り返さない
        summary_running = repo.count_jobs(conn, None, "synthesize_minutes", ["leased", "processing"]) + ctx.summary_in_flight
        if summary_running > 0 and not may_overlap(ctx, [model_name]):
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        if job.model_name is None:
            # この後ワーカーごと落ちると失敗は報告されず、使ったモデルは行からも読めない。Sweeper が回数切れのときに見る（§14 _fail_exhausted）
            repo.record_attempt_stt_model(conn, job.id, job.lease_owner or "", job.attempts, model_name)
    compute = ctx.models.stt.compute_type if ctx.models.stt else "int8"
    device = ctx.models.stt.device if ctx.models.stt else "cpu"

    try:
        pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, chunk.local_path, chunk.sha256), chunk.id)
    except (InvalidWavError, OSError) as e:
        # VAD と同じく、lease の確認と修復の確かめ直しを通してから missing にする（_recover_unreadable_chunk）
        pcm = await _recover_unreadable_chunk(ctx, job, chunk, e)
    prev_pcm: bytes | None = None
    # Overlap は、前の Chunk の終わりが今の Chunk の始まりと一致するときだけ付ける（クライアントはどちらも同じフレームから同じ丸めで出すので、
    # 続いた音声なら一致する）。離れた音声をつなぐと、またいだセグメントの時刻が録音の無い区間に入り、離れた発話が 1 つの文になる
    if prev is not None and prev.end_offset_ms == chunk.start_offset_ms:
        # 前の Chunk は Overlap に使うだけ。読めなければ Overlap なしで続ける。前の Chunk の欠損はその Chunk のジョブが扱うので、
        # ここでは missing にしない（今の Chunk を missing にすると、読める音声の STT まで止まる）
        prev_chunk = prev   # lambda に渡す（mypy は外側の絞り込みを lambda の中へ持ち込まない）
        try:
            prev_pcm = await _read_off_loop(lambda: read_pcm(ctx.settings.data_dir, prev_chunk.local_path, prev_chunk.sha256),
                                            prev_chunk.id)
        except (InvalidWavError, OSError, JobTimeoutError) as e:   # 打ち切り・枠が無いとき（ReadSlotBusyError）も Overlap なしで続ける（待たない）
            log.warning("overlap skipped: previous chunk %s unreadable: %s", prev.id, e)

    th = ctx.settings.thresholds
    stt_input, prefix_ms = build_input(prev_pcm, pcm, th.overlap_ms)
    language = None if ctx.settings.language == "auto" else ctx.settings.language
    # 係数は実行デバイス（STTRequest.device）で選ぶ。区分で選ぶと、gpu_* でも CPU で走る Apple Silicon を GPU の上限で切る
    factor = th.stt_timeout_factor_cpu if device == "cpu" else th.stt_timeout_factor_gpu
    timeout_s = max(30.0, chunk.duration_ms / 1000 * factor)
    req = STTRequest(pcm=stt_input, model_name=model_name, compute_type=compute, device=device, models_dir=str(ctx.settings.models_dir),
                     language=language, beam_size=1 if ctx.models.tier == "cpu_only" else 5)
    try:
        result = await ctx.stt.transcribe(req, timeout_s)
    except asyncio.TimeoutError as e:
        timed_out = JobTimeoutError(f"stt timeout after {timeout_s:.0f}s")
        timed_out.stt_model = model_name       # 回数切れなら、Runner がこれより小さいモデルで続けられるかを決める（下と同じく、行からは読めない）
        raise timed_out from e
    except Exception as exc:
        # 推論に使ったモデルを失敗に付けて投げる。手動 STT のジョブは model_name が無く、Runner はどのモデルの失敗かを行から読めない
        # （OOM で落とすのはモデル 1 つにつき 1 段。_downgrade_stt）
        err = normalize_exception(exc)
        err.stt_model = model_name
        if err is exc:
            raise
        raise err from exc

    absolute = to_absolute(result.segments, chunk.start_offset_ms, prefix_ms)
    t = now_ms()
    segments = [
        Segment(id=repo.new_id(), meeting_id=chunk.meeting_id, chunk_id=chunk.id, source=chunk.source, segment_index=i,
                start_ms=a.start_ms, end_ms=a.end_ms, text=a.text, normalized_text=normalize(a.text),
                language=result.language, confidence=confidence(a.avg_logprob, a.no_speech_prob),
                no_speech_prob=a.no_speech_prob, created_at=t)
        for i, a in enumerate(absolute)
    ]
    async with ctx.db.write() as conn:
        # lease が失効していれば書かず、以降の集計と完了処理も行わない（基本設計 §9.3）。
        # 書いた件数では判定しない。無音で segments が空だと失効していても 0 件になり、旧ワーカーが Chunk を完了にしてしまう
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return model_name
        # この Chunk の結果を置き換える。撮り直し（STT の再実行など）では前の結果の segments が残っている。
        # INSERT OR IGNORE だけでは、件数や区切りが変わった新しい結果と古い行が混ざる（§14）
        current = repo.get_chunk(conn, chunk.id)
        # STT の再実行（§12 request_rerun_stt）は Chunk を pending に戻すが、前の行は消さない。merge を通った行があれば撮り直しと同じ扱い
        replaced = current is not None and (current.stt_status == "completed" or repo.has_merged_segments(conn, chunk.id))
        # まだ書き込んでいない実行中（leased / processing）の merge があれば、初めての完了（手動 STT。§21 transcribe_silent_chunk）でも staged に
        # 置く。その merge が版を上げるのと同じトランザクションで入れ替え、失敗して failed になっても、入れ替え待ちを見て作り直せる
        # （pipeline.rerun_merge_for_staged）。書き込みをコミットした merge は completed なのでここでは数えず、下の delete_finished_job で消して作り直す
        merge_running = repo.count_jobs(conn, chunk.meeting_id, "merge_transcript", ["leased", "processing"]) > 0
        if replaced or merge_running:
            # 前の結果は公開中の版（merged_version）に載っていることがある。ここで消すと、作り直す merge がコミットするまで
            # transcript からその区間が抜け、merge が失敗し続ければ抜けたままになる。新しい結果は staged_segments に置き、
            # 次の merge が版を上げるのと同じトランザクションで入れ替える（repo.promote_replacements）
            repo.stage_replacement(conn, chunk.meeting_id, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts, staged=True)
        else:
            # merge を通っていない行はどの版にも載っていない（merge は全 Chunk の完了後）ので、その場で置き換える
            repo.delete_segments_of_chunk(conn, chunk.id)
            repo.insert_segments(conn, segments, job_id=job.id, owner=job.lease_owner or "", attempts=job.attempts)
        # 前の結果で merge が終わっていれば、新しい結果は作り直す merge まで入れ替わらない。完了済みの merge ジョブを消し、
        # 下の on_transcribe_completed → ensure_merge_job で作り直して版を上げる（手動 STT と同じ。要約は自動では作り直さない）。
        # 初めての完了でも消す：手動 STT を受け付けた時点で実行中だった merge（transcribe_silent_chunk は消せない）が先に終わっていると、
        # 残した完了済みの行が一意制約で作り直しを止め、この Chunk は transcript に入らない
        merge_removed = repo.delete_finished_job(conn, chunk.meeting_id, "merge_transcript")
        # 会議のモデルが未記録のときだけ記録する。STT の前に読んだ meeting では決めない（その間に別のジョブの OOM で落としたモデルを
        # 元に戻し、残りの Chunk がまた OOM になる。Runner の _downgrade_stt）
        latest = repo.get_meeting(conn, chunk.meeting_id)
        if latest is not None and latest.stt_model_used is None:
            repo.update_meeting(conn, chunk.meeting_id, stt_model_used=model_name)
        repo.record_metric(conn, "stt_seconds", chunk.duration_ms / 1000, model_name=model_name, meeting_id=chunk.meeting_id)
        if result.model_load_ms:
            repo.record_metric(conn, "stt_model_load_ms", result.model_load_ms, model_name=model_name)
        if segments and current is not None and not current.has_voice:
            # 無音と判定した Chunk（サンプリングで STT に回したもの）に発話があった（基本設計 §13.2）
            repo.record_metric(conn, "vad_false_negative", 1, meeting_id=chunk.meeting_id)
        created = pipeline.on_transcribe_completed(conn, chunk)
        # ジョブも同じトランザクションで completed にする（要約と同じ。lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちて
        # 最後の試行の lease が切れると、Sweeper がコミット済みのジョブを failed にし、利用者が再試行か除外をするまで merge が作られない
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events = _created_job_events(conn, created)
        if merge_removed and created is None:
            # ほかの Chunk を待つので merge を作り直していない。今の全件を流し、消した merge を画面からも消す
            events.append((chunk.meeting_id, jobs_event(conn, chunk.meeting_id)))
    # 作った merge はコミットの後に流す。Runner の完了処理の ensure_merge_job は既存（一意制約）で None を返すので、
    # ここで流さないと lease されるまで pending の行がイベントに出ない
    _publish_committed(ctx, events)
    return model_name


async def handle_merge(ctx: AppContext, job: Job) -> str | None:
    async with ctx.db.write() as conn:
        # lease が失効していれば transcript も会議の状態も書かず、要約ジョブも作らない（基本設計 §9.3）。
        # 書くと failed の merge ジョブを残したまま transcript の版が進み、要約まで走る
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if repo.merge_is_blocked(conn, job.id):
            # lease の後に手動 STT を受け付けた。その Chunk を欠いた版を書かず、待機へ戻す（試行回数も戻す）。Chunk が終わるまで lease されない（repo.lease_job）
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return None
        report = run_merge(conn, job.meeting_id, ctx.settings.thresholds)
        created = pipeline.on_merge_completed(conn, job.meeting_id)
        # ジョブも同じトランザクションで completed にする（STT・要約と同じ。lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちて
        # Sweeper が merge を戻すと、同じ内容で版だけが進み、要約まで終えた会議が transcribed に戻る（要約ジョブは一意制約で作り直されない）
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
        events: list[JobEvent] = [(job.meeting_id, {"type": "transcript_version", "transcriptVersion": report.transcript_version})]
        # 完了にした行もここで流す。この後・Runner の完了の記録の前に終わった撮り直し・手動 STT は、completed のこの行を消して merge を作り直す
        # （repo.delete_finished_job）。消えた行の完了は Runner からは流れず、画面の merge が processing のまま残る
        committed = repo.get_job(conn, job.id)
        if committed is not None:
            events.append((job.meeting_id, {"type": "job", "job": committed.model_dump()}))
        # 作った要約も流す（handle_transcribe の merge と同じ。流さないと lease されるまでイベントに出ない）
        events += _created_job_events(conn, created)
    _publish_committed(ctx, events)
    return None


def _make_room_for_summary(ctx: AppContext, conn: sqlite3.Connection) -> bool:
    """選び直した LLM（ctx.llm_in_flight）で要約を始めてよいか。実行中の STT と一緒に載らなければ False。書き込みロックの中で呼ぶ。

    lease の判定（Runner.allowed_types）は選び直す前の LLM で行っている。載らず、STT も走っていなければ、待機中のワーカーが抱えるモデルを手放す
    （Runner._release_idle_stt_models と同じ。選び直す前の LLM なら重ねられたときは、まだ手放していない）
    """
    if may_overlap(ctx, repo.active_stt_models(conn, now_ms())):
        return True
    if repo.count_jobs(conn, None, "transcribe_chunk", ["leased", "processing"]) + ctx.stt_in_flight > 0:
        return False
    ctx.stt.release_models()
    return True


async def handle_summary(ctx: AppContext, job: Job) -> str | None:
    await refresh_llm(ctx)   # サーバーより後に起動した Ollama・後から pull したモデルを拾う（/api/tags を 1 回、期限 2 秒）
    llm_model = ctx.models.llm
    if llm_model is None:
        if not ctx.models.ollama_reachable:
            raise ProviderUnreachableError("ollama not reachable")
        if ctx.models.available_llm and ctx.settings.llm_model is None:
            # モデルはあるが、どれも目安が予算を超えるので自動では選ばない（§9 select_llm）。利用者が設定で指定すれば使う
            raise ModelMissingError("no installed LLM model fits the memory budget; select one in settings to use it anyway")
        raise ModelMissingError("no LLM model available")
    ctx.llm_in_flight.append(llm_model)      # 推論の間に選定が変わっても、STT と重ねてよいかをこの LLM でも決める（may_overlap）
    try:
        return await _summarize(ctx, job, llm_model)
    finally:
        ctx.llm_in_flight.remove(llm_model)


async def _summarize(ctx: AppContext, job: Job, llm_model: str) -> str | None:
    async with ctx.db.write() as conn:
        # LLM の選び直しを待つ間に lease を失っていれば、LLM を呼ばない。会議 ID だけで読むと、会議が削除されて同じ ID で作り直されたとき、
        # 前のジョブが別の録音の transcript を送る。検査・読み取り・版の控えは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return None
        if not _make_room_for_summary(ctx, conn):
            # 実行中の STT が終わるまで待機に戻す（試行回数も戻す）。STT が走っている間は lease されないので、取り直しは繰り返さない
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            pipeline.on_summary_deferred(conn, job.meeting_id)
            return None
        meeting = repo.get_meeting(conn, job.meeting_id)
        if meeting is None:
            raise InvalidAudioError("meeting missing")
        lines, gaps = render_lines(conn, job.meeting_id, meeting.transcript_version)
        seg_texts = {ln.segment_id: ln.text for ln in lines}
        # 合成に使う版をジョブの行へ控える。合成の途中でワーカーが落ちて lease が切れたとき、Sweeper が
        # この版と今の版を比べ、進んでいれば古い版に対する試行として回数に数えずに同じ行を戻す（§14 sweeper.sweep_once。§12.7）。
        # ハンドラの失敗は JobError.input_transcript_version で同じ比較をする（Runner._on_failure）
        repo.record_input_transcript_version(conn, job.id, job.lease_owner or "", job.attempts, meeting.transcript_version)
    text = format_for_llm(lines, gaps)
    th = ctx.settings.thresholds
    try:
        synth = await synthesize(ctx.llm, llm_model, ctx.settings.language, text, DEFAULT_LLM_CTX_TOKENS, th.llm_ctx_fill_ratio)
        index = SegmentIndex(seg_texts)
        accepted, rejected, unresolved = validate(synth.draft, index)
    except Exception as exc:
        # 合成・検証の失敗に、合成に使った transcript の版を付けて投げる。Runner の _on_failure が、失敗を記録する書き込み
        # トランザクションの中で今の版と比べ、進んでいれば failed にせず同じ行を pending に戻す（古い版に対する失敗。failed に
        # すると会議も failed になり、新しい版の要約ジョブは実行中のこの行が一意制約で先にあるので作られていない）。
        # 比較をここで別のトランザクションで行うと、比較の後・失敗の記録の前に merge が版を進めたとき failed になる。
        # CancelledError は捕まえない
        err = normalize_exception(exc)
        err.input_transcript_version = meeting.transcript_version
        if err is exc:
            raise
        raise err from exc
    total = len(synth.draft.topics) + len(synth.draft.decisions) + len(synth.draft.actionItems)
    t = now_ms()
    summary = MeetingSummary(
        **accepted.model_dump(), rejected=rejected, modelName=llm_model, promptVersion=PROMPT_VERSION,
        transcriptVersion=meeting.transcript_version, generatedAt=t,
        modelCaveats=caveats_for(meeting.stt_model_used, llm_model),
    )
    report = SummaryValidationReport(schemaValid=True, schemaRetries=synth.schema_retries, mapWindows=synth.map_windows,
                                     totalItems=total, rejectedItems=len(rejected), unresolvedSegmentIds=unresolved)
    async with ctx.db.write() as conn:
        # lease が失効していれば要約も会議の completed も書かない（基本設計 §9.3）。Sweeper が回数切れで failed にした後に
        # 書くと、failed のジョブと completed の会議が組になる。検査と書き込みは同じトランザクションで行う
        if not repo.lease_is_current(conn, job.id, job.lease_owner or "", job.attempts):
            return llm_model
        # 合成の間に merge（撮り直しの入れ替え・手動 STT の後）が transcript の版を進めていれば、古い版の要約を保存せず、
        # 会議も completed にしない（merge が transcribed にした状態のまま）。merge の on_merge_completed が作ろうとする要約ジョブは、
        # 実行中のこの行が一意制約（uq_summary_job）で先にあるので作られない。この試行を取り消して同じ行を pending に戻し、
        # 新しい版で合成し直す（まだ要約を保存していないので、§12.7 の「進んだ後の再生成」ではなく元の要求の続き）
        current = repo.get_meeting(conn, job.meeting_id)
        if current is not None and current.transcript_version != meeting.transcript_version:
            repo.requeue_job(conn, job.id, job.lease_owner or "", job.attempts)
            return llm_model
        version = repo.next_summary_version(conn, job.meeting_id)
        repo.insert_summary(conn, SummaryVersion(
            id=repo.new_id(), meeting_id=job.meeting_id, version=version, transcript_version=meeting.transcript_version,
            model_name=llm_model, prompt_version=PROMPT_VERSION, result_json=summary.model_dump_json(),
            raw_response_json=synth.raw, validation_json=report.model_dump_json(), generated_at=t,
        ))
        repo.update_meeting(conn, job.meeting_id, llm_model_used=llm_model)
        repo.record_metric(conn, "llm_schema_fail", synth.schema_retries, model_name=llm_model, meeting_id=job.meeting_id)
        pipeline.on_summary_completed(conn, job.meeting_id)
        # ジョブも同じトランザクションで completed にする（lease は Runner の finish_job が外す）。finish_job の前にワーカーが落ちても、
        # Sweeper はコミット済みの試行を回収しない。回収すると要約を作り直し（版が進んでいれば §12.7 の自動の再生成になる）、
        # 回数切れなら failed にする
        repo.mark_job_committed(conn, job.id, job.lease_owner or "", job.attempts)
    _publish_committed(ctx, [(job.meeting_id, {"type": "summary_version", "version": version})])
    return llm_model


HANDLERS = {
    "vad_chunk": handle_vad,
    "transcribe_chunk": handle_transcribe,
    "merge_transcript": handle_merge,
    "synthesize_minutes": handle_summary,
}
```

`raw_response_json` には LLM の生出力（`synth.raw`）をそのまま保存する。PII を含むためエクスポート対象外（基本設計 §8.7）。

---

# 21. API `api/`

## 21.1 共通ヘルパーとアプリ生成 `api/common.py` / `api/app.py`

ルータ群と `app.py` の循環 import を避けるため、エラー本文と `AppContext` 取得は `common.py` に置く。

```python
# minutes_local/api/common.py
"""ルータが共有するヘルパー。app.py を import しない。"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import Request

from ..jobs.context import AppContext
from ..storage.models_dir import WHISPER_MODELS

SETTING_LANGUAGES = ("ja", "en", "auto")
# 確定後（ジョブが作られた後）の会議の状態。STT の再実行はここでだけ受ける
POST_FINALIZE_STATUSES = ("transcribing", "transcribed", "summarizing", "completed", "failed")
# merge が 1 回以上終わっている状態。無音 Chunk の手動 STT はここでだけ受ける
MERGED_STATUSES = ("transcribed", "summarizing", "completed", "failed")


def error_body(code: str, error: str, detail: str | None = None) -> dict[str, str]:
    body = {"error": error, "code": code}
    if detail:
        body["detail"] = detail
    return body


def get_ctx(request: Request) -> AppContext:
    ctx = request.app.state.ctx
    if not isinstance(ctx, AppContext):
        raise RuntimeError("app context not initialised")
    return ctx


def same_directory(a: Path, b: Path) -> bool:
    """2 つのパスが同じディレクトリの実体を指すか。どちらかが無ければ、共有している録音も無いので False。"""
    try:
        return os.path.samefile(a, b)
    except FileNotFoundError:
        return False


def clean_settings(values: dict[str, Any]) -> str | None:
    """PUT /v1/settings の値を検査し、その場で整える。問題があれば理由（422 で返す）、なければ None。

    キーは settings テーブルの名前。stt_model / llm_model の空文字は「指定を外して自動選定に戻す」で、None に直す
    （リクエストの null は「変更しない」なので、外す手段が別に要る）。フェーズ固有のキーは呼び出し側が検査する。
    """
    for key in ("stt_model", "llm_model"):
        if isinstance(values.get(key), str) and values[key] == "":
            values[key] = None
    if "language" in values and values["language"] not in SETTING_LANGUAGES:
        return "language must be one of ja, en, auto"
    if values.get("stt_model") is not None and values["stt_model"] not in WHISPER_MODELS:
        return "sttModel must be one of " + ", ".join(WHISPER_MODELS)
    if values.get("llm_model") is not None and not values["llm_model"].strip():
        return "llmModel must not be blank"
    ratio = values.get("vad_sampling_ratio")
    if ratio is not None and not 0.0 <= ratio <= 1.0:
        return "vadSamplingRatio must be between 0 and 1"
    return None
```

```python
# minutes_local/api/app.py
"""FastAPI アプリ。Bearer 認証、CORS、エラー応答の統一、CSP ヘッダ、ブラウザアプリの配信。127.0.0.1 bind は __main__ が行う。"""
from __future__ import annotations

import hmac
import logging
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ..db.connection import is_storage_full
from ..jobs.context import AppContext
from .common import error_body

log = logging.getLogger(__name__)

CSP = (
    "default-src 'self'; connect-src 'self' http://127.0.0.1:43117 http://localhost:43117; "
    "worker-src 'self'; script-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
)

# Vite の開発サーバー（Phase 1 §31.1）。Phase 1 §12 が CORS を許可する唯一の配信元
DEV_ORIGIN = "http://127.0.0.1:5173"
CORS_METHODS = ["GET", "POST", "PUT", "DELETE"]
# Authorization を付ける要求はすべて preflight になる。If-Match はノートの楽観ロック（§21.3）
CORS_HEADERS = ["Authorization", "Content-Type", "X-Chunk-SHA256", "X-Chunk-Meta", "If-Match"]


def create_app(ctx: AppContext, token: str) -> FastAPI:
    from . import routes_jobs, routes_meetings, routes_models, routes_phase1, sse

    # API の仕様書は配らない（確認項目書 LG-09）。/v1/ の外なので認証が掛からず、openapi_url を残すと未認証で読める
    app = FastAPI(title="minutes-local", version=ctx.server_version, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ctx = ctx
    app.state.token = token

    @app.middleware("http")
    async def auth_and_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        # 認証が要るかは、ルータと同じ値で決める。request.url は Host ヘッダから組み立てるので、Host を検証しない版の Starlette では、
        # 細工した Host（「127.0.0.1/x?」）で /v1/ の外に見せられ、トークンなしで通る
        path: str = request.scope["path"]
        request.state.authenticated = _check_token(request, token)
        # OPTIONS（preflight）はトークンを運べないので認証しない（Phase 1 §12）
        if path.startswith("/v1/") and path != "/v1/health" and request.method != "OPTIONS" and not request.state.authenticated:
            return JSONResponse(error_body("UNAUTHORIZED", "invalid or missing token"), status_code=401)
        try:
            response = await call_next(request)
        except Exception as e:
            if is_storage_full(e):
                # DB の書き込みのディスク満杯。ファイルの書き込み（ENOSPC。各ルート）と同じく 507 にする（Phase 1 §12。500 だと満杯と分からない）
                log.error("database is full: %s %r", request.method, path)
                return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
            # ブラウザ側は応答本文を ApiErrorBody として読む（Phase 1 §12）。スタックトレースや既定の HTML を返さない。
            # 原因はサーバーのログにだけ残す。書くのはメソッドとパスまで（クエリ・ヘッダは書かない。パスは %r で改行を無害にする）
            log.exception("unhandled error: %s %r", request.method, path)
            return JSONResponse(error_body("INTERNAL", "internal server error"), status_code=500)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    # 後から足したミドルウェアが外側になる。CORS を最も外側に置き、401・422・500・507 にも CORS ヘッダを付ける。
    # 付いていないと、ブラウザは応答を読めず原因を NETWORK と区別できない
    app.add_middleware(CORSMiddleware, allow_origins=[DEV_ORIGIN], allow_methods=CORS_METHODS, allow_headers=CORS_HEADERS)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # FastAPI 既定の {"detail": [...]} ではなく、他のエラーと同じ形で返す
        return JSONResponse(error_body("VALIDATION", "invalid request"), status_code=422)

    app.include_router(routes_phase1.router)
    app.include_router(routes_meetings.router)
    app.include_router(routes_jobs.router)
    app.include_router(routes_models.router)
    app.include_router(sse.router)
    # ブラウザアプリ（`npm run build` の出力）の配信。ルータより後に置き、/v1/ を覆わない。
    # 認証は /v1/ だけに掛かる（アプリ本体に秘密はなく、トークンは利用者が画面で入力する）
    web = ctx.settings.web_dir
    if web is not None and (web / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app


def _same_token(candidate: str, token: str) -> bool:
    """バイト列で比べる。hmac.compare_digest は ASCII でない str に TypeError を投げ、認証の前に 500 になる。"""
    return hmac.compare_digest(candidate.encode("utf-8"), token.encode("utf-8"))


def _check_token(request: Request, token: str) -> bool:
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        return _same_token(header[7:].strip(), token)
    cookie = request.cookies.get("minutes_token")
    return cookie is not None and _same_token(cookie, token)
```

`create_app` が担う横断的な規則（すべて Phase 1 §12 の契約で、Phase 1 の実装 `minutes_local/phase1.py` と同じ挙動）:

| 規則 | 内容 | 理由 |
| --- | --- | --- |
| CORS | `http://127.0.0.1:5173`（Vite の開発サーバー、Phase 1 §31.1）だけを許可する。`CORSMiddleware` を認証ミドルウェアより**後に**足して最も外側に置く | 開発時のブラウザアプリは API と別オリジン。401・422・500・507 にも CORS ヘッダが付かないと、ブラウザは応答を読めず `NETWORK` と区別できない（Phase 1 のクライアントは `UNAUTHORIZED` を見てトークン再入力へ誘導する） |
| preflight | `OPTIONS` は認証しない | preflight は `Authorization` を運べない |
| 許可ヘッダ | `Authorization` / `Content-Type` / `X-Chunk-SHA256` / `X-Chunk-Meta` / `If-Match` | `If-Match` はノートの楽観ロック（§21.3）。足し忘れるとノート保存だけが preflight で落ちる |
| 認証の判定に使うパス | `request.scope["path"]`（ルータと同じ値）。`request.url` は使わない | `request.url` は Host ヘッダから組み立てる。Host を検証しない版の Starlette では、細工した Host で `/v1/` の外に見せられる |
| 検証エラー | `RequestValidationError` は `422 {"error": "invalid request", "code": "VALIDATION"}` | FastAPI 既定の `{"detail": [...]}` はブラウザ側の `isApiErrorBody` を通らない |
| DB のディスク満杯 | どのルートでも `507 INSUFFICIENT_STORAGE`（`db.connection.is_storage_full`。SQLite の `SQLITE_FULL` だけ）。トランザクションは巻き戻っているので、空きができれば同じ要求が通る | Phase 1 の契約（§12）。ファイルの書き込みの満杯（`ENOSPC`）は各ルートが `507` にする。`500` だと、ブラウザは満杯と分からない |
| 想定外の例外 | `500 {"error": "internal server error", "code": "INTERNAL"}`。詳細は本文に載せず、サーバーのログ（`minutes_local.api.app`、`ERROR`）にスタックトレースごと残す。ログに書く要求の情報はメソッドとパスだけ（クエリ・ヘッダは書かない。確認項目書 LG-04） | 本文に載せるとスタックトレースのパスや SQL が出る。どこにも残さないと、500 の原因を調べられない |
| API の仕様書 | `/openapi.json`・`/docs`・`/redoc` は配らない（404）。Phase 1 の実装と同じ | 認証は `/v1/` だけに掛かるので、配ると未認証で読める（確認項目書 LG-09） |
| アプリの配信 | `Settings.web_dir`（環境変数 `MINUTES_WEB_DIR`）に `index.html` があれば `/` で配信する。認証は `/v1/` だけ | 基本設計 §15。Phase 3 の LAN モードは同一オリジン配信を前提にする |

**配信元を切り替えるときの注意：** IndexedDB はオリジンごとに別なので、`http://127.0.0.1:5173`（開発サーバー）で録音した未確定の会議は `http://127.0.0.1:43117/`（サーバー配信）からは見えない。確定待ちの会議が残っている間は配信元を切り替えない。

トークンは `serve` が起動のたびに `rotate_token()` で作り直す（Phase 1 §4.3 の短命性。§22）。作り直すのは、データディレクトリのロック（`acquire_data_dir_lock()`）と待ち受けポートを確保した後で、どちらかに失敗したら（既存のサーバーが同じデータディレクトリで動いている、ポートが使用中など）トークンファイルに触れずに終了する。ロックは別のポートで起動した 2 つ目の `serve` が、動いているサーバーのトークンを作り直すのを防ぐ。`token` コマンドは現在の値を表示するだけで、作り直さない。

## 21.2 Phase 1 互換ルート `api/routes_phase1.py`

Phase 1 §12 の 5 エンドポイント。リクエスト／レスポンス形状は変更しない。

**検証規則は Phase 1 の実装（`minutes_local/phase1.py`）から緩めない。** Phase 1 のサーバーは実機確認（T4）を通した実装であり、ブラウザ側はその挙動を前提にしている。本実装が引き継ぐ規則：

| 対象 | 規則 | 違反時 |
| --- | --- | --- |
| `meetingId`（作成の本文、PUT・一覧・確定の URL） | `[A-Za-z0-9][A-Za-z0-9_-]{0,127}` に完全一致 | `422 VALIDATION`。**ファイルパスに使う値**なので、`..` を通すと `DELETE /v1/meetings/{id}`（§21.3）の `rmtree` がデータディレクトリの外側に届く |
| 作成の応答の `status` | Phase 1 の契約の値（`created` / `recording` / `finalizing` / `finalized`）だけを返す。確定後の会議は、処理がどこまで進んでいても（`transcribing`〜`failed`）`finalized`。今の状態は `GET /meetings/{id}` が返す | ―。確定の応答を受け取れなかった（応答の喪失・`meeting.json` の書き出しの失敗）ブラウザは、会議の登録からやり直して確定を再送する（Phase 1 §22）。起動時の回収（`resume_finalized`）が進めた会議も同じ。処理の状態をそのまま返すと、ブラウザは壊れた応答として扱い、冪等な確定の再送に届かないまま「確定待ち」で止まる |
| 作成の `meetingId` の重なり | 大文字小文字だけが違う ID の会議と、録音のディレクトリが同じ実体にならない（`_shares_recordings`。`DELETE` と同じ `samefile` で見る。同じ ID の再送は冪等） | `422 VALIDATION`。大文字小文字を区別しないファイルシステム（macOS・Windows の既定）では録音のディレクトリが同じになり、片方の `DELETE` がもう片方の録音を消す。区別するファイルシステムでは別のディレクトリなので、Phase 1 と同じく作れる |
| 作成の数値 | `sessionStartEpochMs` ≥ 0、`nativeSampleRate` > 0、`consentConfirmedAt` ≥ 0 | `422 VALIDATION` |
| PUT の URL | `source` は `mic` / `system`、`sequenceNo` ≥ 0 | `422 VALIDATION` |
| PUT のヘッダ | `Content-Type: audio/wav`、`X-Chunk-SHA256`（小文字 16 進 64 桁）、`X-Chunk-Meta` がすべて必須 | `422 VALIDATION` |
| WAV 本体 | PCM16 / mono / 16 kHz、データ長が 0 でなく偶数 | `422 VALIDATION` |
| `X-Chunk-Meta` | `meetingId` / `source` / `sequenceNo` が URL と、`sampleCount` が WAV と一致。`startOffsetMs` / `endOffsetMs` は整数で 0 ≤ start ≤ end。`vadScore` は有限の数、`hasVoice` は真偽値（どちらも必須。欠落を既定値で補うと、無音の Chunk まで文字起こしに回る）。`sha256` / `sizeBytes` / `sampleRate` / `channels` は載っていれば実体と一致 | `422 VALIDATION`。既定値で補わない（時刻がずれた transcript になる） |
| PUT の宛先の会議 | 本文を受け取る前に見た会議の行（世代 `generation`。§8）のまま。受け取った後と、書き込みロックを取った後に確かめ直す | 会議が無い・本文を受け取る間に削除されて同じ ID で作り直されたなら `404 NOT_FOUND`。登録すると、作り直した会議の本来の音声が後から `409` で断られる。作り直した後に**始まった**前の録音の PUT と確定は見分けられない（要求が持つのは会議 ID と、source・連番か件数だけ。§26 R8） |
| 登録済み Chunk の再送 | sha256 が同じでファイルも無事なら `200`。**ファイルが失われた・壊れていれば書き戻して `200`**（確定後の会議でも受け付ける）。照合（ロックの外）の後、書き込みロックの中で会議の世代・Chunk の行・ファイルの有無を確かめ直してから返す。ファイルが無事なら、ディレクトリを同期してから返す（`_sync_stored`。前の書き戻しが rename の後の同期に失敗していると、見えているファイルも電源断で失われうる。同期できなければ `500`、満杯なら `507`）。ロックの中の有無の確かめ直しと同期も、下の行の照合と同じ上限・枠で打ち切り、`500` を返す（行も `missing` の印も変えない）。ファイルが無事なのに `save_status` が `missing` なら（VAD・STT が読めなかったのが一時的だった）、`registered` に戻す。どちらでも、録音を読めずに `failed` になっていた VAD・STT を同じトランザクションで待機に戻し、コミットの後に `job` イベントを流す（§14） | sha256 が違えば `409 CONFLICT_HASH_MISMATCH`。照合の間に会議が削除された・作り直されたなら `404 NOT_FOUND`（`200` を返すと、ブラウザが手元の録音を消しうる） |
| 同じ番号の PUT の重なり | 登録の有無と sha256 の確かめ直し・ファイルの書き込み・行の登録を、同じ書き込みロックの中で行う（Phase 1 §12.1「同一 Chunk キーの並行 PUT はサーバー内で直列化する」）。内容が同じなら冪等（`200`。待つ間に会議が確定していても同じ。登録された行のファイルが無い・壊れていれば書き戻してから返す）。このときのファイルの照合はロックの中で全体を読むので、`PUT_RECHECK_TIMEOUT_S`（10 秒）で打ち切り、専用の枠（2 つ。止まった読み取りが終わるまで返さない）で行う（`_recheck_under_lock`）。止まった記憶装置（取り外し中など）の読み取りがロックを持ち続けると、ほかの PUT・ジョブの記録・lease の延長がすべて止まる。ロックの中の有無の確かめ直し（`pipeline.missing_chunk_files`）とディレクトリの同期（`_sync_stored`）も、PUT・確定のどちらでも同じ上限と枠で行う。1 つの要求で確かめ直しと同期が 1 回ずつなので、合わせても 20 秒で、ブラウザの期限（30 秒）に収まる。打ち切ったスレッドは止められず、ロックを手放した後も続くので、上限を付けるのは、読むだけの処理と、内容を変えず何度行っても同じ同期に限る。書き込み（`write_atomic`）には付けない（後から rename が起きると、削除された会議の録音を作り直し、後の修復を上書きする）。書き込みはイベントループの外のスレッドで行い、終わるまでロックを持ったまま待つ（`_store`・`handlers._write_off_loop`。要求が取り消されても、終わるまで手放さない）。止まった記憶装置では、ほかの書き込みは待つが、読み取りの API・SSE は止まらない | 打ち切ったとき・枠が無いときは `500`（ブラウザは再送する。無事か分からないので、成功も返さず、書き戻しもしない）。内容が違えば後の方が `409 CONFLICT_HASH_MISMATCH`。ロックの外でファイルを書くと、先に登録した行のファイルを後の PUT が上書きし、確定のときに破損とみなされる |
| 一覧（`GET …/chunks`） | 登録済みの行をすべて返す。`registered` は、録音のファイルがあり（`pipeline.missing_chunk_files`。有無だけを見る）、`save_status` が `missing` でないときだけ `true` | 録音だけが失われることがある（手で消した・記憶装置の故障など。削除の失敗では欠けない。§10.4）。行があるだけで `true` にすると、ブラウザの確定処理（Phase 1 §22）は送り直さずに登録済みとみなし、手元の録音が消えた後は直せない。`false` なら送り直しで直る。形は Phase 1 §12 のまま（`registered: false` は同 §12 の定義の範囲） |
| 確定の本文 | `expectedChunkCounts` のキーはちょうど `mic` と `system`、値は 0 以上 | `422 VALIDATION` |
| 確定の照合 | 件数一致に加え、source ごとの連番が `0..n-1` で連続し、登録済み Chunk に欠損・破損（ファイルなし・sha256 不一致）が 1 件もない | `409 CONFLICT_CHUNKS_MISSING` |
| 確定の対象 | 照合した会議の行（世代 `generation`）と Chunk の行（`id` と `sha256` の集合）のまま。照合は書き込みロックの外で行うので、確定のトランザクションの中で確かめ直す | 会議が削除された・同じ ID で作り直されたなら `404 NOT_FOUND`、Chunk の行が増えた・入れ替わったなら `409 CONFLICT_CHUNKS_MISSING` |
| 確定の録音 | 照合の後も全 Chunk のファイルが残っている（`pipeline.missing_chunk_files`。確定のトランザクションの中で、有無だけを見る。`PUT_RECHECK_TIMEOUT_S` で打ち切る） | `409 CONFLICT_CHUNKS_MISSING`（打ち切ったら `500`。確定しない）。照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける |
| 確定の前の同期 | 録音を載せているディレクトリ（source ごとに 1 つ）を、同じトランザクションの中で、`verified` にする前に同期する（`_sync_chunk_directories`。上限は、ディレクトリごとではなく全体で `PUT_RECHECK_TIMEOUT_S`） | 同期できない・打ち切ったなら `500`、満杯なら `507`。`verified` にも確定にもせず、ジョブも作らない。書き戻しが rename の後の同期に失敗した Chunk（PUT は `500`）も、ファイルは見えていて一覧では `registered: true` になるので、ブラウザは送り直さずに確定へ進む。確定の成功を見て手元の録音を消すと、電源断で両方を失う |
| `meeting.json` | 会議の作成時に書く。再送時はファイルがないときだけ書き直し、あればディレクトリを同期してから返す（Chunk の再送と同じ上限で打ち切り、`500` を返す。書き込みロックの外で重なるので、枠は分ける：`_reregister_sync_slots`）。確定時に確定値で上書きする。どの経路も DB の会議行から同じ形（`_meeting_json`、確定前の確定値は `null`）で書く。会議の行をコミットした後に、書き込みロックを取り直し、会議の世代が同じことを確かめてから書く（`_write_meeting_json`）。その間に会議が削除・作り直しされていれば書かない（書くと、消した録音のディレクトリを作り直すか、作り直した会議の控えを前の会議のものにする）。確定はコミット済みなので `200` のまま | ディスク不足は `507 INSUFFICIENT_STORAGE` |

Phase 2 で加えた挙動：`frameClockDriftMs` の保存（基本設計 §16.3.1。欠落・非数値・float にできない値は無視。`wallClockStartEpochMs` が無い・SQLite の INTEGER に収まらないときは、受け取った時刻（Chunk の `created_at` と同じ値）で記録し、Chunk の長さは足さない（足すと未来の時刻になる）。計測値のために録音の保存を止めない。`_sync_sample`）、`GET /v1/health` の `freeDiskBytes`（要求のたびに読む。読めなければ 0）、確定時のジョブ生成（§12）、`meeting_status` の通知。通知は**この要求が状態を進めたときだけ**流す（確定済み会議への再送で `transcribing` を流すと、`completed` の会議の画面が処理中へ戻る）。通知は `meeting.json` の書き出しより先に行う（書き出しが `507` で終わっても遷移はコミット済みで、再送では状態を進めないため通知の機会がなくなる）。Chunk が 0 件の会議も確定でき、vad ジョブがないので `on_finalized` がその場で merge を判定する（§12）。

```python
# minutes_local/api/routes_phase1.py
"""Phase 1 §12 の契約。変更禁止（基本設計 §2）。検証規則は Phase 1 の実装 `minutes_local/phase1.py` と同じにする（§21.2）。"""
from __future__ import annotations

import asyncio
import base64
import errno
import json
import math
import re
import shutil
import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from ..db import repo
from ..db.connection import now_ms
from ..db.models import AudioChunk, Meeting
from ..jobs import pipeline
from ..jobs.context import AppContext
from ..jobs.handlers import _read_off_loop, _write_off_loop
from ..storage.files import InvalidWavError, chunk_relative_path, parse_wav_header, sha256_hex, sync_directories, write_atomic
from .common import error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# meetingId はファイルパス（recordings/{meetingId}/…）に使うので形式を固定する。".." や区切り文字を通さない
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\Z")
SHA256_HEX = re.compile(r"[0-9a-f]{64}\Z")
# finalize 前の状態。これ以外の会議には新しい Chunk を足さず、確定値も書き換えない
OPEN_STATUSES = ("created", "recording", "finalizing")
# PUT と確定が、登録済みの録音を書き込みロックの中で確かめ直す読み取り（_recheck_under_lock）と、ディレクトリの同期（_sync_stored）の、1 回ごとの上限（秒）と枠。
# 上限はジョブの確かめ直し（handlers.VAD_RECHECK_TIMEOUT_S）と同じ。1 つの要求がロックの中で行うのは確かめ直しと同期の 1 回ずつなので、合わせても
# ブラウザの PUT・確定の期限（30 秒）より短い。普段はロックの中なので 1 件ずつ。枠はスレッドが終わるまで返らず、ジョブの枠とは分ける
PUT_RECHECK_TIMEOUT_S = 10.0
_put_recheck_slots = threading.BoundedSemaphore(2)
# 会議の登録の再送が行う同期の枠。ロックの外で重なるので、上の枠とは分け、ブラウザが同時に開く接続の数（6 本）より多くする
_reregister_sync_slots = threading.BoundedSemaphore(8)
_T = TypeVar("_T")


class CreateMeetingRequest(BaseModel):
    meetingId: str
    title: str
    sessionStartEpochMs: int = Field(ge=0)
    nativeSampleRate: int = Field(gt=0)
    consentConfirmedAt: int = Field(ge=0)


class FinalizeRequest(BaseModel):
    expectedChunkCounts: dict[str, int]
    endedAtEpochMs: int = Field(ge=0)
    totalAudioFrames: int = Field(ge=0)
    stopReason: Literal["manual", "mic_ended"] | None = None
    stopDetectedAtEpochMs: int | None = Field(default=None, ge=0, le=2**63 - 1, strict=True)  # SQLite INTEGER の上限（Phase 1 §12）

    @model_validator(mode="after")
    def validate_stop_observation(self) -> "FinalizeRequest":
        if (self.stopReason is None) != (self.stopDetectedAtEpochMs is None):
            raise ValueError("stopReason and stopDetectedAtEpochMs must be supplied together")
        return self


def _free_disk_bytes(ctx: AppContext) -> int:
    """いまの空き容量。要求のたびに読む（起動時の値のままだと、録音で減っても画面に出ない）。読めなければ hw.detect と同じく 0。"""
    try:
        return shutil.disk_usage(ctx.settings.data_dir).free
    except OSError:
        return 0


def _capabilities(request: Request) -> dict[str, Any]:
    ctx = get_ctx(request)
    hw, m, s = ctx.hardware, ctx.models, ctx.settings
    return {
        "service": "minutes-local", "version": ctx.server_version, "dataDir": str(s.data_dir),
        "freeDiskBytes": _free_disk_bytes(ctx),
        "gpu": {"available": hw.gpu.available, "name": hw.gpu.name, "vramBytes": hw.gpu.vram_bytes},
        "cpuCores": hw.cpu_cores, "totalMemoryBytes": hw.total_memory_bytes,
        "sttModel": m.stt.name if m.stt else None, "llmModel": m.llm, "maxConcurrentStt": m.max_concurrent_stt,
        "tier": m.tier,
        "availableSttModels": [
            {"name": n, "computeType": m.stt.compute_type if m.stt else "int8", "estimatedMemoryBytes": 0, "installed": True}
            for n in sorted(m.installed_stt)
        ],
        "availableLlmModels": [{"name": n, "parameterSizeB": None, "quantization": None, "estimatedMemoryBytes": None}
                               for n in m.available_llm],
        "ollamaReachable": m.ollama_reachable, "allowConcurrentSttAndLlm": m.allow_concurrent_stt_and_llm,
    }


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    body: dict[str, Any] = {"status": "ok", "service": "minutes-local"}
    if getattr(request.state, "authenticated", False):
        body["capabilities"] = _capabilities(request)
    return body


def _meeting_json(m: Meeting) -> bytes:
    """meeting.json（録音メタデータの控え、Phase 1 §13）。作成・再送・確定のどこで書いても同じ形にする。

    作成時の要求（req）から書くと、確定後に控えが失われて再送されたとき確定値のない控えに戻る。DB の会議行を正とする。
    """
    return json.dumps({
        "meetingId": m.id, "title": m.title, "sessionStartEpochMs": m.session_start_epoch_ms,
        "nativeSampleRate": m.native_sample_rate, "consentConfirmedAt": m.consent_confirmed_at,
        "endedAtEpochMs": m.ended_at, "totalAudioFrames": m.total_audio_frames,
        "stopReason": m.stop_reason, "stopDetectedAtEpochMs": m.stop_detected_at,
    }, ensure_ascii=False).encode()


def _shares_recordings(ctx: AppContext, conn: sqlite3.Connection, meeting_id: str) -> bool:
    """新しい会議の録音のディレクトリが、大文字小文字だけが違う ID の会議と同じ実体になるか。書き込みロックの中で呼ぶ。

    ID の比較だけで断ると、区別するファイルシステムで、録音が別々になる会議まで作れない。既にある会議のディレクトリが無ければ
    （控えを書けなかったなど）実体を比べられないので、作ってから比べる（会議の行はあるので、空でも余分なものにはならない）
    """
    for other in repo.list_case_variants(conn, meeting_id):
        directory = ctx.settings.recordings_dir / other.id
        directory.mkdir(parents=True, exist_ok=True)
        if same_directory(ctx.settings.recordings_dir / meeting_id, directory):
            return True
    return False


@router.post("/meetings")
async def create_meeting(req: CreateMeetingRequest, request: Request) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(req.meetingId):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    t = now_ms()
    m = Meeting(id=req.meetingId, title=req.title, status="recording", session_start_epoch_ms=req.sessionStartEpochMs,
                native_sample_rate=req.nativeSampleRate, consent_confirmed_at=req.consentConfirmedAt, created_at=t, updated_at=t)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, m.id) is None and _shares_recordings(ctx, conn, m.id):
            # 大文字小文字を区別しないファイルシステムでは、既にある会議と録音のディレクトリが同じになる（片方の削除がもう片方の録音を消す）
            return JSONResponse(error_body("VALIDATION", "meetingId differs only in case from an existing meeting"), status_code=422)
        created = repo.insert_meeting(conn, m)
        current = repo.get_meeting(conn, req.meetingId)
    assert current is not None
    # 録音メタデータの控え（Phase 1 §13）。作成時に書き、再送時はファイルが失われているときだけ書き直す
    # （finalize 後の再送で、確定値を持つ meeting.json を作成時の内容へ戻さない）
    rel = f"recordings/{current.id}/meeting.json"
    if created or not (ctx.settings.data_dir / rel).is_file():
        failed = await _write_meeting_json(ctx, current)
    else:
        failed = await _sync_stored(ctx, [rel], _reregister_sync_slots)
    if failed is not None:
        return failed
    # status は Phase 1 の契約の値（finalized まで）で返す。確定の応答を受け取れなかったブラウザは、登録からやり直して確定を再送する。処理の状態
    # （transcribing など）をそのまま返すと、壊れた応答として扱われて確定の再送に届かず、「確定待ち」のまま止まる。今の状態は GET /meetings/{id} が返す
    status = current.status if current.status in OPEN_STATUSES else "finalized"
    body = {"meetingId": current.id, "status": status, "dataPath": f"recordings/{current.id}"}
    return JSONResponse(body, status_code=201 if created else 200)


async def _store(write: Callable[[], object]) -> JSONResponse | None:
    """write（write_atomic など）をイベントループの外で行い、終わるまで待つ（_write_off_loop）。書き込みロックの中で呼ぶ。

    戻り値は返すべき失敗の応答（ディスク満杯）。書けたら None
    """
    try:
        await _write_off_loop(write)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _write_meeting_json(ctx: AppContext, meeting: Meeting) -> JSONResponse | None:
    """meeting の控え（meeting.json）を、今の行の内容で書く。会議の行をコミットした後に呼ぶ。戻り値は _store と同じ。

    コミットの後・書く前に、会議が削除・作り直しされうるので、書き込みロックを取り直して世代を確かめる。もう無ければ書かない（書くと、消した録音の
    ディレクトリを作り直すか、作り直した会議の控えを前の会議のものにする）。呼び出し側の操作はコミット済みなので、失敗にはしない
    """
    async with ctx.db.write() as conn:
        current = repo.get_meeting(conn, meeting.id)
        if current is None or current.generation != meeting.generation:
            return None
        return await _store(partial(write_atomic, ctx.settings.data_dir, f"recordings/{current.id}/meeting.json", _meeting_json(current)))


async def _sync_stored(ctx: AppContext, relative_paths: list[str], slots: threading.BoundedSemaphore | None = None) -> JSONResponse | None:
    """既にあるファイルを書き直さずに成功を返す前に、それらのファイルのディレクトリを data_dir まで同期する。

    前の書き込みが rename の後の同期に失敗していると（write_atomic が例外を上げ、500 を返した）、ファイルは見えていても電源断で失われうる。
    あることだけを見て成功を返すと、ブラウザは保存できたものとして手元の録音を消しうる。内容は rename の前に同期してある。
    戻り値は返すべき失敗の応答（ディスク満杯）。同期できたら None。止まった同期は _recheck_under_lock と同じく打ち切って JobTimeoutError を上げる
    （同期できたか分からないので、成功を返さない）。上限はディレクトリごとではなく全体で 1 回。slots を省略すれば書き込みロックの中の枠を使う
    """
    data_dir = ctx.settings.data_dir
    directories = dict.fromkeys((data_dir / p).parent for p in relative_paths)

    def sync() -> None:
        for directory in directories:
            sync_directories(directory, data_dir)
    try:
        await _read_off_loop(sync, "directory sync", _put_recheck_slots if slots is None else slots, PUT_RECHECK_TIMEOUT_S)
    except OSError as e:
        if e.errno == errno.ENOSPC:
            return JSONResponse(error_body("INSUFFICIENT_STORAGE", "disk full"), status_code=507)
        raise
    return None


async def _sync_chunk_directories(ctx: AppContext, chunks: list[AudioChunk]) -> JSONResponse | None:
    """Chunk の録音を載せているディレクトリ（source ごとに 1 つ）をすべて同期する。戻り値と失敗の扱いは _sync_stored と同じ。

    書き戻しの rename の後の同期に失敗した Chunk（PUT は 500）も、ファイルは見えていて、一覧では registered: true になる。ブラウザは
    送り直さずに確定へ進み、確定の成功を見て手元の録音を消しうるので、確定の側でも同期する
    """
    return await _sync_stored(ctx, [c.local_path for c in chunks])


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_meta(header: str, meeting_id: str, source: str, sequence_no: int, sample_count: int, sha: str, size: int) -> dict[str, Any]:
    """X-Chunk-Meta（Base64URL の JSON）を復号し、URL・WAV と食い違えば ValueError（→ 422）。

    メタデータは録音時刻の正なので、既定値で補わない。食い違ったまま登録すると transcript の時刻がずれる。
    """
    try:
        meta = json.loads(base64.urlsafe_b64decode(header + "=" * (-len(header) % 4)))
    except ValueError as e:      # binascii.Error / JSONDecodeError / UnicodeDecodeError はすべて ValueError の派生
        raise ValueError("invalid X-Chunk-Meta") from e
    if not isinstance(meta, dict):
        raise ValueError("metadata must be an object")
    if (meta.get("meetingId") != meeting_id or meta.get("source") != source
            or meta.get("sequenceNo") != sequence_no or meta.get("sampleCount") != sample_count):
        raise ValueError("metadata does not match URL or WAV")
    start, end = meta.get("startOffsetMs"), meta.get("endOffsetMs")
    if not _is_int(start) or not _is_int(end) or start < 0 or end < start:
        raise ValueError("invalid timing")
    # VAD の結果も既定値で補わない。hasVoice を True で補うと無音の Chunk まで文字起こしに回る（欠落は 422）
    score = meta.get("vadScore")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise ValueError("invalid vadScore")
    if not isinstance(meta.get("hasVoice"), bool):
        raise ValueError("invalid hasVoice")
    if (meta.get("sha256", sha) != sha or meta.get("sizeBytes", size) != size
            or meta.get("sampleRate", 16000) != 16000 or meta.get("channels", 1) != 1):
        raise ValueError("metadata does not match WAV")
    return meta


def _sync_sample(meta: dict[str, Any], duration_ms: int, received_at: int) -> tuple[int, float] | None:
    """同期誤差サンプル（基本設計 §16.3.1）の (記録時刻, ずれ)。記録しないなら None。received_at は受け取った時刻（Chunk の created_at と同じ値）。

    frameClockDriftMs は Phase 1 の ChunkTimingMetadata に後から足した optional フィールドなので、欠落や非数値は 422 にせず無視する
    （Phase 1 クライアントがそのまま Phase 2 サーバーに繋がる、§2 の後方互換）。計測値のために録音の保存を止めないので、
    float・SQLite INTEGER に収まらない値もここで除く（挿入で OverflowError になると、Chunk の登録ごと巻き戻って 500 になる）。
    """
    drift = meta.get("frameClockDriftMs")
    if isinstance(drift, bool) or not isinstance(drift, (int, float)):
        return None
    try:
        drift_ms = float(drift)
    except OverflowError:
        return None
    if not math.isfinite(drift_ms):
        return None
    wall_start = meta.get("wallClockStartEpochMs")
    if not _is_int(wall_start) or not -2**63 <= wall_start + duration_ms <= 2**63 - 1:
        return received_at, drift_ms      # 時刻が無い・使えない。受け取った時刻は録音の終わりより後なので、長さは足さない（足すと未来になる）
    return wall_start + duration_ms, drift_ms


@router.put("/meetings/{meeting_id}/chunks/{source}/{sequence_no}")
async def put_chunk(meeting_id: str, source: str, sequence_no: int, request: Request,
                    x_chunk_sha256: Annotated[str | None, Header()] = None,
                    x_chunk_meta: Annotated[str | None, Header()] = None) -> JSONResponse:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id) or source not in ("mic", "system") or sequence_no < 0:
        return JSONResponse(error_body("VALIDATION", "invalid chunk key"), status_code=422)
    if (request.headers.get("content-type") != "audio/wav" or x_chunk_sha256 is None
            or not SHA256_HEX.fullmatch(x_chunk_sha256) or x_chunk_meta is None):
        return JSONResponse(error_body("VALIDATION", "invalid chunk headers"), status_code=422)
    # この PUT が送られた先の会議。本文を受け取る間に削除され、同じ ID で作り直された会議に登録しないよう、受け取る前に控える
    with ctx.db.read() as conn:
        addressed = repo.get_meeting(conn, meeting_id)
    data = await request.body()
    try:
        header = parse_wav_header(data)
    except InvalidWavError as e:
        return JSONResponse(error_body("VALIDATION", "invalid wav", str(e)), status_code=422)
    sha = sha256_hex(data)
    if x_chunk_sha256 != sha:
        return JSONResponse(error_body("VALIDATION", "sha256 header mismatch"), status_code=422)
    try:
        meta = _validate_meta(x_chunk_meta, meeting_id, source, sequence_no, header.sample_count, sha, len(data))
    except ValueError as e:
        return JSONResponse(error_body("VALIDATION", str(e)), status_code=422)

    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        if meeting is None or addressed is None or meeting.generation != addressed.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        existing = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
    if existing is not None:
        if existing.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        # finalize と同じ照合（読めないファイルも欠損として修復へ進める。例外のまま 500 にしない）。sha256 の計算はスレッドで行う
        intact = await asyncio.to_thread(pipeline.chunk_file_intact, ctx.settings.data_dir, existing)
        # 照合（スレッド）の間に会議・Chunk が削除されていれば、登録済みと返さず、書き戻しもしない。削除は録音も行も書き込みロックの中で
        # 消すので、同じロックの下で確かめ直す（ブラウザは 200 を見て手元の録音を消しうる。消えた録音を作り直しもしない）
        async with ctx.db.write() as conn:
            latest = repo.get_meeting(conn, meeting_id)
            current = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
            if latest is None or latest.generation != meeting.generation or current is None or current.id != existing.id:
                return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
            # 修復：登録済みだがファイルが失われた・壊れた。確定後の会議でも受け付ける（finalize の 409 CONFLICT_CHUNKS_MISSING から
            # ブラウザが再送して回復する経路）。照合の後に録音だけが失われる（手で消した・記憶装置の故障など）こともあるので、有無はロックの中で見直す
            if not intact or await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, [current]), current.id):
                failed = await _restore_chunk_file(ctx, conn, current, data)
                if failed is not None:
                    return failed
            else:
                failed = await _sync_stored(ctx, [current.local_path])
                if failed is not None:
                    return failed
                if current.save_status == "missing":
                    # ファイルは無事（VAD・STT が読めなかったのは一時的だった・手動で戻された）。印だけ直す
                    repo.update_chunk(conn, current.id, save_status="registered")
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, current.id))
        _publish(ctx, restarted)
        return JSONResponse(_chunk_response(current), status_code=200)   # 冪等再送（基本設計 §11）
    if meeting.status not in OPEN_STATUSES:
        # 確定後の会議には新しい Chunk を足さない（登録済み Chunk の再送・修復は上で受け付け済み）
        return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)

    rel = chunk_relative_path(meeting_id, source, sequence_no)
    duration_ms = round(header.sample_count / 16)
    chunk = AudioChunk(
        id=repo.new_id(), meeting_id=meeting_id, source=source, sequence_no=sequence_no,  # type: ignore[arg-type]
        start_offset_ms=meta["startOffsetMs"], end_offset_ms=meta["endOffsetMs"],
        duration_ms=duration_ms, sample_count=header.sample_count, local_path=rel, size_bytes=len(data), sha256=sha,
        vad_score=float(meta["vadScore"]), has_voice=meta["hasVoice"], created_at=now_ms(),
    )
    sample = _sync_sample(meta, duration_ms, chunk.created_at)

    restarted = []
    async with ctx.db.write() as conn:
        # 読み取った後に会議が削除・確定された場合と、同じ番号の PUT が先に登録した場合に備え、書き込みロック下で確かめ直す
        latest = repo.get_meeting(conn, meeting_id)
        if latest is None or latest.generation != meeting.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        registered = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if registered is not None and registered.sha256 != sha:
            return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "chunk exists with different content"), status_code=409)
        if registered is None:
            if latest.status not in OPEN_STATUSES:
                return JSONResponse(error_body("CONFLICT_MEETING_FINALIZED", "meeting is already finalized"), status_code=409)
            # ファイルも同じロックの中で書く。外で書くと、内容の違う PUT が重なったとき、先に登録した行のファイルを後の PUT が上書きする
            failed = await _store(partial(write_atomic, ctx.settings.data_dir, rel, data))
            if failed is not None:
                return failed
        elif not await _recheck_under_lock(partial(pipeline.chunk_file_intact, ctx.settings.data_dir, registered), registered.id):
            # 待つ間に同じ内容が登録された。200 を返すのは録音があるときだけなので、無い・壊れていれば書き戻す（上の再送と同じ）
            failed = await _restore_chunk_file(ctx, conn, registered, data)
            if failed is not None:
                return failed
        else:
            # 上の再送と同じく、無事なら同期してから、印だけ直す
            failed = await _sync_stored(ctx, [registered.local_path])
            if failed is not None:
                return failed
            if registered.save_status == "missing":
                repo.update_chunk(conn, registered.id, save_status="registered")
        stored = repo.upsert_chunk(conn, chunk)
        if sample is not None:
            # 冪等再送で重複しないよう INSERT OR IGNORE（UNIQUE (meeting_id, source, sequence_no)）
            repo.insert_sync_sample(conn, meeting_id, source, sequence_no, *sample)
        if registered is not None:
            restarted = job_events(conn, pipeline.restart_unreadable_jobs(conn, registered.id))
    _publish(ctx, restarted)
    return JSONResponse(_chunk_response(stored), status_code=201 if stored.id == chunk.id else 200)


def _publish(ctx: AppContext, events: list[tuple[str, dict[str, Any]]]) -> None:
    """トランザクションの中で確定した job イベント（routes_jobs.job_events）を、コミットの後に流す。"""
    for target, event in events:
        ctx.events.publish(target, event)


async def _recheck_under_lock(check: Callable[[], _T], what: str) -> _T:
    """登録済みの録音が無事かを、書き込みロックの中で確かめ直す（check は、全体を読む照合か、ファイルの有無の確かめ）。

    ロックの中で読むのは、確かめてから応答・書き戻しをするまでに、削除や別の修復を割り込ませないため。読み取りが止まる（取り外し中の記憶装置など）と、
    ロックを待つ書き込み（ほかの PUT・ジョブの記録・lease の延長）がすべて止まるので、PUT_RECHECK_TIMEOUT_S で打ち切る。
    打ち切り・枠が無いときは JobTimeoutError のまま上げる：書き込みロックを手放して 500 になり、ブラウザが再送する。無事か分からないので、
    成功も返さず、壊れているとみなして書き戻しもしない（同じ記憶装置への書き込みも止まりうる）。
    打ち切ってもスレッドは止まらず、ロックを手放した後も続く。渡してよいのは読むだけの処理（と _sync_stored の同期）で、書き込み（write_atomic）は
    渡さない：後から rename が起きると、削除された会議の録音を作り直し、後の修復を上書きする（書き込みは、終わるまで待つ _store で行う）
    """
    return await _read_off_loop(check, what, _put_recheck_slots, PUT_RECHECK_TIMEOUT_S)


async def _restore_chunk_file(ctx: AppContext, conn: sqlite3.Connection, chunk: AudioChunk, data: bytes) -> JSONResponse | None:
    """登録済みの Chunk のファイルを、受け取った同じ内容（呼び出し側が sha256 の一致を確かめた）で書き戻す。書き込みロックの中で呼ぶ。

    戻り値は返すべき失敗の応答（ディスク満杯）。書き戻せたら None
    """
    failed = await _store(partial(write_atomic, ctx.settings.data_dir, chunk.local_path, data))
    if failed is None:
        repo.update_chunk(conn, chunk.id, save_status="registered")
    return failed


def _chunk_response(c: AudioChunk) -> dict[str, Any]:
    return {"meetingId": c.meeting_id, "source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256,
            "sizeBytes": c.size_bytes, "path": c.local_path, "registered": True}


@router.get("/meetings/{meeting_id}/chunks")
async def list_chunks(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    if not SAFE_ID.fullmatch(meeting_id):
        return JSONResponse(error_body("VALIDATION", "invalid meetingId"), status_code=422)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
    # 録音が無い Chunk（手で消した・記憶装置の故障など。行は残る）と、欠損・破損と記録した Chunk は registered: false で返す。ブラウザの確定処理は
    # この一覧で送り直す Chunk を決める。行があるだけで true にすると、送り直さないまま手元の録音を消し、直せなくなる
    gone = {c.id for c in await asyncio.to_thread(pipeline.missing_chunk_files, ctx.settings.data_dir, chunks)}
    return {"meetingId": meeting_id, "chunks": [
        {"source": c.source, "sequenceNo": c.sequence_no, "sha256": c.sha256, "sizeBytes": c.size_bytes,
         "registered": c.id not in gone and c.save_status != "missing"}
        for c in chunks]}


@router.post("/meetings/{meeting_id}/finalize")
async def finalize(meeting_id: str, req: FinalizeRequest, request: Request) -> Any:
    """Finalization Barrier のサーバー側：件数一致 + 連番の連続 + ファイル存在 + sha256 照合 → finalized → ジョブ生成。"""
    ctx = get_ctx(request)
    if (not SAFE_ID.fullmatch(meeting_id) or set(req.expectedChunkCounts) != {"mic", "system"}
            or any(v < 0 for v in req.expectedChunkCounts.values())):
        return JSONResponse(error_body("VALIDATION", "invalid finalize request"), status_code=422)
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, meeting_id)
        chunks = repo.list_chunks(conn, meeting_id)
    if meeting is None:
        return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    counts = {"mic": 0, "system": 0}
    missing: list[str] = []
    for c in chunks:
        # sha256 の計算はファイル全体を読むので、イベントループを塞がないようスレッドで行う（書き込みトランザクションの前）
        if not await asyncio.to_thread(pipeline.chunk_file_intact, ctx.settings.data_dir, c):
            missing.append(f"{c.source}/{c.sequence_no}")
            continue
        counts[c.source] += 1
    for source, expected in req.expectedChunkCounts.items():
        if counts.get(source, 0) != expected:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: have {counts.get(source, 0)}, expected {expected}",
                                           ", ".join(missing) or None), status_code=409)
        # 件数が合っていても連番に穴があれば確定しない（0,1,3 の 3 件を「3 件そろった」と扱わない）
        seqs = sorted(c.sequence_no for c in chunks if c.source == source)
        if seqs != list(range(len(seqs))):
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", f"{source}: sequence gap"), status_code=409)
    # 件数が期待と合っていても、登録済みで欠損・破損した Chunk があれば確定しない（期待より多く登録されていて、余りが壊れた場合）
    if missing:
        return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks", ", ".join(missing)), status_code=409)
    transitioned = False
    async with ctx.db.write() as conn:
        # 先に確定した値を正とする。書き込みロック下で確かめ直し、2 回目以降は更新しない
        current = repo.get_meeting(conn, meeting_id)
        # 照合の間に削除された会議を「確定した」と返さない。同じ ID で作り直された会議（世代が違う）も、照合した会議ではない。
        # Chunk 0 件の会議は下の Chunk の比較では見分けられないので、会議の行でも確かめる
        if current is None or current.generation != meeting.generation:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 確定するのは照合した Chunk の行だけ。件数で比べると、入れ替わった行を照合せずに確定する
        stored = repo.list_chunks(conn, meeting_id)
        if current.status in OPEN_STATUSES and {(c.id, c.sha256) for c in stored} != {(c.id, c.sha256) for c in chunks}:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "chunks changed during finalize"), status_code=409)
        # 照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける。書き戻しは同じロックの中なので、
        # ここではファイルが残っているかだけを見る（内容は照合済み。sha256 はロックの中で計算し直さない）
        gone = await _recheck_under_lock(partial(pipeline.missing_chunk_files, ctx.settings.data_dir, stored), meeting_id)
        if gone:
            return JSONResponse(error_body("CONFLICT_CHUNKS_MISSING", "missing or corrupted chunks",
                                           ", ".join(f"{c.source}/{c.sequence_no}" for c in gone)), status_code=409)
        # 見えているだけの録音を確定しない。修復も同じロックの中で書き戻すので、確かめた後に同期されていないファイルは増えない
        failed = await _sync_chunk_directories(ctx, stored)
        if failed is not None:
            return failed
        for c in chunks:
            repo.update_chunk(conn, c.id, save_status="verified")
        if current.status in OPEN_STATUSES:
            repo.update_meeting(conn, meeting_id, status="finalized", ended_at=req.endedAtEpochMs, total_audio_frames=req.totalAudioFrames,
                                stop_reason=req.stopReason, stop_detected_at=req.stopDetectedAtEpochMs)
            pipeline.on_finalized(conn, meeting_id)
            transitioned = True
        snapshot = repo.get_meeting(conn, meeting_id)
    # 状態の遷移はコミット済みなので、控えの書き出しより先に通知する。書き出しが 507 で終わると、
    # 再送は transitioned が False になり、この遷移を通知する機会がなくなる。
    # 再送（確定済み会議への 2 回目以降の POST）では状態を進めていないので通知しない。
    # 毎回 transcribing を流すと、completed の会議の画面が再送のたびに処理中へ戻る
    if transitioned and snapshot is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": snapshot.status})
    # コミット後に確定値から書き、meeting.json が DB より先行しないようにする。再送でも毎回書き直す（Phase 1 §12）
    if snapshot is not None:
        failed = await _write_meeting_json(ctx, snapshot)
        if failed is not None:
            return failed
    return {"meetingId": meeting_id, "status": "finalized", "registeredChunkCounts": counts}
```

`finalize` は冪等である。2 回目の呼び出しはジョブを生成せず、最初に確定した `ended_at` / `total_audio_frames` も書き換えない（書き込みロック下で `created` / `recording` / `finalizing` の会議だけを更新する。`transcribing` 以降の会議を `finalized` に戻さない）。Phase 1 はファイルの照合と確定を 1 つのトランザクションで行っていた。本実装は照合（sha256 の計算）を書き込みロックの外で行うので、確定のトランザクションの中で「照合した実体のままか」を確かめ直す：Chunk の行が増えた・入れ替わったなら 409、会議が削除された・同じ ID で作り直された（世代が違う）なら 404 を返す（確定したとは返さない）。ID・状態・件数だけを比べると、照合の間に作り直された別の録音を、照合しないまま元の要求の終了時刻で確定し、以後の Chunk の PUT を断ってしまう。Chunk 0 件の会議どうしは Chunk の比較では見分けられないので、会議の行でも比べる。行がそのままでも録音が欠けることがある（照合の後に、手で消された・記憶装置が故障した）ので、全 Chunk のファイルが残っているかもここで見て、欠けていれば 409 を返す。書き戻しは同じロックの中なので有無だけで足り、sha256 をロックの中で計算し直さない。`meeting.json` は書き込みトランザクションのコミット後に、DB に残った確定値（停止理由・検出時刻を含む）から書き出す。再送を含む成功した finalize のたびに書き直すので、書き出しに失敗しても再送で回復する（Phase 1 §12。Phase 3 §20.2 は Chunk 一覧も加えて同じ位置で書く）。確定後の会議への新しい Chunk の PUT は `409 CONFLICT_MEETING_FINALIZED` で拒否し、登録済み Chunk の冪等再送は受け付ける。再送でのファイルの照合も finalize と同じ `pipeline.chunk_file_intact()` で行い、読めないファイル（権限など）は 500 にせず欠損として書き戻す。照合は書き込みロックの外（スレッド）で行うので、応答は、ファイルが無事だったときも書き戻すときも、書き込みロック下で会議の世代と Chunk の行を確かめ直してから返し、照合中に削除されていれば `404` を返す（削除は録音と会議の行を同じロックの中で消す。§21.3。ロックの外で書くと、消えた録音を作り直す）。新しい Chunk の PUT も同じで、ロックを待つ間に会議が消えていれば、ファイルを書かずに `404` を返す。再送はジョブを作らないので、Phase 1 のサーバーで確定した会議（移行した DB に `finalized` のまま残る）は、`serve` の起動時に `sweeper.resume_finalized()` が `on_finalized` を呼んで回収する（§14・§22。`transcribing` に進めるので 2 回目の起動では拾わない）。回収の前に finalize と同じ規則（連番の連続と `pipeline.chunk_file_intact()`）でファイルを照合し、欠損・破損があれば `finalized` のまま残す（直せば次の起動で拾う）。

## 21.3 Phase 2 ルート `api/routes_meetings.py`

状態を書き換える操作は、前提を満たさない呼び出しを 4xx で断り、何も変えない（§23.8.3）。

| エンドポイント | 前提 | 満たさないとき | 理由 |
| --- | --- | --- | --- |
| `POST …/transcript/rerun` | 会議が確定後（`transcribing`〜`failed`）。`sttModel` は `null` か配置済みのモデル | 422 `VALIDATION` | 確定前に通すと会議が `transcribing` に進み、以後の Chunk の PUT が 409 になる（録音の保存が止まる）。未配置のモデルは、全 Chunk が `MODEL_MISSING` の待機に入り、前の版のまま transcript が進まない。受け付けたら、作り直したジョブの全件（`jobs`。§21.4）と、戻した状態（`transcribing`。`meeting_status`）を、この順でコミットの後に流す |
| `POST …/chunks/{source}/{seq}/transcribe` | 会議が merge 済み（`transcribed`〜`failed`）。Chunk の `stt_status` が `skipped` | 422 `VALIDATION`（Chunk がなければ 404） | `skipped` 以外には transcribe ジョブが既にあり（一意制約）、ジョブなしで `queued` にすると merge が永久に止まる。受け付けたら完了済みの merge ジョブを消し、STT の完了後に transcript の版が上がる。実行中の merge は消せないので、STT の完了時に `handle_transcribe` が結果を `staged_segments` に置くか（merge が実行中）、先に終わった merge を消して作り直させる（§14）。要約は自動では作り直さず、会議は `transcribed` に戻る。今のジョブの全件（作った transcribe を含み、消した merge を含まない）を、コミットの後に `jobs` で流す（§21.4） |
| `POST …/summary/regenerate` | transcript がある（会議が存在し、版が 1 以上）。要約が実行中（`leased` / `processing`）でない | 422 `VALIDATION`。何も変えず、イベントも流さない | 実行中の行を待機に戻しても LLM の推論は止まらない。行だけを見る排他（§13 `allowed_types`）が外れ、推論の途中で STT が始まり、同じ会議の要約も二重に走る。待機中（`pending`・`retrying`）と終わった要約は、すぐに始める待機に戻す。ワーカーが落ちて残った実行中の行は、Sweeper が lease 切れで回収する（§14）まで断る |
| `PUT /v1/settings` | `language` は `ja` / `en` / `auto`、`sttModel` は Whisper のモデル名、`vadSamplingRatio` は 0〜1（`common.clean_settings`） | 422 `VALIDATION`。1 つも保存しない | `sttModel` / `llmModel` の空文字は「指定を外して自動選定に戻す」。変更したら `refresh_stt` / `refresh_llm` で選定をやり直す（§13.1）。`vadSamplingRatio` は、以後に VAD が無音と判定した Chunk のうち STT にも回す割合（基本設計 §13.2。既定 0。`handlers._sampled_for_stt` が Chunk の ID で決めるので、やり直しても同じ Chunk が選ばれる） |
| `POST …/jobs/exclude-failed`（§21.4） | 会議が存在し、確定後（`transcribing`〜`failed`） | 404 `NOT_FOUND`。確定前は 422 `VALIDATION` | 会議を確かめないと外部キー違反で 500 になる。確定前に通すと、Chunk がまだ 1 件も無い録音中の会議に merge が作られて `transcribed` に進み、以後の Chunk の PUT が 409 になる。0 件で確定した会議の merge は `on_finalized` が作る（§12） |
| `DELETE /v1/meetings/{id}` | `If-Match` に会議の世代（`GET /meetings`・`GET /meetings/{id}` の `generation`）。会議が存在し、世代が同じ（または、その世代の会議の録音だけを消し終えていない）。録音（`recordings/{id}/`）を、大文字小文字だけが違う ID の別の会議と共有していない。録音のディレクトリがリンクでない | `If-Match` が無ければ 428 `VALIDATION`。会議が無い・世代が違えば 404 `NOT_FOUND`。共有していれば 422 `VALIDATION`。失敗したら 500 `INTERNAL`（空き容量が無ければ 507）で、**会議が残っていれば録音は 1 つも欠けておらず、会議が無ければ録音を消し終えていない** | 会議 ID だけで受けると、応答が失われて送り直した削除が、その間に同じ ID で作り直した会議の録音を消す。世代が違えば指した会議はもう無い（削除は済んでいる）ので 404 を返す。録音は取り消せないので、行の削除が確定してから消し始める（§10.4）。先に消し始めると、途中の失敗・中断で、残った会議の録音が欠け、ブラウザに控えの無い Chunk は二度と直せない。行を消した後に録音を消せなければ、消せたとは返さない（確認項目書 DL-01）。どちらの 500 も、同じ要求の送り直しでやり直せる（行が残っていれば最初から、無ければ録音の続きから）。録音だけが残ったものは、次の起動でも消す。`If-Match` は外部の値なので、退けた録音を探すときにパスへつながず、ある名前と比べる。録音が既に無いときは消せたものとして扱う。消せなかった理由はサーバーのログに残る（§21.1）。ディレクトリの共有は、作成時に断る（§21.2）ので、その検査より前からある行だけに起こる。実体が同じか（`samefile`）で見るので、大文字小文字を区別するファイルシステムでは断らない。作成の応答（Phase 1 §12 の契約）には世代を足さない |
| `GET …/summary?version=`・`POST …/chunks/{source}/{seq}/transcribe`・`PUT …/notes` の `lastAppliedSummaryVersion` | 番号は SQLite の INTEGER（64 ビット）に収まる（`SqliteInt`） | 422 `VALIDATION` | 収まらない整数を渡すと `OverflowError` で 500 になる |
| `PUT …/notes` | `If-Match` に今の revision（`GET …/notes` の値。ノートがまだ無ければ最初の番号で、ふつうは `0`） | 無ければ 428、0 以上の 10 進数でなければ 422（どちらも `VALIDATION`）。今の revision と違えば 409 `CONFLICT_HASH_MISMATCH` | 基本設計 §14 で必須。無い・読めないときに無条件の上書きとして通すと、別の画面の新しい保存を 409 なしで消し、競合の画面も出ない。`repo.put_notes` も revision を必須にし、無条件の上書きの経路を残さない。会議を削除すると、その会議の画面が使いうるどの番号よりも大きい番号を `retired_note_revisions` に控え（ノートを一度も保存していなくても控える）、同じ ID で作り直した会議のノートはそこから始める（`repo.notes_revision`。`GET` もその番号を返す。会議が無い間の `GET` は 404 で、番号を返さない：消した会議の画面がそれを自分の revision とみなし、作り直した会議の最初のノートとして保存できてしまう）。`0` から始めると、消した会議で待っていた保存が一致し、新しいノートを上書きするか、まだ空のノートに前の内容を入れて、新しい画面の最初の保存を 409 にする。反映した要約の版 `lastAppliedSummaryVersion` は、`null` なら消し（要約を反映していない内容）、省略なら前の値のまま残す（`model_fields_set` で見分ける。`null` を省略と同じに扱うと、要約を含まない内容に置き換えても前の版が残る） |

`GET …/transcript?version=` で読めるのは今の版（`meetings.transcript_version`）だけで、ほかの版は 404 `NOT_FOUND` にする。merge は残す行の `merged_version` を新しい版に付け替える（§18 `run_merge`）ので、前の版の行は残らない。空の一覧を 200 で返すと、発話の無い会議と区別できない。`version` を省略すれば今の版を返す（merge の前は版 0 で、空の一覧）。

```python
# minutes_local/api/routes_meetings.py
"""基本設計 §14 の会議・transcript・summary・notes・settings。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from ..db import repo
from ..jobs import pipeline
from ..jobs.events import jobs_event
from ..jobs.selection import refresh_llm, refresh_stt
from ..storage import deletion
from .common import MERGED_STATUSES, POST_FINALIZE_STATUSES, clean_settings, error_body, get_ctx, same_directory
from .routes_jobs import job_events

router = APIRouter(prefix="/v1")

# If-Match に載せるノートの revision（0 以上の 10 進数）。str.isdigit() は「²」も通し、int() は 4300 桁を超えると例外になる
REVISION = re.compile(r"[0-9]{1,18}")
# SQLite の INTEGER に収まる番号。収まらない int を渡すと OverflowError で 500 になる
SqliteInt = Annotated[int, Field(ge=-2**63, le=2**63 - 1)]


class RerunRequest(BaseModel):
    sttModel: str | None = None


class NotesPutRequest(BaseModel):
    blocknoteJson: Any
    lastAppliedSummaryVersion: SqliteInt | None = None


class SettingsPutRequest(BaseModel):
    language: str | None = None
    sttModel: str | None = None
    llmModel: str | None = None
    vadSamplingRatio: float | None = None


@router.get("/meetings")
async def list_meetings(request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        ms = repo.list_meetings(conn)
    return {"meetings": [{"meetingId": m.id, "title": m.title, "status": m.status, "createdAt": m.created_at,
                          "transcriptVersion": m.transcript_version, "generation": m.generation} for m in ms]}


@router.get("/meetings/{meeting_id}")
async def meeting_detail(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        chunks = repo.list_chunks(conn, meeting_id)
        stt_counts = repo.count_chunks_by_stt(conn, meeting_id)
        latest = repo.latest_summary(conn, meeting_id)
        drift = repo.sync_drift_percentiles(conn, meeting_id)      # 基本設計 §16.3.1
    return {
        "meetingId": m.id, "title": m.title, "status": m.status,
        "chunkCounts": {"mic": sum(1 for c in chunks if c.source == "mic"), "system": sum(1 for c in chunks if c.source == "system")},
        "sttStatusCounts": stt_counts, "transcriptVersion": m.transcript_version,
        "latestSummaryVersion": latest.version if latest else None,
        "sttModelUsed": m.stt_model_used, "llmModelUsed": m.llm_model_used, "syncDriftMs": drift,
        "generation": m.generation,      # DELETE の If-Match に使う
    }


@router.delete("/meetings/{meeting_id}", status_code=204)
async def delete_meeting(meeting_id: str, request: Request, if_match: Annotated[str | None, Header()] = None) -> Response:
    ctx = get_ctx(request)
    # If-Match（会議の世代。GET が返す）は必須。会議 ID だけだと、応答が失われて送り直した削除が、その間に同じ ID で作り直した会議の録音を消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    recordings_dir = ctx.settings.recordings_dir
    moved: Path | None = None      # 退けた録音の元の場所
    try:
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, meeting_id)
            if m is not None and m.generation == if_match:
                recordings = recordings_dir / meeting_id
                if any(same_directory(recordings, recordings_dir / v.id) for v in repo.list_case_variants(conn, meeting_id)):
                    # 大文字小文字だけが違う ID の会議と、録音のディレクトリを共有している（区別しないファイルシステム）。消すと、残る会議の録音も消える。
                    # 作成時に断る（routes_phase1 create_meeting）ので、ここに来るのはその検査より前からある行だけ
                    return JSONResponse(error_body("VALIDATION", "recordings are shared with a meeting whose id differs only in case"), status_code=422)
                # 録音を消し始めるのは、行の削除が確定した後（storage/deletion.py）。先に消し始めると、途中の失敗・中断で、残った会議の録音が欠ける。
                # 書き込みロックの中で退け、Chunk の PUT（登録・修復の書き込み）と重ねない
                repo.delete_meeting(conn, meeting_id)
                deletion.set_aside(recordings_dir, recordings, m.generation)
                moved = recordings
            elif not deletion.is_set_aside(recordings_dir, if_match) or repo.get_meeting_by_generation(conn, if_match) is not None:
                # 世代が違えば、指した会議はもう無い（削除は済んでいる）。録音だけを消し終えていなければ、下で続きを消す
                return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
    except BaseException:
        # 失敗（COMMIT の失敗を含む）で会議の行は残った。ロックは外れているが、ここまで await を挟まないので、ほかの要求・ジョブは割り込まない
        if moved is not None:
            deletion.put_back(recordings_dir, moved, if_match)
        raise
    # ここから先に失敗しても会議は残らない。500 を返し、録音は退けたまま残る（同じ要求の送り直しか、次の起動で消す）
    await ctx.db.flush()
    deletion.discard(recordings_dir, if_match)
    return Response(status_code=204)


@router.get("/meetings/{meeting_id}/transcript")
async def transcript(meeting_id: str, request: Request, version: int | None = None) -> Any:
    from ..merge.merger import render_lines
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        v = m.transcript_version
        if version is not None and version != v:
            # 読めるのは今の版だけ（run_merge は残す行の版を新しい版に付け替える）。空の一覧を 200 で返すと、発話の無い会議と区別できない
            return JSONResponse(error_body("NOT_FOUND", "transcript version not available"), status_code=404)
        segs = repo.list_segments(conn, meeting_id, merged_version=v)
        chunks = {c.id: c for c in repo.list_chunks(conn, meeting_id)}
        _, gaps = render_lines(conn, meeting_id, v)
    return {
        "meetingId": meeting_id, "transcriptVersion": v,
        "segments": [{"id": s.id, "source": s.source, "startMs": s.start_ms, "endMs": s.end_ms, "text": s.text,
                      "confidence": s.confidence, "language": s.language,
                      "chunkSequenceNo": chunks[s.chunk_id].sequence_no if s.chunk_id in chunks else -1,
                      "speakerId": s.speaker_id} for s in segs],
        "gaps": [{"source": g.source, "startMs": g.start_ms, "endMs": g.end_ms} for g in gaps],
    }


@router.get("/meetings/{meeting_id}/segments")
async def segments(meeting_id: str, request: Request, includeRejected: bool = False) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        segs = repo.list_segments(conn, meeting_id)
    if not includeRejected:
        segs = [s for s in segs if s.merged_version is not None]
    return {"meetingId": meeting_id, "segments": [s.model_dump() for s in segs]}


@router.get("/meetings/{meeting_id}/summary")
async def summary(meeting_id: str, request: Request, version: SqliteInt | None = None) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        s = repo.latest_summary(conn, meeting_id, version)
    if s is None:
        return JSONResponse(error_body("NOT_FOUND", "summary not found"), status_code=404)
    return {"meetingId": meeting_id, "version": s.version, "summary": json.loads(s.result_json),
            "validation": json.loads(s.validation_json)}


@router.post("/meetings/{meeting_id}/summary/regenerate", status_code=202)
async def regenerate(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None or m.transcript_version == 0:
            return JSONResponse(error_body("VALIDATION", "transcript not ready"), status_code=422)
        if not pipeline.request_regenerate_summary(conn, meeting_id):
            return JSONResponse(error_body("VALIDATION", "summary is already running"), status_code=422)
        jobs = [j for j in repo.list_jobs(conn, meeting_id) if j.job_type == "synthesize_minutes"]
        events = job_events(conn, [j.id for j in jobs])
    # コミットの後に流す（retry と同じ。流さないと、ほかのジョブが走っている間、開いている画面は completed のまま）
    for target, event in events:
        ctx.events.publish(target, event)
    return {"jobId": jobs[0].id if jobs else None}


@router.post("/meetings/{meeting_id}/transcript/rerun", status_code=202)
async def rerun(meeting_id: str, req: RerunRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと会議が transcribing に進み、以後の Chunk の PUT が「確定済み」の 409 になる
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        if req.sttModel is not None and req.sttModel not in ctx.models.installed_stt:
            # 未配置のモデルで作り直すと、全 Chunk が MODEL_MISSING の待機に入る（前の版のまま transcript が進まない）
            return JSONResponse(error_body("VALIDATION", "stt model is not installed"), status_code=422)
        n = pipeline.request_rerun_stt(conn, meeting_id, req.sttModel)
        restarted = repo.get_meeting(conn, meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # ジョブは行ごと作り直した（前の id はもう無い）。今の全件を 1 つのイベントで流し、画面のジョブを置き換えさせる（job イベントでは消えた id を伝えられない）
    ctx.events.publish(meeting_id, replaced)
    # 会議は transcribing に戻った。finalize と同じくコミットの後に流す（流さないと、開いている画面は最初のジョブが始まるまで前の状態のまま）
    if restarted is not None:
        ctx.events.publish(meeting_id, {"type": "meeting_status", "status": restarted.status})
    return {"jobsCreated": n}


@router.get("/meetings/{meeting_id}/notes")
async def get_notes(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            # 控えた revision（repo.delete_meeting）は返さない。消した会議の画面が自分の revision とみなし、作り直した会議の最初のノートとして保存できてしまう
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        n = repo.get_notes(conn, meeting_id)
        revision = repo.notes_revision(conn, meeting_id)
    if n is None:
        # 最初の保存はこの revision を If-Match に付ける。同じ ID の会議を前に削除していれば 0 ではない（repo.delete_meeting）
        return {"meetingId": meeting_id, "blocknoteJson": None, "revision": revision, "lastAppliedSummaryVersion": None}
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.put("/meetings/{meeting_id}/notes")
async def put_notes(meeting_id: str, req: NotesPutRequest, request: Request,
                    if_match: Annotated[str | None, Header()] = None) -> Any:
    ctx = get_ctx(request)
    # If-Match は必須（基本設計 §14）。無い・読めないときに無条件の上書きとして通すと、別の画面の新しい保存を 409 なしで消す
    if if_match is None:
        return JSONResponse(error_body("VALIDATION", "If-Match header is required"), status_code=428)
    if REVISION.fullmatch(if_match) is None:
        return JSONResponse(error_body("VALIDATION", "If-Match must be a revision number"), status_code=422)
    async with ctx.db.write() as conn:
        if repo.get_meeting(conn, meeting_id) is None:
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        # 反映した要約の版は、null なら消し、省略なら前の値のままにする
        n = repo.put_notes(conn, meeting_id, json.dumps(req.blocknoteJson, ensure_ascii=False), int(if_match), req.lastAppliedSummaryVersion,
                           keep_summary_version="lastAppliedSummaryVersion" not in req.model_fields_set)
    if n is None:
        return JSONResponse(error_body("CONFLICT_HASH_MISMATCH", "revision mismatch"), status_code=409)
    return {"meetingId": meeting_id, "blocknoteJson": json.loads(n.blocknote_json), "revision": n.revision,
            "lastAppliedSummaryVersion": n.last_applied_summary_version}


@router.post("/meetings/{meeting_id}/chunks/{source}/{sequence_no}/transcribe", status_code=202)
async def transcribe_silent_chunk(meeting_id: str, source: str, sequence_no: SqliteInt, request: Request) -> Any:
    """has_voice=0 の Chunk を手動で STT（基本設計 §13.2）。"""
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        c = repo.get_chunk_by_key(conn, meeting_id, source, sequence_no)
        if m is None or c is None:
            return JSONResponse(error_body("NOT_FOUND", "chunk not found"), status_code=404)
        if m.status not in MERGED_STATUSES:
            # merge の前（録音中・transcribing）は受けない。実行待ちの merge が、この Chunk の STT より先に走りうる
            return JSONResponse(error_body("VALIDATION", "transcript is not ready"), status_code=422)
        if c.stt_status != "skipped":
            # 対象は VAD が無音と判定した Chunk だけ。それ以外は transcribe ジョブが既にあり（一意制約）、
            # ジョブを作れないまま queued にすると、終端にならない Chunk が残って merge が永久に止まる
            return JSONResponse(error_body("VALIDATION", "chunk is not a skipped chunk"), status_code=422)
        job_id = repo.insert_job(conn, meeting_id, "transcribe_chunk", chunk_id=c.id)
        if job_id is None:
            return JSONResponse(error_body("VALIDATION", "chunk already has a transcribe job"), status_code=422)
        repo.update_chunk(conn, c.id, stt_status="queued", has_voice=True)
        # 完了済みの merge ジョブを消す。この Chunk の STT が終わると ensure_merge_job が作り直し、transcript の版が上がる。
        # 要約は自動では作り直さない（会議は transcribed に戻る。利用者が再生成を選ぶ）
        repo.delete_finished_job(conn, meeting_id, "merge_transcript")
        repo.record_metric(conn, "vad_manual_transcribe", 1, meeting_id=meeting_id)
        replaced = jobs_event(conn, meeting_id)
    # コミットの後に、今の全件を流す（rerun と同じ）。作ったジョブだけを流すと、消した merge の行が画面に残る（この STT が失敗すれば作り直されない）
    ctx.events.publish(meeting_id, replaced)
    return {"jobId": job_id}


@router.put("/settings")
async def put_settings(req: SettingsPutRequest, request: Request) -> Any:
    ctx = get_ctx(request)
    values = {k: v for k, v in {"language": req.language, "stt_model": req.sttModel, "llm_model": req.llmModel,
                                "vad_sampling_ratio": req.vadSamplingRatio}.items() if v is not None}
    error = clean_settings(values)      # 検査に通らなければ 1 つも保存しない
    if error is not None:
        return JSONResponse(error_body("VALIDATION", error), status_code=422)
    async with ctx.db.write() as conn:
        for k, v in values.items():
            repo.put_setting(conn, k, v)
    ctx.settings = ctx.settings.with_overrides(values)
    # モデルの指定を変えたら選定をやり直す（やり直さないと再起動するまで前のモデルで走る）
    if "stt_model" in values:
        refresh_stt(ctx)
    if "llm_model" in values:
        await refresh_llm(ctx)
    return {"updated": sorted(values)}
```

## 21.4 ジョブとモデル `api/routes_jobs.py` / `api/routes_models.py`

`retry` と `exclude-failed` は、変えたジョブを `job` イベントで流す（`retry` は `pending` に戻した行、`exclude-failed` は `cancelled` にした行と、それで作った merge）。流す行は書き込みトランザクションの中で読んで確定し、コミットの後に流す（§13 と同じ）。流さないと、別の画面は、ワーカーが拾うまで（ほかのジョブが走っている間）`failed` のままになる。待機に戻す処理は `pipeline.retry_failed_job` にあり、録音の修復の後の再開（§14・§21.2）も同じものを使う。画面は `updatedAt` の古い行を捨てるので、ジョブの状態を変える UPDATE と heartbeat は、`exclude-failed` を含めてどれも `updated_at` を `MAX(updated_at + 1, 今の時刻)` にし、時計が戻っても必ず進める（§8）。要約の再生成（`pending` に戻した行）と無音 Chunk の手動 STT（作った行。どちらも §21.3）も、同じ `job_events` で流す。

STT の再実行（§21.3）はジョブを行ごと作り直し、無音 Chunk の手動 STT（§21.3）は完了済みの merge を消すので、どちらも前の id が消える。`job` イベントは 1 件の今の状態しか伝えないので、会議の今のジョブの全件を `jobs` イベント（`jobs_event`。各行は `job` と同じ形）で流し、画面のジョブを置き換えさせる。1 つのイベントにまとめるのは、「消した」と 1 件ずつの `job` に分けると、長い会議（2 時間・2 系統で約 480 件）ででは購読のキューの上限（256 件。§13 `EventBroker`）を超え、接続を閉じてつなぎ直すことになるため。merge・要約の 1 行だけを消して作り直す経路（`repo.delete_finished_job`。撮り直しの完了の後の merge など）では流さない。会議単位のジョブは種別ごとに 1 行だけなので、画面は作り直した行を受けたときに前の行と入れ替える（ブラウザ側 §11 `putJobs`）。ただし、消したのに作り直せないとき（ほかの Chunk がまだ終わっていない。`handle_transcribe`・Runner の `_settled_events`・`sweep_once`）は、入れ替える行が届かないので、今の全件を流す。どちらが後に作られたかは `creationSeq`（`processing_jobs.creation_seq`）で決める。`updated_at` は、サーバーの時計が戻ると消えた前の行の方が新しくなる。番号は `AUTOINCREMENT` で振る（ふつうの `rowid` や最大値 + 1 では、一番新しい行を消して作り直したときに同じ番号を使い回す）。

```python
# minutes_local/api/routes_jobs.py
from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..db import repo
from ..jobs import pipeline
from .common import POST_FINALIZE_STATUSES, error_body, get_ctx

router = APIRouter(prefix="/v1")

STATUSES = ("pending", "leased", "processing", "retrying", "completed", "failed", "cancelled")


def job_view(j: Any) -> dict[str, Any]:
    return {"jobId": j.id, "creationSeq": j.creation_seq, "jobType": j.job_type, "status": j.status, "chunkId": j.chunk_id, "attempts": j.attempts,
            "errorClass": j.error_class, "lastError": j.last_error, "modelName": j.model_name,
            "durationMs": j.duration_ms, "updatedAt": j.updated_at}


def job_events(conn: sqlite3.Connection, job_ids: list[str]) -> list[tuple[str, dict[str, Any]]]:
    """流す job イベント（会議 ID, イベント）。書き込みトランザクションの中で読んで確定し、コミットの後に流す（Runner._job_events と同じ）。"""
    jobs = (repo.get_job(conn, job_id) for job_id in job_ids)
    return [(j.meeting_id, {"type": "job", "job": j.model_dump()}) for j in jobs if j is not None]


@router.get("/meetings/{meeting_id}/jobs")
async def list_jobs(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    with ctx.db.read() as conn:
        jobs = repo.list_jobs(conn, meeting_id)
    counts = dict.fromkeys(STATUSES, 0)
    for j in jobs:
        counts[j.status] += 1
    return {"meetingId": meeting_id, "jobs": [job_view(j) for j in jobs], "counts": counts}


@router.post("/jobs/{job_id}/retry")
async def retry(job_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        ok = pipeline.retry_failed_job(conn, job_id)
        events = job_events(conn, [job_id])
    if not ok:
        return JSONResponse(error_body("VALIDATION", "job is not failed"), status_code=422)
    # ワーカーが拾うまで待たせずに pending を流す（流さないと、ほかのジョブが走っている間、別の画面は failed のまま）
    for meeting_id, event in events:
        ctx.events.publish(meeting_id, event)
    return {"jobId": job_id, "status": "pending"}


@router.post("/meetings/{meeting_id}/jobs/exclude-failed")
async def exclude_failed(meeting_id: str, request: Request) -> Any:
    ctx = get_ctx(request)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, meeting_id)
        if m is None:
            # 確かめないと、merge ジョブの挿入が外部キー違反になり 500 を返す
            return JSONResponse(error_body("NOT_FOUND", "meeting not found"), status_code=404)
        if m.status not in POST_FINALIZE_STATUSES:
            # 確定前（録音中）に通すと、Chunk がまだ 1 件も無い会議に merge が作られて transcribed に進み、以後の Chunk の PUT が
            # 「確定済み」の 409 になる。0 件で確定した会議の merge は on_finalized が作る
            return JSONResponse(error_body("VALIDATION", "meeting is not finalized"), status_code=422)
        excluded, merge = pipeline.exclude_failed(conn, meeting_id)
        events = job_events(conn, [*excluded, *([merge] if merge is not None else [])])
    for target, event in events:
        ctx.events.publish(target, event)
    return {"meetingId": meeting_id, "excluded": len(excluded)}
```

```python
# minutes_local/api/routes_models.py
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..jobs.selection import refresh_llm, refresh_stt
from ..storage.models_dir import WHISPER_MODELS, download_file, prepare_whisper_download, publish_whisper_model, whisper_files
from .common import error_body, get_ctx

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1")

# CTranslate2 変換済みモデルの配布元。ファイル名はモデルごとに違う（storage/models_dir.py の whisper_files）
WHISPER_DOWNLOAD_BASE = "https://huggingface.co/Systran/faster-whisper-{name}/resolve/main/"


class DownloadRequest(BaseModel):
    kind: str          # "stt"
    name: str


@router.get("/models")
async def models(request: Request) -> Any:
    ctx = get_ctx(request)
    # 設定画面を開いた時点の状態を返す：後から手で配置したモデル、後から起動した Ollama を拾う（§13.1）
    refresh_stt(ctx)
    await refresh_llm(ctx)
    m = ctx.models
    return {
        "stt": [{"name": n, "installed": n in m.installed_stt, "selected": bool(m.stt and m.stt.name == n),
                 "recommended": bool(m.stt and m.stt.name == n)} for n in WHISPER_MODELS],
        "llm": [{"name": n, "selected": n == m.llm, "recommended": n == m.llm} for n in m.available_llm],
        "ollamaReachable": m.ollama_reachable,
        "downloads": ctx.downloads.view(),      # 取得の進行・結果（失敗の理由を含む）
    }


@router.post("/models/download", status_code=202)
async def download(req: DownloadRequest, request: Request) -> Any:
    """Zero External Data Egress の唯一の例外。明示操作でのみ呼ばれる（基本設計 §7.4）。会議データは送信しない。"""
    ctx = get_ctx(request)
    if req.kind != "stt" or req.name not in WHISPER_MODELS:
        return JSONResponse(error_body("VALIDATION", "unknown model"), status_code=422)
    if ctx.downloads.is_running(req.name):
        return {"accepted": True, "name": req.name}     # 同じモデルを取得中。二重に走らせない（同じ .part へ書き合う）
    models_dir, data_dir = ctx.settings.models_dir, ctx.settings.data_dir

    async def run() -> None:
        try:
            # 作業場所に全ファイルをそろえてから、まとめて置き換える。途中で失敗しても、配置済みのモデルは前のまま残る
            staging = await asyncio.to_thread(prepare_whisper_download, models_dir, req.name)
            for fname in whisper_files(req.name):
                await asyncio.to_thread(download_file, WHISPER_DOWNLOAD_BASE.format(name=req.name) + fname, staging / fname, root=data_dir)
            await asyncio.to_thread(publish_whisper_model, models_dir, req.name, data_dir)
        except Exception as e:  # noqa: BLE001 - 失敗（許可外のホストを含む）は状態として残し、GET /v1/models で見せる
            ctx.downloads.finish(req.name, str(e) or type(e).__name__)
            return
        try:
            refresh_stt(ctx)        # 取得したモデルを選定に入れる。MODEL_MISSING で待っているジョブは次の再試行で進む
        except Exception:  # noqa: BLE001 - モデルは置けているので取得は成功。結果を記録しないと、いつまでも取得中に見える
            log.exception("model %s was installed but reselecting the STT model failed", req.name)     # GET /v1/models がもう一度選び直す
        ctx.downloads.finish(req.name, None)

    ctx.downloads.start(req.name, run())
    return {"accepted": True, "name": req.name}
```

## 21.5 SSE `api/sse.py`

```python
# minutes_local/api/sse.py
"""GET /v1/meetings/{id}/events。event: に type、data: に JSON。"""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .common import get_ctx

router = APIRouter(prefix="/v1")
KEEPALIVE_S = 15.0


def format_event(event: dict[str, object]) -> str:
    return f"event: {event.get('type', 'message')}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.get("/meetings/{meeting_id}/events")
async def events(meeting_id: str, request: Request) -> StreamingResponse:
    ctx = get_ctx(request)

    async def stream() -> AsyncIterator[bytes]:
        # キューを直接待つ。subscribe()（非同期ジェネレータ）の __anext__() を wait_for で包むと、
        # タイムアウトのキャンセルでジェネレータが終わり、最初の keepalive の次の周回で接続が落ちる
        q = ctx.events.attach(meeting_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=KEEPALIVE_S)
                except asyncio.TimeoutError:
                    yield b": keepalive\n\n"
                    continue
                if ev is None:
                    break       # 購読があふれた。接続を閉じ、画面につなぎ直させて補完させる（EventBroker._end）
                yield format_event(ev).encode("utf-8")
        finally:
            ctx.events.detach(meeting_id, q)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
```

---

# 22. 起動処理 `bootstrap.py` と CLI `__main__.py`

```python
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
```

```python
# minutes_local/__main__.py
"""CLI：serve / token / doctor。"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

from .bootstrap import (UnsafeWindowsPythonError, acquire_data_dir_lock, bind_listen_socket, build_context, read_token,
                        require_windows_mkdir_acl, rotate_token)
from .config import NetworkDataDirError, settings_from_env
from .storage.deletion import settle_deletions
from .storage.models_dir import settle_whisper_downloads


def _cmd_token(args: argparse.Namespace) -> int:
    s = settings_from_env()
    token = read_token(s.token_path)
    if token is None:
        print("token file not found. Start the server once with `python -m minutes_local serve`.", file=sys.stderr)
        return 1
    print(token)
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    s = settings_from_env()
    ctx = asyncio.run(build_context(s))
    m, hw = ctx.models, ctx.hardware
    print(f"dataDir      : {s.data_dir}")
    print(f"sqlite       : {ctx.db.path}")
    print(f"tier         : {m.tier} (gpu={hw.gpu.name or 'none'}, vram={hw.gpu.vram_bytes}, cores={hw.cpu_cores})")
    print(f"stt          : {m.stt.name + '/' + m.stt.compute_type if m.stt else 'NOT AVAILABLE'} installed={sorted(m.installed_stt)}")
    print(f"vad          : {'silero' if ctx.vad else 'NOT INSTALLED (browser VAD only)'}")
    print(f"ollama       : {'reachable' if m.ollama_reachable else 'unreachable'} llm={m.llm}")
    print(f"concurrency  : stt={m.max_concurrent_stt} stt+llm={'yes' if m.allow_concurrent_stt_and_llm else 'no'}")
    ctx.stt.shutdown()
    ctx.db.close()
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    from .api.app import create_app
    from .jobs import sweeper
    from .jobs.handlers import HANDLERS
    from .jobs.runner import JobRunner

    # TLS が無いので 127.0.0.1 以外は、ロックもトークンも触る前に拒否する（トークンと録音が平文で LAN を流れる）。
    # LAN 共有は Phase 3 の --tls で許す。localhost などの名前も、解決先が loopback とは限らないので受けない
    if args.bind != "127.0.0.1":
        print(f"ERROR: --bind {args.bind} is refused; only 127.0.0.1 is allowed (LAN sharing with TLS is a Phase 3 feature). "
              "The token was not changed.", file=sys.stderr)
        return 2
    s = settings_from_env()

    async def main() -> int:
        # 同じデータディレクトリの serve は 1 つだけ。migrate より前に取り、取れなければ何も変えずに終わる
        # （別のポートで動いている既存のサーバーのトークンを作り直さない）
        lock = acquire_data_dir_lock(s.data_dir)
        if lock is None:
            print(f"ERROR: another server is using {s.data_dir}. The token was not changed.", file=sys.stderr)
            return 1
        try:
            return await run()
        finally:
            os.close(lock)

    async def run() -> int:
        settle_whisper_downloads(s.models_dir)      # 途中で落ちたモデルの取得の後始末（§10.2。モデルを選ぶ build_context より先）
        ctx = await build_context(s)
        try:
            sock = bind_listen_socket(args.bind, s.port)
        except OSError as e:
            # ポートの確保に失敗したらトークンを書き換えない（既存のサーバーが動いていれば、そのトークンが有効なまま）
            print(f"ERROR: cannot listen on {args.bind}:{s.port} ({e}). The token was not changed.", file=sys.stderr)
            ctx.stt.shutdown()
            ctx.db.close()
            return 1
        token = rotate_token(s.token_path)      # 起動のたびに作り直す（Phase 1 §4.3）。ブラウザは 401 を受けて再入力へ誘導する
        print(f"token: {token}")
        app = create_app(ctx, token)
        stop = asyncio.Event()
        with ctx.db.read() as conn:
            settle_deletions(conn, s.recordings_dir, lambda m: s.recordings_dir / m.id)     # 途中で落ちた会議の削除の後始末（§10.4）
        await sweeper.sweep_once(ctx.db, ctx.events)
        await sweeper.resume_finalized(ctx.db, s.data_dir)  # Phase 1 で確定した会議（移行した DB）のジョブを作る
        runners = [JobRunner(ctx, HANDLERS, i) for i in range(ctx.models.max_concurrent_stt)]
        tasks = [asyncio.create_task(r.run_forever()) for r in runners]
        tasks.append(asyncio.create_task(sweeper.run_forever(ctx.db, ctx.events, stop)))
        config = uvicorn.Config(app, host=args.bind, port=s.port, log_level="info")
        server = uvicorn.Server(config)
        try:
            await server.serve(sockets=[sock])
        finally:
            stop.set()
            for r in runners:
                r.stop()
            for t in tasks:
                t.cancel()
            ctx.stt.shutdown()
            ctx.db.close()
        return 0

    return asyncio.run(main())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m minutes_local")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--bind", default="127.0.0.1")
    p_serve.set_defaults(fn=_cmd_serve)
    sub.add_parser("token").set_defaults(fn=_cmd_token)
    sub.add_parser("doctor").set_defaults(fn=_cmd_doctor)
    args = parser.parse_args(argv)
    try:
        # データディレクトリに触れる前に、Windows で mkdir(mode=0o700) が ACL を締めない Python を断る（bootstrap.require_windows_mkdir_acl）
        require_windows_mkdir_acl()
        return int(args.fn(args))
    except (NetworkDataDirError, UnsafeWindowsPythonError) as e:
        # データディレクトリに何もしないまま終わる（ロック・ACL・トークン・DB に触れない）
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
```

データディレクトリは `create_data_dir` が作る（`acquire_data_dir_lock` と `build_context` の両方が呼ぶ）。作った後、それを載せている親も同期する。録音の書き込みが同期するのはデータディレクトリまで（§10.1）なので、しないと、初めての起動で保存の成功を返した録音ごと、電源断でディレクトリが消えうる。既にあっても毎回同期する（前の起動が、作った後の同期に失敗していることがある）。書き込めない祖先には何も作れないので飛ばす。読めない祖先（利用者の一覧を見せない `/home` など）を開こうとすると、起動できなくなる。

起動シーケンスと基本設計 §5.3 の対応：`_cmd_serve` は `--bind` が `127.0.0.1` 以外なら、何にも触らずに終了コード 2 で終わる（LAN 共有は Phase 3。確認項目 SE-01）。使うデータディレクトリがネットワーク上の場所（UNC パス・URL）なら、`settings_from_env` が拒否し（`MINUTES_DATA_DIR` に加え、それが無いときの既定＝Windows の `LOCALAPPDATA`・`XDG_DATA_HOME` から作るものも確かめる）、どのコマンドもデータディレクトリに触れずに終了コード 2 で終わる（作成・SQLite・icacls が SMB で外へ接続するため。§4.4）。Windows で `mkdir(mode=0o700)` が新しいディレクトリの ACL を締めない Python（3.11.10 より前・3.12.0〜3.12.3・3.13.0a1〜a6。版の番号が境目と同じ先行版の 3.11.10rc1・3.12.4rc1 も含む。CVE-2024-4030）でも、`main` が `require_windows_mkdir_acl` で同じくデータディレクトリに触れずに終了コード 2 で終わる（作成の瞬間から締まらず、`restrict_to_current_user` までの間、親の ACL のまま他の利用者から開ける。確認項目書 AU-02。Windows 以外は mode が効くので版を問わない）。続いてデータディレクトリのロックを取り（取れなければ migrate もトークンの作り直しもせずに終了）、途中で落ちたモデルの取得を片付け（`settle_whisper_downloads`。§10.2）、`build_context` が「migrate → HW 検出 → モデル配置確認 → Ollama 到達確認 → プール生成」を、`_cmd_serve` が「bind → token 表示 → 途中で落ちた会議の削除の後始末（`settle_deletions`。§10.4。録音を戻すことがあるので、録音を読む回収より先） → Sweeper 起動時実行 → 確定済みで止まった会議の回収（`resume_finalized`）」を担う。bind 失敗は uvicorn の例外で即終了する。

---

# 23. テストコード

## 23.1 環境とハーネス

| 項目 | 内容 |
| --- | --- |
| ランナー | pytest + pytest-asyncio（`asyncio_mode = "auto"`） |
| DB | `tmp_path` 配下のファイル SQLite（WAL と `RETURNING` を実際に使う） |
| Provider | `FakeSTTProvider` / `FakeVADProvider` / `FakeSummaryProvider` を `build_context` に注入。実モデル・実 Ollama は使わない |
| HTTP | `httpx.AsyncClient` + `ASGITransport`（サーバープロセスを立てない） |
| 合成音声 | 440Hz 正弦波（音声あり）と無音の PCM16 を `build_wav` で WAV 化 |
| パッケージ構成 | `minutes_local/` と各サブディレクトリ（`api`, `db`, `hw`, `jobs`, `llm`, `merge`, `storage`, `stt`, `vad`）に空の `__init__.py` を置く |

**ほかの Python の版で確かめる。** `scripts/verify-design-docs.sh` は、作業ディレクトリに仮想環境（`venv`）が無ければ Python 3.12 で作り、あればそれを使う。別の版では、その版の仮想環境を先に置いた作業ディレクトリを `VERIFY_DIR` で渡す。依存の導入・コードブロックの展開・pyflakes・pytest はスクリプトが同じように行い、Phase 2 に続けて Phase 3 の設計書も検証する。確かめる版は、`requires-python` の下限の系列（3.11.17）とリポジトリの `.venv` の版（3.14.7）。

```bash
(                                                      # どこで失敗しても 0 以外で終わる（|| break だと、ループの終了コードが 0 になる）
  for v in 3.11.17 3.14.7; do
    d=$(mktemp -d) || exit 1
    echo "作業ディレクトリ: $d"                          # 失敗したらここを調べる（消すのは成功したときだけ）
    uv venv --python "$v" "$d/venv" || exit 1          # 入っていない版は uv が取得する。失敗のまま続けると、スクリプトが 3.12 で作って通ってしまう
    "$d/venv/bin/python" --version || exit 1           # Python 3.11.17 / Python 3.14.7
    VERIFY_DIR="$d" scripts/verify-design-docs.sh server || exit 1
    rm -rf "$d"
  done
)
```

```python
# tests/conftest.py
from __future__ import annotations

import json
import math
import re
import struct
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.api.app import create_app
from minutes_local.bootstrap import build_context
from minutes_local.config import Settings
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.hw.tiers import SttCandidate
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.provider import LLMRequest
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.storage.files import build_wav, sha256_hex
from minutes_local.vad.fake_provider import FakeVADProvider

TOKEN = "test-token"
BASE = "http://127.0.0.1:43117"
CPU_HW = Hardware(gpu=GpuInfo(False, None, None, None), cpu_cores=4, total_memory_bytes=16 * 1024 ** 3, free_disk_bytes=10 * 1024 ** 3)


def sine_pcm(seconds: float, freq: float = 440.0, amplitude: float = 0.3) -> bytes:
    n = int(seconds * 16000)
    return struct.pack(f"<{n}h", *(int(amplitude * 32767 * math.sin(2 * math.pi * freq * i / 16000)) for i in range(n)))


def silence_pcm(seconds: float) -> bytes:
    return b"\x00\x00" * int(seconds * 16000)


def _reduced_summary(partials: list[dict[str, Any]]) -> dict[str, Any]:
    """区間ごとの要約（Reduce の入力）を 1 つにまとめる。根拠はそのまま引き継ぎ、同じ内容の項目は先のものだけを残す。"""
    def merged(field: str, key: str) -> list[dict[str, Any]]:
        first: dict[str, dict[str, Any]] = {}
        for item in (item for p in partials for item in p[field]):
            first.setdefault(item[key], item)
        return list(first.values())
    return {"summary": "テスト会議の要約", "topics": merged("topics", "title"), "decisions": merged("decisions", "text"),
            "actionItems": merged("actionItems", "task")}


def valid_summary_response(req: LLMRequest) -> str:
    """transcript 中の [seg:xxxxxxxx] を根拠として引用する、検証を通る応答。Reduce の要求には、区間の要約の根拠を引き継いで返す。"""
    # Reduce の入力は transcript の行ではなく区間の要約の JSON（prompts.reduce_prompt）。[seg:…] を探すと根拠が空になり、全項目が検証で落ちる
    partials = re.findall(r"^--- 区間 \d+ ---\n(.*)$", req.user, re.MULTILINE)
    if partials:
        return json.dumps(_reduced_summary([json.loads(p) for p in partials]), ensure_ascii=False)
    # 段階2（v4.0 §66.2）を通すには、逐語引用とその位置まで揃える必要がある。
    # 本文を伴わないダミー応答にすると検証が素通りし、回帰テストの意味がなくなる
    hits = re.findall(r"\[seg:([0-9a-f]{8,12})\]\s*(.*)", req.user)
    first = hits[:1]
    ids = [h[0] for h in first]
    quote = first[0][1] if first else ""
    span = {"segmentId": ids[0], "start": 0, "end": len(quote)} if first else {"segmentId": "", "start": 0, "end": 0}
    evidence = {"sourceSegmentIds": ids, "quote": quote, "evidenceSpan": span}
    return json.dumps({
        "summary": "テスト会議の要約",
        "topics": [{"title": "話題A", "description": "説明", "sourceSegmentIds": ids}],
        # claim は quote に裏付けられている必要があるので、引用本文から作る
        "decisions": [{"text": quote, **evidence}],
        "actionItems": [{"task": quote, "assignee": None, "deadline": None, **evidence}],
    }, ensure_ascii=False)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def stt_provider() -> FakeSTTProvider:
    return FakeSTTProvider()


@pytest.fixture
def llm_provider() -> FakeSummaryProvider:
    return FakeSummaryProvider([valid_summary_response] * 10)


@pytest.fixture
async def ctx(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider) -> AsyncIterator[AppContext]:
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=CPU_HW)
    c.models.stt = SttCandidate("small", "int8", 0)   # モデル未配置環境でも STT ジョブを流すため
    c.models.installed_stt = {"small", "base", "tiny"}
    try:
        yield c
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.fixture
def runner(ctx: AppContext) -> JobRunner:
    return JobRunner(ctx, HANDLERS)


@pytest.fixture
async def client(ctx: AppContext) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {TOKEN}"
        yield c


def recording_dir(ctx: AppContext, meeting_id: str) -> Path:
    """会議の録音ディレクトリ。物理配置はフェーズで変わるので、テストはこの関数経由で参照する。"""
    return ctx.settings.data_dir / "recordings" / meeting_id


async def create_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> None:
    r = await client.post("/v1/meetings", json={"meetingId": meeting_id, "title": "t", "sessionStartEpochMs": 0,
                                                "nativeSampleRate": 48000, "consentConfirmedAt": 1})
    assert r.status_code in (200, 201)


async def put_chunk(client: httpx.AsyncClient, meeting_id: str, seq: int, pcm: bytes, source: str = "mic",
                    meta: str | None = None) -> httpx.Response:
    """meta は X-Chunk-Meta の中身（Base64URL 済み）。未指定なら既定のメタデータを組み立てる。"""
    wav = build_wav(pcm)
    duration = len(pcm) // 32
    import base64
    if meta is None:
        # Phase 1 のクライアントが送る ChunkTimingMetadata のうち、サーバーが照合する項目（§21.2）
        body = {"meetingId": meeting_id, "source": source, "sequenceNo": seq, "sampleCount": len(pcm) // 2,
                "startOffsetMs": seq * 30000, "endOffsetMs": seq * 30000 + duration, "vadScore": 0.5, "hasVoice": True}
        meta = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    return await client.put(f"/v1/meetings/{meeting_id}/chunks/{source}/{seq}", content=wav,
                            headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": meta})


async def finalize(client: httpx.AsyncClient, meeting_id: str, mic: int, system: int = 0) -> httpx.Response:
    return await client.post(f"/v1/meetings/{meeting_id}/finalize",
                             json={"expectedChunkCounts": {"mic": mic, "system": system}, "endedAtEpochMs": 1, "totalAudioFrames": mic * 480000})


async def delete_meeting(client: httpx.AsyncClient, meeting_id: str = "m-1") -> httpx.Response:
    """画面と同じく、会議の詳細で読んだ世代を付けて削除する（§21.3）。"""
    generation = (await client.get(f"/v1/meetings/{meeting_id}")).json().get("generation", "")
    return await client.delete(f"/v1/meetings/{meeting_id}", headers={"If-Match": generation})


ChunkFactory = Callable[[float], bytes]
```

## 23.2 依存規則の検査

```python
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
```

## 23.3 Phase 1 契約の回帰

```python
# tests/test_phase1_contract.py
from __future__ import annotations

import base64
import json

import httpx

from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.storage.files import build_wav, sha256_hex
from tests.conftest import BASE, TOKEN, create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def test_health_without_token_has_no_capabilities(ctx: AppContext) -> None:
    from minutes_local.api.app import create_app
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        r = await c.get("/v1/health")
        assert r.status_code == 200
        assert r.json()["service"] == "minutes-local"
        assert "capabilities" not in r.json()
        assert (await c.get("/v1/meetings")).status_code == 401


async def test_health_with_token(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/health")
    caps = r.json()["capabilities"]
    assert caps["tier"] == "cpu_only" and caps["sttModel"] == "small"


async def test_create_meeting_idempotent(client: httpx.AsyncClient) -> None:
    body = {"meetingId": "m-x", "title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 44100, "consentConfirmedAt": 1}
    assert (await client.post("/v1/meetings", json=body)).status_code == 201
    assert (await client.post("/v1/meetings", json=body)).status_code == 200


async def test_put_chunk_idempotent_and_conflict(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    pcm = sine_pcm(30)
    r1 = await put_chunk(client, "m-1", 0, pcm)
    assert r1.status_code == 201 and r1.json()["registered"] is True and r1.json()["sizeBytes"] == 960044
    r2 = await put_chunk(client, "m-1", 0, pcm)
    assert r2.status_code == 200 and r2.json()["sha256"] == r1.json()["sha256"]
    r3 = await put_chunk(client, "m-1", 0, sine_pcm(30, freq=880))
    assert r3.status_code == 409 and r3.json()["code"] == "CONFLICT_HASH_MISMATCH"
    assert (ctx.settings.data_dir / "recordings/m-1/mic/000000.wav").exists()
    assert not list((ctx.settings.data_dir / "recordings/m-1/mic").glob("*.part"))


async def test_put_chunk_rejects_invalid_wav_and_bad_hash(client: httpx.AsyncClient) -> None:
    """壊れた WAV と、本文と違う sha256 をそれぞれ断る。ほかのヘッダは正しくし、理由も見る（ヘッダの欠落でも 422 になるので、それでは通さない）。"""
    # Arrange: 1 秒の正しい Chunk のメタデータ
    await create_meeting(client)
    meta = base64.urlsafe_b64encode(json.dumps({
        "meetingId": "m-1", "source": "mic", "sequenceNo": 0, "sampleCount": 16000,
        "startOffsetMs": 0, "endOffsetMs": 1000, "vadScore": 0.5, "hasVoice": True}).encode()).decode().rstrip("=")

    async def put(content: bytes, sha256: str) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/chunks/mic/0", content=content,
                                headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256, "X-Chunk-Meta": meta})
    wav = build_wav(sine_pcm(1))
    # Act
    broken = await put(b"RIFFxxxx", sha256_hex(b"RIFFxxxx"))
    mismatched = await put(wav, "0" * 64)
    # Assert
    assert broken.status_code == 422
    assert (broken.json()["code"], broken.json()["error"]) == ("VALIDATION", "invalid wav")
    assert mismatched.status_code == 422
    assert (mismatched.json()["code"], mismatched.json()["error"]) == ("VALIDATION", "sha256 header mismatch")
    assert (await put(wav, sha256_hex(wav))).status_code == 201          # 同じメタデータで、正しい本文と sha256 なら通る


async def test_list_and_finalize(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(3):
        await put_chunk(client, "m-1", seq, sine_pcm(30) if seq != 1 else silence_pcm(30))
    r = await client.get("/v1/meetings/m-1/chunks")
    assert [c["sequenceNo"] for c in r.json()["chunks"]] == [0, 1, 2]
    bad = await finalize(client, "m-1", mic=4)
    assert bad.status_code == 409 and bad.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    ok = await finalize(client, "m-1", mic=3)
    assert ok.status_code == 200 and ok.json()["registeredChunkCounts"] == {"mic": 3, "system": 0}
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "transcribing"
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3
        assert all(c.save_status == "verified" for c in repo.list_chunks(conn, "m-1"))
    again = await finalize(client, "m-1", mic=3)
    assert again.status_code == 200
    with ctx.db.read() as conn:
        assert repo.count_jobs(conn, "m-1", "vad_chunk", ["pending"]) == 3  # 冪等
```

### 23.3.1 Phase 1 の実装から引き継ぐ検証規則

`server_tests/test_phase1_api.py`（Phase 1 サーバーのテスト 12 件）の各項目を、本書のハーネスへ移したもの。§21.1・§21.2 の表の各行に対応する。Step 2-a の完了条件であり、これが通るまで Phase 1 のサーバーを置き換えない（§25）。

```python
# tests/test_phase1_server_compat.py
"""Phase 1 の実装（minutes_local/phase1.py）が持つ検証規則を、本実装が引き継いでいることの回帰。

server_tests/test_phase1_api.py（Phase 1 のサーバーテスト）の各項目を、本書のハーネスへ移したもの。
Phase 1 のサーバーを本実装へ置き換えても、ブラウザから見た挙動が緩まないことを保証する（§21.2）。
"""
from __future__ import annotations

import asyncio
import base64
import contextvars
import errno
import json
import logging
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import threading
import types
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi import Request
from starlette.datastructures import URL

from minutes_local.api.app import DEV_ORIGIN, create_app
from minutes_local.bootstrap import (acquire_data_dir_lock, bind_listen_socket, build_context, read_token,
                                     restrict_to_current_user, rotate_token)
from minutes_local.config import Settings
from minutes_local.db import repo
from minutes_local.db.models import AudioChunk
from minutes_local.jobs import pipeline
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.storage.files import build_wav, sha256_hex, write_atomic
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import BASE, CPU_HW, TOKEN, delete_meeting, finalize, put_chunk, recording_dir, sine_pcm

AUTH = {"Authorization": f"Bearer {TOKEN}"}
MEETING = {"meetingId": "m-1", "title": "定例", "sessionStartEpochMs": 1000, "nativeSampleRate": 48000, "consentConfirmedAt": 900}


def _b64(meta: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(meta).encode()).decode().rstrip("=")


def _meta(seq: int = 0, **overrides: object) -> dict[str, object]:
    return {"meetingId": "m-1", "source": "mic", "sequenceNo": seq, "sampleCount": 16000,
            "startOffsetMs": seq * 30000, "endOffsetMs": seq * 30000 + 1000, "vadScore": 0.5, "hasVoice": True, **overrides}


async def _raw_put(client: httpx.AsyncClient, *, meeting_id: str = "m-1", seq: int = 0, headers: dict[str, str] | None = None,
                   meta: dict[str, object] | None = None, drop: tuple[str, ...] = ()) -> httpx.Response:
    """ヘッダを個別に壊せる PUT。既定は 1 秒の正しい Chunk。"""
    wav = build_wav(sine_pcm(1))
    h = {"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": _b64(meta if meta is not None else _meta(seq))}
    h.update(headers or {})
    for name in drop:
        del h[name]
    return await client.put(f"/v1/meetings/{meeting_id}/chunks/mic/{seq}", content=wav, headers=h)


# ---- CORS とエラー応答の形（Phase 1 §12） ----

@pytest.mark.parametrize("headers", [
    {"Authorization": b"Bearer \xe9"}, {"Cookie": b"minutes_token=\xe9"}, {"Cookie": rb'minutes_token="\303\251"'},
], ids=["bearer", "cookie", "escaped-cookie"])
async def test_non_ascii_credentials_are_rejected_not_an_error(ctx: AppContext, headers: dict[str, bytes]) -> None:
    """ASCII でないトークンも、ただの不一致として 401 にする。hmac.compare_digest は ASCII でない str に TypeError を投げ、認証の前に 500 になる。"""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ctx, TOKEN)), base_url=BASE) as c:
        denied = await c.get("/v1/meetings", headers=headers)
        health = await c.get("/v1/health", headers=headers)
    assert denied.status_code == 401 and denied.json()["code"] == "UNAUTHORIZED"
    assert health.status_code == 200 and "capabilities" not in health.json()


async def test_preflight_is_answered_without_token_for_dev_origin_only(ctx: AppContext) -> None:
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:   # トークンなし
        preflight = {"Origin": DEV_ORIGIN, "Access-Control-Request-Method": "PUT",
                     "Access-Control-Request-Headers": "authorization,content-type,x-chunk-sha256,x-chunk-meta,if-match"}
        ok = await c.options("/v1/meetings/m-1/chunks/mic/0", headers=preflight)
        other = await c.get("/v1/health", headers={"Origin": "https://example.com"})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == DEV_ORIGIN
    assert "access-control-allow-origin" not in other.headers


async def test_error_responses_carry_cors_headers_and_api_error_body(ctx: AppContext) -> None:
    app = create_app(ctx, TOKEN)
    origin = {"Origin": DEV_ORIGIN}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        denied = await c.post("/v1/meetings", json=MEETING, headers=origin)
        invalid = await c.post("/v1/meetings", json={"meetingId": "bad"}, headers={**origin, **AUTH})
    assert denied.status_code == 401 and denied.json()["code"] == "UNAUTHORIZED"
    assert denied.headers["access-control-allow-origin"] == DEV_ORIGIN
    # FastAPI 既定の {"detail": [...]} ではなく ApiErrorBody で返る
    assert invalid.status_code == 422 and invalid.json() == {"error": "invalid request", "code": "VALIDATION"}
    assert invalid.headers["access-control-allow-origin"] == DEV_ORIGIN


async def test_auth_decision_uses_routed_path_not_request_url(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """認証が要るかは、ルータと同じ scope["path"] で決める。request.url は Host ヘッダから組み立てるので、Host を検証しない版の Starlette
    （0.38.6 で確認）では、Host に「/x?」を混ぜると /v1/ の外のパスに見え、トークンなしで通る。"""
    # Arrange: Host を検証する版（1.7.0 で確認）でも同じ状況になるよう、細工した Host で組み立てた request.url を再現する
    monkeypatch.setattr(Request, "url", property(lambda _self: URL("http://127.0.0.1:43117/x?/v1/meetings")))
    app = create_app(ctx, TOKEN)
    # Act: トークンなし
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        r = await c.get("/v1/meetings", headers={"Host": "127.0.0.1:43117/x?"})
    # Assert
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"


async def test_api_schema_and_docs_are_not_served(ctx: AppContext) -> None:
    """API の仕様書（/openapi.json・/docs・/redoc）を配らない（Phase 1 の実装と同じ。確認項目書 LG-09）。認証は /v1/ だけに掛かるので、配ると未認証で読める。"""
    # Arrange
    app = create_app(ctx, TOKEN)
    # Act: トークンなし
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        codes = {path: (await c.get(path)).status_code for path in ("/openapi.json", "/docs", "/redoc")}
    # Assert
    assert codes == {"/openapi.json": 404, "/docs": 404, "/redoc": 404}


async def test_health_reports_the_current_free_disk_space(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """空き容量は要求のたびに読む（Phase 1 の実装と同じ）。起動時の値のままだと、長い録音の間に減っても画面に出ない。"""
    # Arrange
    usage, asked = shutil.disk_usage(ctx.settings.data_dir), []

    def current(path: object) -> object:
        asked.append(path)
        return usage._replace(free=123)

    def unreadable(_path: object) -> object:
        raise FileNotFoundError("unmounted")
    # Act
    monkeypatch.setattr(shutil, "disk_usage", current)
    now = await client.get("/v1/health")
    monkeypatch.setattr(shutil, "disk_usage", unreadable)
    failed = await client.get("/v1/health")
    # Assert: 読めなければ、起動時の検出と同じ 0 にする（ヘルスを 500 にしない）
    assert now.json()["capabilities"]["freeDiskBytes"] == 123 and asked == [ctx.settings.data_dir]
    assert failed.status_code == 200 and failed.json()["capabilities"]["freeDiskBytes"] == 0


async def test_unhandled_exception_becomes_internal_error_body(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("secret detail")
    await client.post("/v1/meetings", json=MEETING)
    monkeypatch.setattr(repo, "list_chunks", boom)
    r = await client.get("/v1/meetings/m-1/chunks")
    assert r.status_code == 500 and r.json() == {"error": "internal server error", "code": "INTERNAL"}


async def test_unhandled_exception_is_logged_with_its_traceback(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch,
                                                                caplog: pytest.LogCaptureFixture) -> None:
    """500 の本文に出さない原因はサーバーのログに残す（どこにも無いと調べられない）。トークン・クエリは書かない（確認項目書 LG-04）。"""
    # Arrange
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("secret detail")
    await client.post("/v1/meetings", json=MEETING)
    monkeypatch.setattr(repo, "list_chunks", boom)
    # Act
    with caplog.at_level(logging.ERROR, logger="minutes_local.api.app"):
        r = await client.get("/v1/meetings/m-1/chunks?q=query-value")
    # Assert
    assert r.status_code == 500
    [record] = [x for x in caplog.records if x.name == "minutes_local.api.app"]
    assert record.exc_info is not None and "secret detail" in str(record.exc_info[1])
    assert "GET" in record.getMessage() and "/v1/meetings/m-1/chunks" in record.getMessage()
    assert TOKEN not in caplog.text and "query-value" not in caplog.text


# ---- 会議 ID と Chunk ヘッダの検証 ----

@pytest.mark.parametrize("bad_id", ["..", ".hidden", "a/b", "a b", "", "x" * 129, "日本語"])
async def test_create_meeting_rejects_unsafe_id(client: httpx.AsyncClient, ctx: AppContext, bad_id: str) -> None:
    r = await client.post("/v1/meetings", json={**MEETING, "meetingId": bad_id})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    with ctx.db.read() as conn:
        assert repo.list_meetings(conn) == []


async def test_create_meeting_rejects_negative_or_zero_numbers(client: httpx.AsyncClient) -> None:
    for bad in ({"sessionStartEpochMs": -1}, {"nativeSampleRate": 0}, {"consentConfirmedAt": -1}):
        assert (await client.post("/v1/meetings", json={**MEETING, **bad})).status_code == 422


async def test_create_meeting_writes_meeting_json_and_resend_does_not_overwrite_finalized_snapshot(client: httpx.AsyncClient, ctx: AppContext) -> None:
    path = recording_dir(ctx, "m-1") / "meeting.json"
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
    created = json.loads(path.read_text(encoding="utf-8"))
    assert {k: created[k] for k in MEETING} == MEETING
    assert created["endedAtEpochMs"] is None and created["stopReason"] is None      # 確定時と同じ形（確定値は null）
    await finalize(client, "m-1", mic=0)
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 200     # 確定後の再送
    finalized = json.loads(path.read_text(encoding="utf-8"))
    assert finalized["endedAtEpochMs"] == 1                                          # 確定値を持つ控えのまま
    path.unlink()
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 200     # 失われていれば書き直す
    assert json.loads(path.read_text(encoding="utf-8")) == finalized                                 # 作成時の内容ではなく、DB の確定値から書く


async def test_put_chunk_rejects_bad_key_and_headers(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    cases = [
        await _raw_put(client, meeting_id=".hidden"),                                # 形式外の会議 ID（"/.." は HTTP クライアントが正規化するので別途 POST で検査）
        await client.put("/v1/meetings/m-1/chunks/mic/-1", content=b"x", headers={"Content-Type": "audio/wav"}),
        await _raw_put(client, headers={"Content-Type": "application/octet-stream"}),
        await _raw_put(client, drop=("X-Chunk-SHA256",)),
        await _raw_put(client, headers={"X-Chunk-SHA256": "0" * 64}),                # 形式は正しいが本文と不一致
        await _raw_put(client, headers={"X-Chunk-SHA256": "ABC"}),
        await _raw_put(client, drop=("X-Chunk-Meta",)),
        await _raw_put(client, headers={"X-Chunk-Meta": "%%%"}),
    ]
    assert [r.status_code for r in cases] == [422] * len(cases)
    assert all(r.json()["code"] == "VALIDATION" for r in cases)
    assert (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"] == []


@pytest.mark.parametrize("meta", [
    _meta(meetingId="m-other"), _meta(source="system"), _meta(sequenceNo=1), _meta(sampleCount=15999),
    {k: v for k, v in _meta().items() if k != "startOffsetMs"}, _meta(startOffsetMs=-1), _meta(endOffsetMs=-1),
    _meta(startOffsetMs=1.5), _meta(vadScore="high"), _meta(hasVoice="yes"), _meta(sampleRate=48000), _meta(channels=2),
    {k: v for k, v in _meta().items() if k != "vadScore"}, {k: v for k, v in _meta().items() if k != "hasVoice"},
    _meta(sizeBytes=1), _meta(sha256="0" * 64),
])
async def test_put_chunk_rejects_meta_that_disagrees_with_url_or_wav(client: httpx.AsyncClient, meta: dict[str, object]) -> None:
    await client.post("/v1/meetings", json=MEETING)
    r = await _raw_put(client, meta=meta)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"


async def test_put_chunk_rejects_empty_wav(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(b"")
    r = await client.put("/v1/meetings/m-1/chunks/mic/0", content=wav, headers={
        "Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(wav), "X-Chunk-Meta": _b64(_meta(sampleCount=0))})
    assert r.status_code == 422


async def test_put_to_unknown_meeting_is_404(client: httpx.AsyncClient) -> None:
    r = await _raw_put(client, meeting_id="m-missing", meta=_meta(meetingId="m-missing"))
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


# ---- 保存の失敗と修復 ----

async def test_disk_full_returns_507_and_leaves_no_row(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)

    def full(*_args: object) -> Path:
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(routes_phase1, "write_atomic", full)
    r = await _raw_put(client)
    assert r.status_code == 507 and r.json()["code"] == "INSUFFICIENT_STORAGE"
    monkeypatch.undo()
    assert (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"] == []
    assert (await _raw_put(client)).status_code == 201


async def test_full_database_returns_507_and_recovers(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """DB の書き込みがディスク満杯で失敗したときも、Phase 1 と同じ 507 で返す。500 にすると、ブラウザは満杯と分からずに再送を続ける。"""
    # Arrange: いまの大きさから増やせない DB（本物の SQLITE_FULL を起こす）
    await client.post("/v1/meetings", json=MEETING)
    pages = ctx.db._write_conn.execute("PRAGMA max_page_count").fetchone()[0]
    ctx.db._write_conn.execute("PRAGMA max_page_count = 1")

    async def save(text: str) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [text]}, headers={"If-Match": "0"})
    # Act
    full = await save("x" * 1_000_000)
    ctx.db._write_conn.execute(f"PRAGMA max_page_count = {pages}")
    # Assert: 空きができれば、同じ保存が通る
    assert full.status_code == 507 and full.json()["code"] == "INSUFFICIENT_STORAGE"
    assert (await save("x" * 1_000_000)).status_code == 200


async def test_other_database_errors_stay_500(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """507 にするのはディスク満杯だけ。ほかの DB のエラーは従来どおり 500。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)

    def broken(*_args: object) -> None:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "put_notes", broken)
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": []}, headers={"If-Match": "0"})
    # Assert
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"


async def test_finalize_publishes_status_even_when_snapshot_write_fails(client: httpx.AsyncClient, ctx: AppContext,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """状態の遷移はコミット済み。控えの書き出しが 507 でも通知し、再送（transitioned=False）で 2 度目は流さない。"""
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    published: list[dict[str, object]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _m, ev: published.append(ev))

    def full(*_args: object) -> Path:
        raise OSError(errno.ENOSPC, "disk full")
    body = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0}
    with monkeypatch.context() as m:
        m.setattr(routes_phase1, "write_atomic", full)
        if hasattr(routes_phase1, "write_meeting_json"):      # Phase 3 は控えを write_meeting_json で書く（Phase 3 §20.2）
            m.setattr(routes_phase1, "write_meeting_json", full)
        r = await client.post("/v1/meetings/m-1/finalize", json=body)
    assert r.status_code == 507 and r.json()["code"] == "INSUFFICIENT_STORAGE"
    assert [e["type"] for e in published] == ["meeting_status"]

    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200   # 再送で控えを書き直す
    assert [e["type"] for e in published] == ["meeting_status"]                              # 同じ遷移を 2 度流さない
    assert json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))["endedAtEpochMs"] == 2000


async def test_corrupt_file_blocks_finalize_until_resend_repairs_it(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.write_bytes(b"corrupt")
    assert (await finalize(client, "m-1", mic=1)).status_code == 409
    assert (await _raw_put(client)).status_code == 200                               # 同じ内容の再送で書き戻す
    assert sha256_hex(path.read_bytes()) == sha256_hex(build_wav(sine_pcm(1)))
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


async def test_after_finalize_new_chunk_is_rejected_but_resend_and_repair_pass(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    assert (await finalize(client, "m-1", mic=1)).status_code == 200

    late = await _raw_put(client, seq=1)

    assert late.status_code == 409 and late.json()["code"] == "CONFLICT_MEETING_FINALIZED"
    assert not (recording_dir(ctx, "m-1") / "mic/000001.wav").exists()
    assert [c["sequenceNo"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [0]
    assert (await _raw_put(client)).status_code == 200
    (recording_dir(ctx, "m-1") / "mic/000000.wav").write_bytes(b"corrupt")
    assert (await _raw_put(client)).status_code == 200
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status == "registered"


# Windows は os.geteuid が無く、chmod(0) でも読み取りを禁止できない（読み取り専用になるだけ）
@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="chmod で読めなくできない環境（Windows）か、権限に関係なく読める root")
async def test_resend_repairs_unreadable_chunk_file_instead_of_500(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: 登録済み Chunk のファイルが読めない（権限）
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.chmod(0)
    try:
        # Act: 同じ内容の再送
        r = await _raw_put(client)
    finally:
        if path.exists():
            path.chmod(0o600)
    # Assert: 500 にせず、欠損として書き戻す
    assert r.status_code == 200
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


async def test_resend_does_not_recreate_files_of_meeting_deleted_during_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 再送の照合（書き込みロックの外）の間に会議が削除され、ファイルも消える
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    rec = recording_dir(ctx, "m-1")

    def broken_then_deleted(*_args: object) -> bool:
        conn = sqlite3.connect(ctx.db.path)
        try:
            with conn:
                conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        finally:
            conn.close()
        shutil.rmtree(rec)
        return False
    if hasattr(routes_phase1, "_stored_chunk_intact"):   # Phase 3 は read_pcm で照合する（Phase 3 §20.2）
        monkeypatch.setattr(routes_phase1, "_stored_chunk_intact", broken_then_deleted)
    else:
        monkeypatch.setattr("minutes_local.jobs.pipeline.chunk_file_intact", broken_then_deleted)
    # Act
    r = await _raw_put(client)
    # Assert: 削除された録音を書き戻して作り直さない
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    assert not rec.exists()


async def test_resend_clears_a_missing_mark_when_the_file_is_intact(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音が一時的に読めず missing と記録された Chunk は、ファイルが無事なら、再送で registered に戻る（書き戻さない）。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    written_at = path.stat().st_mtime_ns
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.get_chunk_by_key(conn, "m-1", "mic", 0).id, save_status="missing")
    # Act
    r = await _raw_put(client)
    # Assert
    assert r.status_code == 200 and r.json()["registered"] is True
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status == "registered"
    assert path.stat().st_mtime_ns == written_at


@pytest.mark.parametrize("outcome", ["deleted", "recreated", "file-lost"])
async def test_resend_is_not_acknowledged_when_the_copy_is_removed_during_the_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    """再送の照合が「無事」と分かった後・応答の前に会議が削除されたら、登録済みと返さない。ブラウザは 200 を見て手元の録音を消しうる。"""
    # Arrange: 照合を終えたところで止める
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    owner, name = (routes_phase1, "_stored_chunk_intact") if hasattr(routes_phase1, "_stored_chunk_intact") else (pipeline, "chunk_file_intact")
    real_check = getattr(owner, name)

    def paused_check(*args: object) -> bool:
        intact = real_check(*args)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact

    with monkeypatch.context() as m:
        m.setattr(owner, name, paused_check)
        resending = asyncio.create_task(_raw_put(client))
        await asyncio.wait_for(checked.wait(), timeout=5)
        m.setattr(owner, name, real_check)
        # Act: 照合の後・応答の前に、会議を削除する（完了・作り直し）か、録音だけが失われる（手で消した・記憶装置の故障など）
        if outcome == "file-lost":
            (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
        else:
            assert (await delete_meeting(client, "m-1")).status_code == 204
        if outcome == "recreated":
            assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
            assert (await _raw_put(client)).status_code == 201
        resume.set()
        r = await resending
    # Assert: 会議が残っていれば書き戻してから 200。消えていれば（作り直した会議も別の会議）404
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    if outcome == "file-lost":
        assert r.status_code == 200 and sha256_hex(path.read_bytes()) == r.json()["sha256"]
    else:
        assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
        assert path.exists() is (outcome == "recreated")


async def test_put_does_not_store_audio_in_a_meeting_recreated_while_the_body_arrives(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """本文を受け取る間に削除・作り直された会議に、前の録音を登録しない。登録すると、作り直した会議の本来の音声が 409 で断られる。"""
    # Arrange: 作成時刻では見分けられない形にする（同じミリ秒の作り直し・時計の巻き戻し）
    from minutes_local.api import routes_phase1
    monkeypatch.setattr(routes_phase1, "now_ms", lambda: 1_000)
    await client.post("/v1/meetings", json=MEETING)
    old = build_wav(sine_pcm(1, freq=880.0))

    async def body() -> AsyncIterator[bytes]:
        yield old[:100]
        assert (await delete_meeting(client, "m-1")).status_code == 204
        assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
        yield old[100:]
    # Act
    r = await client.put("/v1/meetings/m-1/chunks/mic/0", content=body(),
                         headers={"Content-Type": "audio/wav", "X-Chunk-SHA256": sha256_hex(old), "X-Chunk-Meta": _b64(_meta())})
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    with ctx.db.read() as conn:
        assert repo.list_chunks(conn, "m-1") == []
    assert (await _raw_put(client)).status_code == 201


# ---- finalize ----

async def test_finalize_returns_404_when_meeting_is_deleted_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: ファイルの照合（書き込みトランザクションの前）の間に会議が削除される
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201

    def intact_then_deleted(_data_dir: object, _chunk: object) -> bool:
        conn = sqlite3.connect(ctx.db.path)
        try:
            with conn:
                conn.execute("DELETE FROM meetings WHERE id = 'm-1'")
        finally:
            conn.close()
        return True
    monkeypatch.setattr("minutes_local.jobs.pipeline.chunk_file_intact", intact_then_deleted)
    # Act
    r = await finalize(client, "m-1", mic=1)
    # Assert: 削除された会議を「確定した」と返さない
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"


async def test_finalize_does_not_confirm_a_meeting_recreated_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の間に削除され、同じ ID・同じ件数で作り直された会議は、照合した会議ではない。確定せず、作り直した会議は録音を続けられる。"""
    # Arrange: 照合を終えたところで止める。作成時刻では見分けられない形にする（同じミリ秒の作り直し・時計の巻き戻し）
    from minutes_local.api import routes_phase1
    monkeypatch.setattr(routes_phase1, "now_ms", lambda: 1_000)
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    real_check = pipeline.chunk_file_intact

    def paused_check(data_dir: Path, chunk: AudioChunk) -> bool:
        intact = real_check(data_dir, chunk)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact
    monkeypatch.setattr(pipeline, "chunk_file_intact", paused_check)
    finalizing = asyncio.create_task(finalize(client, "m-1", mic=1))
    await asyncio.wait_for(checked.wait(), timeout=5)
    # Act: 照合の後・確定の前に、削除して同じ ID で録音をやり直す
    assert (await delete_meeting(client, "m-1")).status_code == 204
    assert (await client.post("/v1/meetings", json=MEETING)).status_code == 201
    assert (await _raw_put(client)).status_code == 201
    resume.set()
    r = await finalizing
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    with ctx.db.read() as conn:
        recreated = repo.get_meeting(conn, "m-1")
        assert recreated.status == "recording" and recreated.ended_at is None and repo.list_jobs(conn, "m-1") == []
    assert (await _raw_put(client, seq=1)).status_code == 201


async def test_finalize_rejects_audio_lost_during_file_check(client: httpx.AsyncClient, ctx: AppContext,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """照合の後に録音だけが失われる（手で消した・記憶装置の故障など）と、行はそのままで録音が欠ける。行の比較だけでは、欠けた録音を確定する。"""
    # Arrange: 照合を終えたところで止める
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    loop, checked, resume = asyncio.get_running_loop(), asyncio.Event(), threading.Event()
    real_check = pipeline.chunk_file_intact

    def paused_check(data_dir: Path, chunk: AudioChunk) -> bool:
        intact = real_check(data_dir, chunk)
        loop.call_soon_threadsafe(checked.set)
        resume.wait(timeout=5)
        return intact

    with monkeypatch.context() as m:
        m.setattr(pipeline, "chunk_file_intact", paused_check)
        finalizing = asyncio.create_task(finalize(client, "m-1", mic=1))
        await asyncio.wait_for(checked.wait(), timeout=5)
        # Act: 照合の後・確定の前に、録音が 1 つ失われる
        (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
        resume.set()
        r = await finalizing
    # Assert: 確定しない。ブラウザの再送で直り、確定できる
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "recording" and repo.list_jobs(conn, "m-1") == []
    assert (await _raw_put(client)).status_code == 200
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


@pytest.mark.parametrize(("replaced", "status", "code"), [
    ("meeting", 404, "NOT_FOUND"),                       # Chunk 0 件どうしは件数でも Chunk の集合でも見分けられない
    ("chunk", 409, "CONFLICT_CHUNKS_MISSING"),           # 件数は同じで、照合した行と違う
])
async def test_finalize_binds_to_the_verified_rows(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                   replaced: str, status: int, code: str) -> None:
    """確定するのは、照合した会議の行と Chunk の行だけ。ID・状態・件数が同じでも、行が入れ替わっていれば確定しない。"""
    # Arrange: 確定の要求が会議と Chunk を読んだ後、書き込みロックを待つ間に行が入れ替わる
    await client.post("/v1/meetings", json=MEETING)
    count = 1 if replaced == "chunk" else 0
    if count:
        assert (await _raw_put(client)).status_code == 201
    reads = _count_calls(monkeypatch, repo, "list_chunks")
    async with ctx.db.write() as conn:
        finalizing = asyncio.create_task(finalize(client, "m-1", mic=count))
        await _wait_until(lambda: reads[0] >= 1)
        meeting = repo.get_meeting(conn, "m-1")
        if replaced == "meeting":
            repo.delete_meeting(conn, "m-1")
            assert repo.insert_meeting(conn, meeting)               # 控えた行をそのまま入れ直しても、別の会議として扱う
        else:
            chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
            conn.execute("DELETE FROM audio_chunks WHERE id = ?", (chunk.id,))
            repo.upsert_chunk(conn, chunk.model_copy(update={"id": repo.new_id()}))
    # Act
    r = await finalizing
    # Assert
    assert r.status_code == status and r.json()["code"] == code
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "recording" and repo.list_jobs(conn, "m-1") == []


async def test_finalize_requires_both_sources_and_non_negative_counts(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    base = {"endedAtEpochMs": 2000, "totalAudioFrames": 0}
    for counts in ({"mic": 0}, {"mic": 0, "system": 0, "other": 0}, {"mic": -1, "system": 0}):
        r = await client.post("/v1/meetings/m-1/finalize", json={**base, "expectedChunkCounts": counts})
        assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    bad_id = await client.post("/v1/meetings/.hidden/finalize", json={**base, "expectedChunkCounts": {"mic": 0, "system": 0}})
    assert bad_id.status_code == 422
    assert (await client.get("/v1/meetings/.hidden/chunks")).status_code == 422


async def test_finalize_rejects_sequence_gap_even_when_count_matches(client: httpx.AsyncClient) -> None:
    await client.post("/v1/meetings", json=MEETING)
    for seq in (0, 2):                                                               # 1 が欠けている
        assert (await _raw_put(client, seq=seq)).status_code == 201
    r = await finalize(client, "m-1", mic=2)
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"


async def test_finalize_rejects_missing_chunk_even_when_remaining_count_matches(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: 3 件登録した後、末尾の 1 件のファイルが壊れる。ブラウザの期待件数は残りの 2 件と一致する
    await client.post("/v1/meetings", json=MEETING)
    for seq in range(3):
        assert (await _raw_put(client, seq=seq)).status_code == 201
    with ctx.db.read() as conn:
        broken = repo.get_chunk_by_key(conn, "m-1", "mic", 2)
    (ctx.settings.data_dir / broken.local_path).write_bytes(b"corrupted")
    # Act
    r = await finalize(client, "m-1", mic=2)
    # Assert: 壊れた Chunk を抱えたまま確定しない
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT_CHUNKS_MISSING"
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status not in ("finalized", "transcribing")


async def test_first_finalize_wins_and_resend_does_not_republish_status(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)
    published: list[dict[str, object]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    body = {"expectedChunkCounts": {"mic": 1, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 16000}
    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200
    assert (await client.post("/v1/meetings/m-1/finalize", json={**body, "endedAtEpochMs": 3000})).status_code == 200
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").ended_at == 2000
    statuses = [ev["status"] for ev in published if ev.get("type") == "meeting_status"]
    assert statuses == ["transcribing"]                                              # 再送では流さない


@pytest.mark.parametrize("status", ["transcribing", "transcribed", "summarizing", "completed", "failed"])
async def test_reregistering_a_finalized_meeting_answers_finalized(client: httpx.AsyncClient, ctx: AppContext, status: str) -> None:
    """確定の応答が失われると、ブラウザは会議の登録からやり直す（Finalizer → MeetingRegistrar）。登録の応答は Phase 1 の契約の値だけで返す。
    処理の状態をそのまま返すと、ブラウザは壊れた応答として扱い、確定の再送まで進めずに「確定待ち」のまま止まる。"""
    # Arrange: サーバーは確定済みで、処理が status まで進んでいる
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)
    assert (await finalize(client, "m-1", mic=1)).status_code == 200
    async with ctx.db.write() as conn:
        repo.set_meeting_status(conn, "m-1", status)  # type: ignore[arg-type]
    with ctx.db.read() as conn:
        jobs = repo.list_jobs(conn, "m-1")
    # Act
    registered = await client.post("/v1/meetings", json=MEETING)
    finalized = await finalize(client, "m-1", mic=1)
    # Assert: 確定済みとして受け取れ、処理は巻き戻らない
    assert (registered.status_code, registered.json()["status"]) == (200, "finalized")
    assert (finalized.status_code, finalized.json()["status"]) == (200, "finalized")
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == status and repo.list_jobs(conn, "m-1") == jobs


async def test_reregistering_an_open_meeting_keeps_its_status(client: httpx.AsyncClient) -> None:
    """確定前の会議を「確定済み」と返さない。"""
    await client.post("/v1/meetings", json=MEETING)
    assert (await client.post("/v1/meetings", json=MEETING)).json()["status"] == "recording"


async def test_meeting_without_chunks_completes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """開始直後に停止した会議（Chunk 0 件）。Phase 1 のクライアントはこれも確定する。"""
    await client.post("/v1/meetings", json=MEETING)
    assert (await finalize(client, "m-1", mic=0)).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


# ---- 並行実行（Phase 1 §12.1） ----

async def test_parallel_put_of_same_key_registers_once(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    results = await asyncio.gather(_raw_put(client), _raw_put(client))
    assert sorted(r.status_code for r in results) == [200, 201]
    assert not list(recording_dir(ctx, "m-1").rglob("*.part"))
    with ctx.db.read() as conn:
        assert len(repo.list_chunks(conn, "m-1")) == 1


def _count_calls(monkeypatch: pytest.MonkeyPatch, owner: object, name: str) -> list[int]:
    """owner.name の呼び出しを数える（戻り値の [0]）。並行する要求が、書き込みロックの手前まで来たことを確かめるのに使う。"""
    calls, real = [0], getattr(owner, name)

    def counted(*args: object, **kwargs: object) -> object:
        calls[0] += 1
        return real(*args, **kwargs)
    monkeypatch.setattr(owner, name, counted)
    return calls


async def _wait_until(ready: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not ready():
            await asyncio.sleep(0)


@pytest.mark.parametrize(("second_freq", "statuses"), [(440.0, [200, 201]), (880.0, [201, 409])])
async def test_competing_puts_of_same_key_keep_file_and_row_consistent(client: httpx.AsyncClient, ctx: AppContext,
                                                                       monkeypatch: pytest.MonkeyPatch,
                                                                       second_freq: float, statuses: list[int]) -> None:
    """同じ番号の PUT が重なっても、登録された行とファイルは同じ内容になる。内容が同じなら冪等、違えば後の方が 409。

    書き込みロックの外でファイルを書くと、先に登録した行のファイルを後の PUT が上書きし、確定のときに破損とみなされる。
    """
    # Arrange: 他のジョブが書き込みロックを持つ間に 2 つの PUT が来る（空いていれば 1 つずつ最後まで進み、重ならない）
    await client.post("/v1/meetings", json=MEETING)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write():
        puts = [asyncio.create_task(put_chunk(client, "m-1", 0, sine_pcm(1, freq=f))) for f in (440.0, second_freq)]
        await _wait_until(lambda: reads[0] >= 2)
    # Act
    results = await asyncio.gather(*puts)
    # Assert
    assert sorted(r.status_code for r in results) == statuses
    assert [r.json()["code"] for r in results if r.status_code == 409] == ["CONFLICT_HASH_MISMATCH"] * statuses.count(409)
    with ctx.db.read() as conn:
        [row] = repo.list_chunks(conn, "m-1")
    assert sha256_hex((ctx.settings.data_dir / row.local_path).read_bytes()) == row.sha256
    assert (await finalize(client, "m-1", mic=1)).status_code == 200


@pytest.mark.parametrize("stored", [True, False], ids=["file-present", "file-missing"])
async def test_put_of_a_chunk_registered_and_finalized_while_waiting_is_idempotent(client: httpx.AsyncClient, ctx: AppContext,
                                                                                   monkeypatch: pytest.MonkeyPatch, stored: bool) -> None:
    """書き込みロックを待つ間に、同じ内容が登録されて会議が確定しても、冪等な再送として 200 を返す（登録済みの録音を「確定済み」の失敗にしない）。
    200 を返すのは録音がディスクにあるときだけ。登録された行のファイルが無ければ、受け取った本文で書き戻す（ブラウザは 200 を見て手元の録音を消しうる）。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=(recording_dir(ctx, "m-1") / "mic/000000.wav").relative_to(ctx.settings.data_dir).as_posix(),
                            sha256=sha256_hex(wav), created_at=0)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        repo.upsert_chunk(conn, registered)
        repo.set_meeting_status(conn, "m-1", "transcribing")
        if stored:
            write_atomic(ctx.settings.data_dir, registered.local_path, wav)
    # Act
    r = await putting
    # Assert: 応答のパスに、送った内容の録音がある
    assert r.status_code == 200 and r.json()["sha256"] == registered.sha256
    assert r.json()["path"] == registered.local_path
    assert sha256_hex((ctx.settings.data_dir / r.json()["path"]).read_bytes()) == sha256_hex(wav)


async def test_stalled_recheck_of_a_chunk_registered_while_waiting_releases_the_write_lock(client: httpx.AsyncClient, ctx: AppContext,
                                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """待つ間に登録された録音を確かめ直す読み取り（書き込みロックの中）が止まったら、上限で打ち切ってロックを手放す。止まったままだと、ほかの PUT も
    ジョブの記録も lease の延長もすべて待つ。無事か分からないので、成功も返さず、壊れているとみなして書き戻しもしない。"""
    # Arrange: 登録された録音の読み取りが止まる（取り外し中の記憶装置など）
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=path.relative_to(ctx.settings.data_dir).as_posix(), sha256=sha256_hex(wav), created_at=0)
    owner, name = (routes_phase1, "_stored_chunk_intact") if hasattr(routes_phase1, "_stored_chunk_intact") else (pipeline, "chunk_file_intact")
    resume = threading.Event()

    def stalled(*_args: object) -> bool:
        resume.wait(timeout=10)
        return False
    monkeypatch.setattr(routes_phase1, "PUT_RECHECK_TIMEOUT_S", 0.05, raising=False)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    with monkeypatch.context() as m:
        m.setattr(owner, name, stalled)
        async with ctx.db.write() as conn:
            putting = asyncio.create_task(_raw_put(client))
            await _wait_until(lambda: reads[0] >= 1)
            repo.upsert_chunk(conn, registered)
            write_atomic(ctx.settings.data_dir, registered.local_path, wav)
        written_at = path.stat().st_mtime_ns
        try:
            # Act
            r = await asyncio.wait_for(putting, timeout=5)
            async with ctx.db.write() as conn:      # 読み取りは止まったまま。ロックは空いている
                repo.set_meeting_status(conn, "m-1", "recording")
        finally:
            resume.set()
    # Assert: 再試行できる失敗。録音には触れない。読めるようになれば、再送は成功する
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"
    assert path.stat().st_mtime_ns == written_at
    assert (await _raw_put(client)).status_code == 200


@pytest.mark.parametrize(("operation", "stalled"), [
    ("resend", "presence-check"), ("resend", "directory-sync"), ("registered-while-waiting", "directory-sync"),
    ("finalize", "presence-check"), ("finalize", "directory-sync"), ("reregister", "directory-sync"),
])
async def test_stalled_storage_does_not_hold_the_write_lock_or_acknowledge(client: httpx.AsyncClient, ctx: AppContext,
                                                                           monkeypatch: pytest.MonkeyPatch, operation: str, stalled: str) -> None:
    """登録済みの録音の有無の確かめ直しとディレクトリの同期も、止まったら上限で打ち切ってロックを手放す。同期できたか分からないので、
    成功を返さず、行も会議も変えず、ジョブも作らない。動くようになれば、再送は成功する。"""
    # Arrange: 登録済みの録音（ファイルは無事だが、欠損の印が付いている）。確かめ直しか同期が止まる（取り外し中の記憶装置など）
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    async with ctx.db.write() as conn:
        [row] = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, row.id, save_status="missing")
        row = repo.get_chunk(conn, row.id)
        if operation == "registered-while-waiting":
            conn.execute("DELETE FROM audio_chunks WHERE id = ?", (row.id,))

    async def send() -> httpx.Response:
        if operation == "finalize":
            return await finalize(client, "m-1", mic=1)
        if operation == "reregister":
            return await client.post("/v1/meetings", json=MEETING)
        if operation == "resend":
            return await _raw_put(client)
        with monkeypatch.context() as counting:
            reads = _count_calls(counting, repo, "get_chunk_by_key")
            async with ctx.db.write() as conn:
                putting = asyncio.create_task(_raw_put(client))
                await _wait_until(lambda: reads[0] >= 1)
                repo.upsert_chunk(conn, row)
            return await putting

    def state() -> tuple[str, str, int]:
        with ctx.db.read() as conn:
            return (repo.get_meeting(conn, "m-1").status, repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status,
                    len(repo.list_jobs(conn, "m-1")))
    resume = threading.Event()

    def stall(*_args: object) -> list[AudioChunk]:
        resume.wait(timeout=10)
        return []
    owner, name = (pipeline, "missing_chunk_files") if stalled == "presence-check" else (routes_phase1, "sync_directories")
    with monkeypatch.context() as m:
        m.setattr(routes_phase1, "PUT_RECHECK_TIMEOUT_S", 0.05)
        m.setattr(owner, name, stall)
        try:
            # Act
            r = await asyncio.wait_for(send(), timeout=3)
            async with ctx.db.write() as conn:      # 止まったまま。ロックは空いている。会議は書き換えず、変わっていないことを見る
                assert repo.get_meeting(conn, "m-1").status == "recording"
        finally:
            resume.set()
    # Assert
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL"
    assert state() == ("recording", "missing", 0)
    again = await (client.post("/v1/meetings", json=MEETING) if operation == "reregister"
                   else finalize(client, "m-1", mic=1) if operation == "finalize" else _raw_put(client))
    assert again.status_code == 200


@pytest.mark.parametrize("operation", ["create", "store", "repair", "finalize"])
async def test_stalled_write_does_not_block_the_server(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, operation: str) -> None:
    """録音と meeting.json の書き込みはイベントループの外で行う。ループで書くと、止まった記憶装置（取り外し中など）で、読み取りの API・SSE まで止まる。"""
    # Arrange: 書き込みが、一時ファイルを最終の名前へ置き換えるところで止まる
    if operation != "create":
        await client.post("/v1/meetings", json=MEETING)
    if operation in ("repair", "finalize"):
        assert (await _raw_put(client)).status_code == 201
    if operation == "repair":
        (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()
    resume, writing, written = threading.Event(), threading.Event(), threading.Event()
    real_replace = os.replace

    def stalled(src: str, dst: str | Path) -> None:
        writing.set()
        resume.wait(timeout=2)
        real_replace(src, dst)
        written.set()
    monkeypatch.setattr(os, "replace", stalled)
    send = {"create": lambda: client.post("/v1/meetings", json=MEETING), "finalize": lambda: finalize(client, "m-1", mic=1)}.get(operation, lambda: _raw_put(client))
    task = asyncio.create_task(send())
    try:
        await _wait_until(writing.is_set)
        # Act: 書き込みの途中で、別の要求に答えられる
        listed = await asyncio.wait_for(client.get("/v1/meetings"), timeout=1)
        # Assert: 書き終わるまで、書き込みロックは手放さない（会議の削除と入れ替わらない）
        assert listed.status_code == 200 and not written.is_set() and ctx.db._lock.locked()
    finally:
        resume.set()
        response = await asyncio.wait_for(task, 5)
    assert response.status_code in (200, 201) and written.is_set()


async def test_cancelled_put_keeps_the_write_lock_until_its_write_ends(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """要求が打ち切られても、始まった書き込みのスレッドは止められない。終わるまでロックを持つ。先に手放すと、その間に削除した会議の録音を、
    後からの rename が作り直す。"""
    # Arrange
    from minutes_local.api import routes_phase1
    await client.post("/v1/meetings", json=MEETING)
    resume, writing = threading.Event(), threading.Event()

    def stalled(*args: object) -> Path:
        writing.set()
        resume.wait(timeout=5)
        return write_atomic(*args)  # type: ignore[arg-type]
    monkeypatch.setattr(routes_phase1, "write_atomic", stalled)
    putting = asyncio.create_task(_raw_put(client))
    await _wait_until(writing.is_set)
    # Act: 何度打ち切っても待つ。その間に来た削除は、書き込みの後になる
    deleting = asyncio.create_task(delete_meeting(client, "m-1"))
    for _ in range(3):
        putting.cancel()
        await asyncio.sleep(0.01)
    still_locked = ctx.db._lock.locked() and not deleting.done()
    resume.set()
    # Assert
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(putting, 5)
    assert still_locked and (await asyncio.wait_for(deleting, 5)).status_code == 204
    assert not recording_dir(ctx, "m-1").exists()


@pytest.mark.parametrize("recreated", [False, True])
async def test_meeting_json_is_not_written_for_a_meeting_deleted_after_the_commit(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                                  recreated: bool) -> None:
    """確定の控え（meeting.json）はコミットの後に書く。その間に会議が削除されていれば書かない。書くと、消した録音のディレクトリを作り直すか、
    同じ ID で作り直した会議の控えを前の会議の内容にする。"""
    # Arrange: 確定のコミットの直後（控えを書く前）に、削除（と作り直し）が終わる
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    real_publish = ctx.events.publish
    changes: list[asyncio.Task[None]] = []
    changing: contextvars.ContextVar[bool] = contextvars.ContextVar("changing", default=False)   # 要求が作る子タスクにも引き継がれる

    async def replace_meeting() -> None:
        changing.set(True)
        assert (await delete_meeting(client, "m-1")).status_code == 204
        if recreated:
            assert (await client.post("/v1/meetings", json={**MEETING, "title": "次の会議"})).status_code == 201

    def deleted_after_commit(meeting_id: str, event: dict[str, object]) -> None:
        real_publish(meeting_id, event)
        if not changes:
            changes.append(asyncio.create_task(replace_meeting()))
    monkeypatch.setattr(ctx.events, "publish", deleted_after_commit)
    lock = ctx.db._lock
    real_acquire = lock.acquire

    async def acquire_after_the_change() -> bool:
        if changes and not changing.get():
            await asyncio.wait({changes[0]}, timeout=5)
        return await real_acquire()
    monkeypatch.setattr(lock, "acquire", acquire_after_the_change)
    # Act
    r = await finalize(client, "m-1", mic=1)
    await changes[0]
    # Assert: 確定はコミット済みなので成功のまま
    assert r.status_code == 200
    path = recording_dir(ctx, "m-1") / "meeting.json"
    assert (json.loads(path.read_text(encoding="utf-8"))["title"] == "次の会議") if recreated else not path.parent.exists()


async def test_parallel_reregistrations_do_not_run_out_of_sync_workers(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """登録の再送の同期はロックの外なので重なる。ブラウザが同時に開く接続の数（6 本）までは、枠が足りずに失敗させない。"""
    # Arrange: 6 件の同期が同時に走るまで、どれも終わらない
    from minutes_local.api import routes_phase1
    meetings = [{**MEETING, "meetingId": f"m-{i}"} for i in range(6)]
    for meeting in meetings:
        assert (await client.post("/v1/meetings", json=meeting)).status_code == 201
    together = threading.Barrier(len(meetings), timeout=5)
    monkeypatch.setattr(routes_phase1, "sync_directories", lambda *_args: together.wait())
    # Act
    results = await asyncio.gather(*(client.post("/v1/meetings", json=meeting) for meeting in meetings))
    # Assert
    assert [r.status_code for r in results] == [200] * len(meetings)


async def test_put_does_not_store_a_chunk_of_a_meeting_deleted_while_waiting(client: httpx.AsyncClient, ctx: AppContext,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """PUT が書き込みロックを待つ間に会議が消えたら 404 を返し、消えた会議の録音を作らない。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        shutil.rmtree(recording_dir(ctx, "m-1"))
        repo.delete_meeting(conn, "m-1")
    # Act
    r = await putting
    # Assert
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"
    assert not recording_dir(ctx, "m-1").exists()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_atomic_write_syncs_the_directories_after_the_rename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """rename とディレクトリの作成は、親ディレクトリを同期するまで電源断で失われうる。成功を返す前に、データディレクトリまでの全段を同期する。
    作ったディレクトリだけを同期すると、同期に失敗した後のやり直し（ディレクトリは既にある）が、同期しないまま成功を返す。"""
    # Arrange: os.replace と、ディレクトリの os.fsync の順序を記録する
    events: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def recording_fsync(fd: int) -> None:
        inode = os.fstat(fd).st_ino
        events.extend(d for d in (".", "recordings", "recordings/m-1", "recordings/m-1/mic") if (tmp_path / d).stat().st_ino == inode)
        real_fsync(fd)

    def recording_replace(src: str, dst: str | Path) -> None:
        events.append("replace")
        real_replace(src, dst)
    monkeypatch.setattr(os, "fsync", recording_fsync)
    monkeypatch.setattr(os, "replace", recording_replace)
    for _ in range(2):          # 2 回目はディレクトリが既にある
        events.clear()
        # Act
        write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
        # Assert
        assert events == ["replace", "recordings/m-1/mic", "recordings/m-1", "recordings", "."]


@pytest.mark.parametrize("unsupported", [None, errno.ENOTSUP, errno.EINVAL, errno.ENOTTY], ids=lambda c: "supported" if c is None else errno.errorcode[c])
def test_mac_writes_are_flushed_past_the_drive_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unsupported: int | None) -> None:
    """macOS の fsync は、記憶装置の書き込みキャッシュまでしか書き出さない。F_FULLFSYNC まで頼まないと、保存の成功を返した録音が電源断で消えうる。
    対応していないファイルシステム（ネットワーク共有など）では、fsync までで成功とする。"""
    # Arrange: どの OS でも、macOS として走らせる
    calls: list[tuple[str, int]] = []
    real_fsync = os.fsync

    def recording_fsync(fd: int) -> None:
        calls.append(("fsync", os.fstat(fd).st_ino))
        real_fsync(fd)

    def fake_fcntl(fd: int, command: int) -> int:
        assert command == 51
        calls.append(("full", os.fstat(fd).st_ino))
        if unsupported is not None:
            raise OSError(unsupported, os.strerror(unsupported))
        return 0
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "fcntl", types.SimpleNamespace(F_FULLFSYNC=51, fcntl=fake_fcntl))
    monkeypatch.setattr(os, "fsync", recording_fsync)
    # Act
    path = write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
    # Assert: ファイル → 親からデータディレクトリまでの順に、どれも fsync と F_FULLFSYNC の両方を通す
    order = [p.stat().st_ino for p in (path, path.parent, tmp_path / "recordings/m-1", tmp_path / "recordings", tmp_path)]
    assert calls == [(kind, inode) for inode in order for kind in ("fsync", "full")]


def test_mac_flush_failure_is_not_reported_as_saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """書き出しそのものの失敗（I/O エラー）は、対応していないのとは違うので隠さない。"""
    def broken(_fd: int, _command: int) -> int:
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setitem(sys.modules, "fcntl", types.SimpleNamespace(F_FULLFSYNC=51, fcntl=broken))
    with pytest.raises(OSError):
        write_atomic(tmp_path, "recordings/m-1/mic/000000.wav", b"x")
    assert list(tmp_path.rglob("*.wav")) == [] and list(tmp_path.rglob("*.part")) == []


def test_checkpoints_are_flushed_past_the_drive_cache(ctx: AppContext) -> None:
    """録音を消す前の、行の削除の書き出し（flush_commits のチェックポイント）も同じ。"""
    with ctx.db.read() as conn:
        assert conn.execute("PRAGMA checkpoint_fullfsync").fetchone()[0] == 1


def _directory_sync(monkeypatch: pytest.MonkeyPatch, code: int | None) -> list[int]:
    """ディレクトリの同期を code で失敗させる（None なら成功させる）。戻り値は同期したディレクトリの inode（呼ばれた順）。"""
    synced: list[int] = []
    real_fsync = os.fsync

    def fsync(fd: int) -> None:
        st = os.fstat(fd)
        if stat.S_ISDIR(st.st_mode):
            if code is not None:
                raise OSError(code, os.strerror(code))
            synced.append(st.st_ino)
        real_fsync(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    return synced


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("target", ["repaired-chunk", "meeting-json"])
async def test_resend_does_not_succeed_until_the_directories_are_synced(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    """rename の後の同期に失敗した書き込みは、ファイルが見えていても電源断で失われうる。やり直しは、ファイルがあることだけで成功を返さず、
    ディレクトリを同期してから返す（ブラウザは 200 を見て手元の録音を消しうる）。"""
    # Arrange: 書き戻し（rename まで）の後、ディレクトリの同期だけが失敗する
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    name = "mic/000000.wav" if target == "repaired-chunk" else "meeting.json"
    path = recording_dir(ctx, "m-1") / name
    path.unlink()

    async def send() -> httpx.Response:
        return await _raw_put(client) if target == "repaired-chunk" else await client.post("/v1/meetings", json=MEETING)
    with monkeypatch.context() as m:
        _directory_sync(m, errno.EIO)
        assert (await send()).status_code == 500 and path.exists()
        # Act / Assert: 同期できない間は、ファイルが見えていても成功を返さない。満杯なら 507
        assert (await send()).status_code == 500
    with monkeypatch.context() as m:
        _directory_sync(m, errno.ENOSPC)
        full = await send()
        assert full.status_code == 507 and full.json()["code"] == "INSUFFICIENT_STORAGE"
    # Act / Assert: 同期できれば成功する。ファイルの親からデータディレクトリまで同期している
    with monkeypatch.context() as m:
        synced = _directory_sync(m, None)
        assert (await send()).status_code == 200
    assert {path.parent.stat().st_ino, ctx.settings.data_dir.stat().st_ino} <= set(synced)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
async def test_put_of_a_chunk_registered_while_waiting_syncs_before_success(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """書き込みロックを待つ間に同じ内容が登録されたときも、ディレクトリを同期できなければ 200 を返さない。"""
    # Arrange: 待つ間に登録された行。ファイルは見えているが、まだ同期されていない
    await client.post("/v1/meetings", json=MEETING)
    wav = build_wav(sine_pcm(1))
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    registered = AudioChunk(id=repo.new_id(), meeting_id="m-1", source="mic", sequence_no=0, start_offset_ms=0, end_offset_ms=1000,
                            duration_ms=1000, sample_count=16000, size_bytes=len(wav),
                            local_path=path.relative_to(ctx.settings.data_dir).as_posix(), sha256=sha256_hex(wav), created_at=0)
    reads = _count_calls(monkeypatch, repo, "get_chunk_by_key")
    async with ctx.db.write() as conn:
        putting = asyncio.create_task(_raw_put(client))
        await _wait_until(lambda: reads[0] >= 1)
        repo.upsert_chunk(conn, registered)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(wav)
        _directory_sync(monkeypatch, errno.EIO)
    # Act
    r = await putting
    # Assert
    assert r.status_code == 500


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
async def test_finalize_does_not_verify_audio_until_its_directories_are_synced(client: httpx.AsyncClient, ctx: AppContext,
                                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """書き戻しが rename の後の同期に失敗した録音は、見えていても電源断で失われうる。同期できるまで、verified にも確定にもせず、
    ジョブも作らない（一覧は registered: true なので、ブラウザは送り直さずに確定へ進み、成功を見て手元の録音を消しうる）。"""
    # Arrange: 書き戻し（rename まで）の後、ディレクトリの同期だけが失敗した
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    path = recording_dir(ctx, "m-1") / "mic/000000.wav"
    path.unlink()

    def state() -> tuple[str, str, int]:
        with ctx.db.read() as conn:
            return (repo.get_meeting(conn, "m-1").status, repo.get_chunk_by_key(conn, "m-1", "mic", 0).save_status,
                    len(repo.list_jobs(conn, "m-1")))
    for code, status in ((errno.EIO, 500), (errno.ENOSPC, 507)):
        with monkeypatch.context() as m:
            _directory_sync(m, code)
            assert (await _raw_put(client)).status_code == status and path.exists()
            # Act / Assert: 同期できない間は確定しない
            assert (await finalize(client, "m-1", mic=1)).status_code == status
        assert state() == ("recording", "registered", 0)
    # Act / Assert: 同期できれば確定する。録音のディレクトリからデータディレクトリまで同期している
    with monkeypatch.context() as m:
        synced = _directory_sync(m, None)
        assert (await finalize(client, "m-1", mic=1)).status_code == 200
    assert {path.parent.stat().st_ino, ctx.settings.data_dir.stat().st_ino} <= set(synced)
    assert state() == ("transcribing", "verified", 1)


async def test_chunk_list_does_not_report_removed_audio_as_registered(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音だけが失われた後（行は残る。手で消した・記憶装置の故障など）、一覧は無い録音を registered: false で返す。true のままだと、ブラウザの確定処理は
    送り直さずに登録済みとみなし、手元の録音が消えた後は直せなくなる。"""
    # Arrange: 2 件のうち 1 件の録音だけが消えた
    await client.post("/v1/meetings", json=MEETING)
    for seq in range(2):
        assert (await _raw_put(client, seq=seq)).status_code == 201
    (recording_dir(ctx, "m-1") / "mic/000000.wav").unlink()

    async def registered() -> list[tuple[int, bool]]:
        return [(c["sequenceNo"], c["registered"]) for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]]
    # Act / Assert: 無い録音だけが registered: false。行（照合キーと sha256）は従来どおり返す
    assert await registered() == [(0, False), (1, True)]
    # Act / Assert: 一覧を見て送り直せば直り、確定できる
    assert (await _raw_put(client, seq=0)).status_code == 200
    assert await registered() == [(0, True), (1, True)]
    assert (await finalize(client, "m-1", mic=2)).status_code == 200


async def test_chunk_list_reports_audio_marked_missing_as_unregistered(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """サーバーが欠損・破損と記録した Chunk（save_status が missing）も、ファイルの有無によらず registered: false で返す。"""
    # Arrange
    await client.post("/v1/meetings", json=MEETING)
    assert (await _raw_put(client)).status_code == 201
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.get_chunk_by_key(conn, "m-1", "mic", 0).id, save_status="missing")
    # Act
    chunks = (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]
    # Assert
    assert [c["registered"] for c in chunks] == [False]


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize(("code", "raises"), [(errno.EIO, True), (errno.EINVAL, False)], ids=["io-error", "unsupported-filesystem"])
def test_atomic_write_propagates_directory_sync_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, raises: bool) -> None:
    """ディレクトリの同期の失敗は、保存の失敗として上げる。同期の仕組みが無いファイルシステム（EINVAL）でだけ、同期せずに続ける。"""
    # Arrange
    real_fsync = os.fsync

    def failing_for_directories(fd: int) -> None:
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(code, os.strerror(code))
        real_fsync(fd)
    monkeypatch.setattr(os, "fsync", failing_for_directories)
    # Act / Assert
    if raises:
        with pytest.raises(OSError) as e:
            write_atomic(tmp_path, "recordings/m-1/meeting.json", b"x")
        assert e.value.errno == code
    else:
        assert write_atomic(tmp_path, "recordings/m-1/meeting.json", b"x").read_bytes() == b"x"


def test_concurrent_atomic_writes_to_same_path_do_not_share_temp_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 両スレッドが一時ファイルを書き終えてから rename するよう待ち合わせる
    original_replace = os.replace
    barrier = threading.Barrier(2)

    def waiting_replace(src: str, dst: str | Path) -> None:
        barrier.wait(timeout=2)
        original_replace(src, dst)
    monkeypatch.setattr(os, "replace", waiting_replace)

    # Act
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(write_atomic, tmp_path, "recordings/m-1/meeting.json", data) for data in (b"first", b"second")]
        errors = [f.exception() for f in futures]

    # Assert: 一時ファイル名が固定だと片方が相手のファイルを rename して失敗する
    assert errors == [None, None]
    assert (tmp_path / "recordings/m-1/meeting.json").read_bytes() in (b"first", b"second")
    assert not list(tmp_path.rglob("*.part"))


async def test_concurrent_finalize_keeps_first_result_in_db_and_snapshot(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    await _raw_put(client)

    def body(ended_at: int) -> dict[str, object]:
        return {"expectedChunkCounts": {"mic": 1, "system": 0}, "endedAtEpochMs": ended_at, "totalAudioFrames": ended_at}
    results = await asyncio.gather(*(client.post("/v1/meetings/m-1/finalize", json=body(e)) for e in (2000, 3000)))

    assert [r.status_code for r in results] == [200, 200]
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
    assert m.ended_at in (2000, 3000) and m.total_audio_frames == m.ended_at       # 片方の値だけがそろって残る
    snapshot = json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))
    assert (snapshot["endedAtEpochMs"], snapshot["totalAudioFrames"]) == (m.ended_at, m.total_audio_frames)


# ---- 停止理由（Phase 1 §12） ----

async def test_stop_metadata_is_stored_and_first_finalize_wins(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    body = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0,
            "stopReason": "mic_ended", "stopDetectedAtEpochMs": 1800}
    assert (await client.post("/v1/meetings/m-1/finalize", json=body)).status_code == 200
    path = recording_dir(ctx, "m-1") / "meeting.json"
    path.unlink()                                                                    # 再送で控えを書き直すことを確かめる
    changed = {**body, "stopReason": "manual", "stopDetectedAtEpochMs": 1900}
    assert (await client.post("/v1/meetings/m-1/finalize", json=changed)).status_code == 200
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
    assert (m.stop_reason, m.stop_detected_at) == ("mic_ended", 1800)
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    assert (snapshot["stopReason"], snapshot["stopDetectedAtEpochMs"]) == ("mic_ended", 1800)


async def test_invalid_stop_metadata_is_rejected_and_legacy_request_stays_unknown(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await client.post("/v1/meetings", json=MEETING)
    base = {"expectedChunkCounts": {"mic": 0, "system": 0}, "endedAtEpochMs": 2000, "totalAudioFrames": 0}
    for invalid in ({"stopReason": "manual"}, {"stopDetectedAtEpochMs": 1800},
                    {"stopReason": "cable_unplugged", "stopDetectedAtEpochMs": 1800},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": -1},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": True},
                    {"stopReason": "manual", "stopDetectedAtEpochMs": 2**63}):
        assert (await client.post("/v1/meetings/m-1/finalize", json={**base, **invalid})).status_code == 422
    assert (await client.post("/v1/meetings/m-1/finalize", json=base)).status_code == 200
    # 旧クライアントで確定済みの理由を、後から届いた値で埋めない
    late = {**base, "stopReason": "manual", "stopDetectedAtEpochMs": 1800}
    assert (await client.post("/v1/meetings/m-1/finalize", json=late)).status_code == 200
    snapshot = json.loads((recording_dir(ctx, "m-1") / "meeting.json").read_text(encoding="utf-8"))
    assert snapshot["stopReason"] is None and snapshot["stopDetectedAtEpochMs"] is None


# ---- トークンと配信 ----

def test_rotate_token_changes_value_and_keeps_owner_only_permission(tmp_path: Path) -> None:
    path = tmp_path / "data" / "token"
    assert read_token(path) is None
    first = rotate_token(path)
    path.chmod(0o644)
    second = rotate_token(path)
    assert first != second and len(second) == 64 and read_token(path) == second
    # Windows の st_mode は ACL を表さない（権限はデータディレクトリの ACL で守る。下の Windows の ACL のテスト）
    if not sys.platform.startswith("win"):
        assert path.stat().st_mode & 0o777 == 0o600


def test_rotate_token_creates_token_owner_only_from_creation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """作成後に締めるだけでは、その間は umask どおりの権限で読める（確認項目書 AU-02 の作成時の権限）。"""
    # Arrange: まだ無いトークン。トークンのパスへの os.open の引数を記録する
    path = tmp_path / "data" / "token"
    opened: list[tuple[int, int]] = []
    real_open = os.open

    def recording_open(file: str | os.PathLike[str], flags: int, mode: int = 0o777, *, dir_fd: int | None = None) -> int:
        if Path(file) == path:
            opened.append((flags, mode))
        return real_open(file, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(os, "open", recording_open)
    # Act
    rotate_token(path)
    # Assert
    assert opened
    assert all(flags & os.O_CREAT and mode == 0o600 for flags, mode in opened)


def test_rotate_token_writes_every_byte_even_when_writes_are_short(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """os.write は途中までしか書かないことがある。1 回で終えると、サーバーが受け付ける値とファイルの値が食い違う。"""
    # Arrange
    path, real_write = tmp_path / "data" / "token", os.write
    monkeypatch.setattr(os, "write", lambda fd, data: real_write(fd, data[:10]))
    # Act
    token = rotate_token(path)
    # Assert
    assert len(token) == 64 and read_token(path) == token


def test_rotate_token_raises_when_a_later_write_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """続きの書き込みの失敗（ディスク満杯）も送出する。書きかけのトークンで起動しない。"""
    # Arrange: 1 回目は途中まで、2 回目は失敗
    calls, real_write = 0, os.write

    def short_then_full(fd: int, data: bytes) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_write(fd, data[:10])
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(os, "write", short_then_full)
    # Act / Assert
    with pytest.raises(OSError):
        rotate_token(tmp_path / "data" / "token")


def test_acquire_data_dir_lock_allows_only_one_server(tmp_path: Path) -> None:
    # Arrange: 1 つ目の serve がロックを持つ
    data_dir = tmp_path / "data"
    first = acquire_data_dir_lock(data_dir)
    assert first is not None
    try:
        # Act / Assert: 2 つ目は取れない（別のポートで起動しても、動いているサーバーのトークンを作り直さない）
        assert acquire_data_dir_lock(data_dir) is None
    finally:
        os.close(first)
    # 1 つ目が終われば取れる
    again = acquire_data_dir_lock(data_dir)
    assert again is not None
    os.close(again)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("entry", ["lock", "context"])
async def test_new_data_dir_is_synced_into_its_parents(settings: Settings, stt_provider: FakeSTTProvider, llm_provider: FakeSummaryProvider,
                                                       monkeypatch: pytest.MonkeyPatch, tmp_path: Path, entry: str) -> None:
    """データディレクトリを作ったら、それを載せている親も同期する。しないと、保存の成功を返した録音ごと、電源断でディレクトリが消えうる
    （write_atomic が同期するのはデータディレクトリまで）。前の起動が同期に失敗していても、次の起動で同期する。"""
    # Arrange: 親も無いデータディレクトリ。1 回目の起動は同期に失敗する
    data_dir = tmp_path / "new" / "minutes"

    async def start() -> None:
        if entry == "lock":
            fd = acquire_data_dir_lock(data_dir)
            assert fd is not None
            os.close(fd)
            return
        c = await build_context(replace(settings, data_dir=data_dir), stt_provider=stt_provider, vad_provider=FakeVADProvider(),
                                llm_provider=llm_provider, hardware=CPU_HW)
        c.stt.shutdown()
        c.db.close()
    with monkeypatch.context() as m:
        _directory_sync(m, errno.EIO)
        with pytest.raises(OSError):
            await start()
    assert data_dir.is_dir()
    # Act
    synced = _directory_sync(monkeypatch, None)
    await start()
    # Assert
    assert {(tmp_path / "new").stat().st_ino, tmp_path.stat().st_ino} <= set(synced)


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_unreadable_ancestors_do_not_stop_the_start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """書き込めない祖先（利用者が読めない /home など）には何も作れないので、同期しない。開こうとすると、起動できなくなる。"""
    # Arrange: tmp_path より上は、開くことも書くこともできない
    real_open, real_access = os.open, os.access

    def guarded_open(path: str | os.PathLike[str], *args: object, **kwargs: object) -> int:
        if Path(path) in tmp_path.resolve().parents:
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return real_open(path, *args, **kwargs)  # type: ignore[arg-type]
    monkeypatch.setattr(os, "open", guarded_open)
    monkeypatch.setattr(os, "access", lambda path, mode, **kw: Path(path) not in tmp_path.resolve().parents and real_access(path, mode, **kw))
    synced = _directory_sync(monkeypatch, None)
    # Act
    fd = acquire_data_dir_lock(tmp_path / "data")
    # Assert
    assert fd is not None and tmp_path.stat().st_ino in synced
    os.close(fd)


def _record_created_dir_modes(monkeypatch: pytest.MonkeyPatch) -> dict[Path, int]:
    """実際に作れた os.mkdir の mode だけを記録する（確認項目書 AU-02 の作成時の権限）。

    Path.mkdir(exist_ok=True) は既にあるディレクトリにも os.mkdir(path, 0o777) を呼んで FileExistsError を捨てる
    （Database の path.parent.mkdir など）。全呼び出しを記録すると、作成と関係ない 0o777 が残る。
    """
    created: dict[Path, int] = {}
    real_mkdir = os.mkdir

    def recording_mkdir(path: str | os.PathLike[str], mode: int = 0o777, *, dir_fd: int | None = None) -> None:
        real_mkdir(path, mode, dir_fd=dir_fd)
        created[Path(path)] = mode

    monkeypatch.setattr(os, "mkdir", recording_mkdir)
    return created


def test_acquire_data_dir_lock_creates_data_dir_owner_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """serve で最初にデータディレクトリを作るのはロック。作成後に締めるだけでは、その間は umask どおりの権限で開ける。"""
    # Arrange: まだ無いデータディレクトリ
    data_dir = tmp_path / "data"
    created = _record_created_dir_modes(monkeypatch)
    # Act
    fd = acquire_data_dir_lock(data_dir)
    assert fd is not None
    os.close(fd)
    # Assert
    assert created[data_dir] == 0o700


async def test_build_context_creates_data_dir_owner_only(settings: Settings, stt_provider: FakeSTTProvider,
                                                         llm_provider: FakeSummaryProvider,
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """serve を通らない入口（doctor など）で最初に作るのは build_context。ctx フィクスチャは mkdir を包む前に作られるので直接呼ぶ。"""
    # Arrange: まだ無いデータディレクトリ
    assert not settings.data_dir.exists()
    created = _record_created_dir_modes(monkeypatch)
    # Act
    c = await build_context(settings, stt_provider=stt_provider, vad_provider=FakeVADProvider(), llm_provider=llm_provider, hardware=CPU_HW)
    try:
        # Assert
        assert created[settings.data_dir] == 0o700
    finally:
        c.stt.shutdown()
        c.db.close()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows の st_mode は ACL を表さない。ACL は下の Windows のテストで確かめる")
def test_restrict_to_current_user_sets_owner_only_mode_on_unix(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(sys, "platform", "linux")
    target = tmp_path / "data"
    target.mkdir(mode=0o755)
    # Act
    restrict_to_current_user(target)
    # Assert
    assert target.stat().st_mode & 0o777 == 0o700


def test_restrict_to_current_user_sets_windows_acl_by_user_sid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows の os.chmod は ACL に効かない。ルートを先に SID だけにしてから、既存の配下を 1 件ずつ継承に戻す。"""
    # Arrange: 既存の配下（ファイルとサブディレクトリ）がある
    (tmp_path / "token").write_text("x")
    (tmp_path / "recordings").mkdir()
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        out = '"pc\\alice","S-1-5-21-1-2-3-1001"\r\n' if args[0].lower().endswith("whoami.exe") else ""
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("SystemRoot", "C:\\Windows")
    monkeypatch.setattr(subprocess, "run", fake_run)
    # Act
    restrict_to_current_user(tmp_path)
    # Assert
    icacls = [c for c in calls if c[0].lower().endswith("icacls.exe")]
    # ルートを先に締め、配下の明示 ACE はルートに触れずに 1 件ずつ消す（ルートに /reset や再帰の操作をかけない）。順序も検証する
    exe = icacls[0][0]
    assert icacls == [
        [exe, str(tmp_path), "/inheritance:r", "/grant:r", "*S-1-5-21-1-2-3-1001:(OI)(CI)F"],
        [exe, str(tmp_path / "recordings"), "/reset", "/T", "/Q"],
        [exe, str(tmp_path / "token"), "/reset", "/Q"],
    ]


def test_restrict_to_current_user_does_not_touch_descendants_when_root_acl_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: ルートの ACL の設定に失敗する
    (tmp_path / "recordings").mkdir()
    calls: list[list[str]] = []

    def fake_run(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[0].lower().endswith("whoami.exe"):
            return subprocess.CompletedProcess(args, 0, stdout='"pc\\alice","S-1-5-21-1-2-3-1001"\r\n', stderr="")
        raise subprocess.CalledProcessError(5, args)

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "run", fake_run)
    # Act / Assert: 起動を止め、配下には触らない
    with pytest.raises(subprocess.CalledProcessError):
        restrict_to_current_user(tmp_path)
    assert [c[1] for c in calls if c[0].lower().endswith("icacls.exe")] == [str(tmp_path)]


def test_restrict_to_current_user_fails_closed_on_unexpected_sid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: whoami の出力が SID の形でない
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "run", lambda args, **_: subprocess.CompletedProcess(args, 0, stdout='"pc\\alice","Everyone"\r\n', stderr=""))
    # Act / Assert: ACL を緩いまま起動しない
    with pytest.raises(RuntimeError, match="SID"):
        restrict_to_current_user(tmp_path)


def test_bind_listen_socket_fails_while_port_is_in_use() -> None:
    """serve はこの確保が成功してからトークンを作り直す。使用中なら OSError で止まり、トークンファイルに触れない。"""
    with bind_listen_socket("127.0.0.1", 0) as first:
        port = first.getsockname()[1]
        with pytest.raises(OSError):
            bind_listen_socket("127.0.0.1", port)


@pytest.mark.parametrize("bind", ["0.0.0.0", "::", "192.168.1.10", "fd00::10", "minutes.example"])
def test_serve_refuses_non_loopback_bind_before_touching_anything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                  capsys: pytest.CaptureFixture[str], bind: str) -> None:
    """TLS の無い serve は、ワイルドカードも特定の非 loopback アドレス・ホスト名も拒否する（セキュリティ確認項目 SE-01）。"""
    # Arrange: ロックの取得で止める（拒否されずに進んでも、実際に待ち受けない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    (tmp_path / "token").write_text("existing", encoding="ascii")
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act
    code = cli.main(["serve", "--bind", bind])
    # Assert: ロックも取らずに終わり、トークンを書き換えない
    assert code == 2 and locked == []
    assert "ERROR" in capsys.readouterr().err
    assert (tmp_path / "token").read_text(encoding="ascii") == "existing"


def test_serve_accepts_loopback_bind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", str(tmp_path))
    locked: list[Path] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda data_dir: locked.append(data_dir))
    # Act: 既定と明示のどちらも、bind の検査を通ってロックの取得まで進む
    codes = [cli.main(["serve"]), cli.main(["serve", "--bind", "127.0.0.1"])]
    # Assert
    assert codes == [1, 1] and len(locked) == 2


@pytest.mark.parametrize("data_dir", [r"\\attacker.example\share\minutes", r"\\?\UNC\attacker.example\share\minutes",
                                      "//attacker.example/share/minutes", "smb://attacker.example/share"])
def test_serve_refuses_network_data_dir_before_touching_anything(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
                                                                 data_dir: str) -> None:
    """MINUTES_DATA_DIR がネットワーク上の場所なら、ロック・ACL の設定（icacls）・トークンに触れる前に起動を拒否する（§4.4）。"""
    # Arrange: ロックの取得と build_context で止める（拒否されずに進んでも、実際には作らない）
    from minutes_local import __main__ as cli
    monkeypatch.setenv("MINUTES_DATA_DIR", data_dir)
    touched: list[object] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda d: touched.append(d))
    monkeypatch.setattr(cli, "build_context", lambda *a, **k: touched.append(a))
    # Act
    codes = [cli.main(["serve"]), cli.main(["doctor"]), cli.main(["token"])]
    # Assert: どのコマンドもデータディレクトリに触れずに 2 で終わる
    assert codes == [2, 2, 2] and touched == []
    assert "network location" in capsys.readouterr().err


@pytest.mark.parametrize("version", [(3, 11, 9, "final", 0), (3, 11, 10, "candidate", 1), (3, 12, 0, "final", 0),
                                     (3, 12, 3, "final", 0), (3, 12, 4, "candidate", 1), (3, 13, 0, "alpha", 1),
                                     (3, 13, 0, "alpha", 6)])
def test_require_windows_mkdir_acl_refuses_windows_python_without_mkdir_acl(version: tuple[int, int, int, str, int]) -> None:
    """Windows の mkdir(mode=0o700) が新しいディレクトリの ACL を締めない版（3.11.10 の正式版より前・3.12.0〜3.12.3・3.13.0a1〜a6。
    CVE-2024-4030）は断る（確認項目書 AU-02）。先行版は版の番号が正式版と同じなので、リリースレベルで見分ける。3.11.10rc1・3.12.4rc1 は
    境目の正式版より前なので断る（3 つ組の (3, 11, 10) と比べると境目以上とみなされて通る）。"""
    # Arrange
    from minutes_local.bootstrap import UnsafeWindowsPythonError, require_windows_mkdir_acl
    # Act / Assert
    with pytest.raises(UnsafeWindowsPythonError, match="CVE-2024-4030"):
        require_windows_mkdir_acl("win32", version)


@pytest.mark.parametrize(("platform", "version"), [("win32", (3, 11, 10, "final", 0)), ("win32", (3, 12, 4, "final", 0)),
                                                   ("win32", (3, 13, 0, "beta", 1)), ("win32", (3, 13, 0, "final", 0)),
                                                   ("win32", (3, 14, 0, "alpha", 1)), ("linux", (3, 11, 2, "final", 0)),
                                                   ("linux", (3, 12, 3, "final", 0)), ("darwin", (3, 11, 0, "final", 0))])
def test_require_windows_mkdir_acl_accepts_fixed_windows_python_and_other_os(platform: str,
                                                                             version: tuple[int, int, int, str, int]) -> None:
    """断るのは Windows の古い版だけ。Windows 以外は mode が効くので、修正を版を変えずに取り込むディストリビューションの Python（3.11.2・3.12.3 など）も通す。"""
    # Arrange
    from minutes_local.bootstrap import require_windows_mkdir_acl
    # Act / Assert: 例外にならない
    require_windows_mkdir_acl(platform, version)


def test_cli_refuses_windows_python_without_mkdir_acl_before_touching_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                             capsys: pytest.CaptureFixture[str]) -> None:
    """Windows の古い Python では、どのコマンドもデータディレクトリを作らずに 2 で終わる（mode が効かず、締めるまで親の ACL のまま）。"""
    # Arrange: Windows の 3.12.3 として確かめさせ、ロックと build_context で止める（断られずに進んでも、実際には作らない）
    from minutes_local import __main__ as cli
    from minutes_local import bootstrap
    data_dir = tmp_path / "data"
    monkeypatch.setenv("MINUTES_DATA_DIR", str(data_dir))
    real_check = bootstrap.require_windows_mkdir_acl
    monkeypatch.setattr(cli, "require_windows_mkdir_acl", lambda: real_check("win32", (3, 12, 3, "final", 0)))
    touched: list[object] = []
    monkeypatch.setattr(cli, "acquire_data_dir_lock", lambda d: touched.append(d))
    monkeypatch.setattr(cli, "build_context", lambda *a, **k: touched.append(a))
    # Act
    codes = [cli.main(["serve"]), cli.main(["doctor"]), cli.main(["token"])]
    # Assert: データディレクトリを作らず、ロックも build_context も呼ばない
    assert codes == [2, 2, 2] and touched == []
    assert not data_dir.exists()
    assert "CVE-2024-4030" in capsys.readouterr().err


@pytest.mark.parametrize("data_dir", [r"\\?\C:\minutes", r"C:\minutes", "C://minutes", "/srv/minutes", "private/phase1-data"])
def test_settings_from_env_accepts_local_data_dir(monkeypatch: pytest.MonkeyPatch, data_dir: str) -> None:
    """拒否の対照：ローカルのパス（拡張長のドライブ・相対パスを含む）はそのまま使う。"""
    # Arrange
    from minutes_local.config import settings_from_env
    monkeypatch.setenv("MINUTES_DATA_DIR", data_dir)
    # Act
    s = settings_from_env()
    # Assert
    assert s.data_dir == Path(data_dir)


@pytest.mark.parametrize(("platform", "var", "value"), [("win32", "LOCALAPPDATA", r"\\attacker.example\share\AppData\Local"),
                                                       ("linux", "XDG_DATA_HOME", "//attacker.example/share/data"),
                                                       ("linux", "XDG_DATA_HOME", "smb://attacker.example/share")])
def test_settings_from_env_refuses_network_default_data_dir(monkeypatch: pytest.MonkeyPatch, platform: str, var: str, value: str) -> None:
    """MINUTES_DATA_DIR が無くても、既定のデータディレクトリ（LOCALAPPDATA・XDG_DATA_HOME から作る）がネットワーク上なら拒否する（§4.4）。"""
    # Arrange: リダイレクトされたプロファイルなどで、既定の元になる環境変数が UNC パス・URL を指している
    # （URL は Path にすると「smb:/attacker…」に縮むので、Path にする前の文字列で確かめないと通ってしまう）
    from minutes_local import config
    monkeypatch.delenv("MINUTES_DATA_DIR", raising=False)
    monkeypatch.setattr(config.sys, "platform", platform)
    monkeypatch.setenv(var, value)
    # Act / Assert
    with pytest.raises(config.NetworkDataDirError, match="network location"):
        config.settings_from_env()


async def test_web_dir_is_served_at_root_without_token_and_does_not_shadow_api(ctx: AppContext, tmp_path: Path) -> None:
    web = tmp_path / "dist"
    web.mkdir()
    (web / "index.html").write_text("<!doctype html><title>minutes</title>")
    ctx.settings = replace(ctx.settings, web_dir=web)
    app = create_app(ctx, TOKEN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as c:
        page = await c.get("/")
        api = await c.get("/v1/meetings")
    assert page.status_code == 200 and "minutes" in page.text
    assert api.status_code == 401                                                    # /v1/ は従来どおり認証が要る
```

## 23.4 ジョブ基盤

```python
# tests/test_jobs.py
from __future__ import annotations

import asyncio
import base64
import json
import logging
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.config import MAX_CONCURRENT_STT_LIMIT, Settings
from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job, JobType
from minutes_local.hw.tiers import SttCandidate
from minutes_local.jobs import handlers, pipeline, sweeper
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.retry import JobError, JobTimeoutError, OOMError, ReadSlotBusyError, decide, InvalidAudioError, ModelMissingError, normalize_exception
from minutes_local.jobs.runner import JobRunner
from minutes_local.jobs.sweeper import resume_finalized, sweep_once
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.provider import STTRequest, STTSegment
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, delete_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def _seed(client: httpx.AsyncClient, n: int = 2) -> None:
    await create_meeting(client)
    for seq in range(n):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    assert (await finalize(client, "m-1", mic=n)).status_code == 200


async def test_lease_is_exclusive(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await _seed(client, 1)
    now = now_ms()
    async with ctx.db.write() as conn:
        a = repo.lease_job(conn, "w1", ["vad_chunk"], now)
        b = repo.lease_job(conn, "w1", ["vad_chunk"], now)
    assert a is not None and a.status == "leased" and a.attempts == 1
    assert b is None


async def test_sweeper_recovers_expired_lease_and_ignores_stale_owner(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "dead-worker", ["vad_chunk"], now_ms() - 600_000, lease_ms=1)
    assert job is not None
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        assert repo.get_job(conn, job.id).status == "pending"
        # 旧ワーカーの完了報告は無視される（基本設計 §9.3）
        assert repo.finish_job(conn, job.id, "dead-worker", job.attempts, "completed") is False
        assert repo.get_job(conn, job.id).status == "pending"


async def test_resume_finalized_creates_vad_jobs_for_meetings_finalized_before_migration(client: httpx.AsyncClient, ctx: AppContext) -> None:
    # Arrange: Phase 1 のサーバーで確定した会議（finalized でジョブなし）と、Chunk のない確定済み会議を再現する
    await create_meeting(client, "m-1")
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    await create_meeting(client, "m-empty")
    # ファイルが壊れた確定済み会議は始めない（失敗する vad ジョブで止めず、直れば次の起動で拾う）
    await create_meeting(client, "m-broken")
    await put_chunk(client, "m-broken", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized' WHERE id IN ('m-1', 'm-empty', 'm-broken')")
        broken = repo.list_chunks(conn, "m-broken")[0]
    broken_path = ctx.settings.data_dir / broken.local_path
    original = broken_path.read_bytes()
    broken_path.write_bytes(original[:-2] + b"\x01\x00")
    # Act
    resumed = await resume_finalized(ctx.db, ctx.settings.data_dir)
    # Assert: vad_chunk が Chunk ごとに 1 つでき、パイプラインが始まる。Chunk のない会議は merge まで進む
    assert resumed == 2
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "transcribing"
        assert sorted(j.job_type for j in repo.list_jobs(conn, "m-1")) == ["vad_chunk", "vad_chunk"]
        assert [j.job_type for j in repo.list_jobs(conn, "m-empty")] == ["merge_transcript"]
        assert repo.get_meeting(conn, "m-broken").status == "finalized"
        assert repo.list_jobs(conn, "m-broken") == []
    # 2 回目の起動では拾わず、ジョブも増えない（finalize の冪等性と同じ）。直した会議は拾う
    assert await resume_finalized(ctx.db, ctx.settings.data_dir) == 0
    broken_path.write_bytes(original)
    assert await resume_finalized(ctx.db, ctx.settings.data_dir) == 1
    with ctx.db.read() as conn:
        assert len(repo.list_jobs(conn, "m-1")) == 2


async def test_resume_finalized_skips_meeting_when_file_check_raises(client: httpx.AsyncClient, ctx: AppContext,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: 確定済みの会議のファイルを読むと OSError（権限など）になる
    await create_meeting(client, "m-1")
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized' WHERE id = 'm-1'")

    def denied(_path: object) -> str:
        raise PermissionError("denied")

    monkeypatch.setattr("minutes_local.jobs.pipeline.sha256_file", denied)
    # Act: 例外で起動を止めない
    resumed = await resume_finalized(ctx.db, ctx.settings.data_dir)
    # Assert: 欠損として扱い、finalized のまま残す
    assert resumed == 0
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "finalized"
        assert repo.list_jobs(conn, "m-1") == []


async def test_resume_finalized_checks_files_off_the_event_loop_and_skips_stalled_reads(client: httpx.AsyncClient, ctx: AppContext,
                                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """起動時の照合は、イベントループの外のデーモンのスレッドで読み、止まった読み取りは打ち切ってその会議だけを残す。

    ループで読むと、止まった記憶装置（取り外し中など）でサーバーがいつまでも起動しない。枠はジョブの読み取りと分ける（止まった照合が VAD・STT を止めない）
    """
    # Arrange: 確定済みの会議 2 つ。先の会議の録音は、読み取りが止まる
    for mid in ("m-1", "m-2"):
        await create_meeting(client, mid)
        for seq in range(2):
            await put_chunk(client, mid, seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized'")
    release = threading.Event()
    readers: list[threading.Thread] = []
    stalled: list[str] = []
    real_sha256 = pipeline.sha256_file

    def sha256_or_stall(path: Path) -> str:
        readers.append(threading.current_thread())
        if "m-2" in path.parts:
            return real_sha256(path)
        stalled.append(path.parts[-3])
        release.wait(5)
        raise OSError("stalled read")
    monkeypatch.setattr(pipeline, "sha256_file", sha256_or_stall)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.3)
    monkeypatch.setattr(sweeper, "_resume_read_slots", threading.BoundedSemaphore(sweeper.RESUME_READ_MAX_WORKERS))
    job_slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(handlers, "_read_slots", job_slots)
    try:
        # Act
        resumed = await asyncio.wait_for(resume_finalized(ctx.db, ctx.settings.data_dir), 10)
        # Assert: 止まった会議は 1 件目で打ち切り、残りの Chunk を読み始めない。無事な会議は進める
        assert resumed == 1 and stalled == ["m-1"]
        assert all(t is not threading.main_thread() and t.daemon for t in readers)
        assert job_slots.acquire(blocking=False)      # ジョブの読み取りの枠は使っていない
        with ctx.db.read() as conn:
            assert [repo.get_meeting(conn, m).status for m in ("m-1", "m-2")] == ["finalized", "transcribing"]
            # 無事かどうか分からないだけなので、欠損とは記録しない
            assert all(c.save_status != "missing" for c in repo.list_chunks(conn, "m-1"))
    finally:
        release.set()


async def test_resume_finalized_stops_starting_reads_when_its_slots_are_stalled(client: httpx.AsyncClient, ctx: AppContext,
                                                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """止まった読み取りが枠を埋めたら、残りの会議は読み始めずに次の起動へ回す（会議の数だけスレッドと待ち時間を増やさない）。"""
    # Arrange: 枠は 1 つ。どの会議の録音も読み取りが止まる
    for mid in ("m-1", "m-2", "m-3"):
        await create_meeting(client, mid)
        await put_chunk(client, mid, 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        conn.execute("UPDATE meetings SET status = 'finalized'")
    release = threading.Event()
    started: list[bool] = []

    def stall(_path: Path) -> str:
        started.append(True)
        release.wait(5)
        raise OSError("stalled read")
    monkeypatch.setattr(pipeline, "sha256_file", stall)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05)
    monkeypatch.setattr(sweeper, "_resume_read_slots", threading.BoundedSemaphore(1), raising=False)
    try:
        # Act
        resumed = await asyncio.wait_for(resume_finalized(ctx.db, ctx.settings.data_dir), 10)
    finally:
        release.set()
    # Assert
    assert (resumed, started) == (0, [True])
    with ctx.db.read() as conn:
        skipped = conn.execute("SELECT amount FROM usage_metrics WHERE metric = 'resume_finalized_skipped'").fetchall()
        assert [r[0] for r in skipped] == [3]


async def test_recreated_job_gets_a_larger_creation_seq(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """作り直したジョブの番号（creation_seq）は、消した前のジョブより必ず大きい。一番新しい行を消しても番号を使い回さない。
    画面は、これで作り直したジョブと入れ替える（時刻では、時計が戻ると前のジョブを新しいとみなす）。"""
    # Arrange
    await create_meeting(client)
    seqs: list[int] = []
    # Act: 会議で唯一の（一番新しい）merge を消して作り直す
    for _ in range(3):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET status = 'completed'")
            repo.delete_finished_job(conn, "m-1", "merge_transcript")
            job = repo.get_job(conn, repo.insert_job(conn, "m-1", "merge_transcript") or "")
        assert job is not None
        seqs.append(job.creation_seq)
    # Assert: 一覧（GET /jobs）とイベント（model_dump）のどちらにも載る
    assert seqs == sorted(set(seqs))
    assert (await client.get("/v1/meetings/m-1/jobs")).json()["jobs"][0]["creationSeq"] == seqs[-1]
    assert job.model_dump()["creation_seq"] == seqs[-1]


def test_retry_decisions() -> None:
    now = 1_000_000
    d = decide(OOMError("cuda out of memory"), attempts=1, max_attempts=5, now=now)
    assert d.next_status == "retrying" and d.consume_attempt and d.next_run_at > now
    d = decide(OOMError("x"), attempts=5, max_attempts=5, now=now)
    assert d.next_status == "failed"
    d = decide(InvalidAudioError("bad"), attempts=1, max_attempts=5, now=now)
    assert d.next_status == "failed"
    d = decide(ModelMissingError("none"), attempts=99, max_attempts=5, now=now)
    assert d.next_status == "retrying" and not d.consume_attempt and d.next_run_at == now + 300_000
    assert normalize_exception(RuntimeError("CUDA error: out of memory")).error_class == "OOM"
    assert normalize_exception(ValueError("boom")).error_class == "INTERNAL"


@pytest.mark.parametrize(("device", "expected_s"), [("cpu", 1800.0), ("cuda", 300.0)])
async def test_stt_timeout_follows_device_not_tier(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                   device: str, expected_s: float) -> None:
    """時間切れの係数は STTRequest.device で選ぶ。Apple Silicon は区分が gpu_* でも CPU で走る（§9）。"""
    # Arrange: 区分は gpu_medium。30 秒の Chunk（係数は CPU 60・GPU 10）
    await _seed(client, 1)
    ctx.models.tier = "gpu_medium"
    ctx.models.stt = SttCandidate("small", "int8", 0, device)
    seen: list[tuple[str, float]] = []
    original = ctx.stt.transcribe

    async def record(req: STTRequest, timeout_s: float) -> Any:
        seen.append((req.device, timeout_s))
        return await original(req, timeout_s)

    monkeypatch.setattr(ctx.stt, "transcribe", record)
    # Act
    await JobRunner(ctx, handlers.HANDLERS).run_until_idle()
    # Assert
    assert seen == [(device, expected_s)]


async def test_oom_downgrades_model_per_meeting(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    await _seed(client, 2)
    stt_provider.fail_first = OOMError("CUDA out of memory")
    runner = JobRunner(ctx, {**__import__("minutes_local.jobs.handlers", fromlist=["HANDLERS"]).HANDLERS})
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        jobs = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert m.stt_model_used == "base"                         # small → base（会議単位）
    statuses = sorted(j.status for j in jobs)
    assert "retrying" in statuses                              # OOM した方は backoff 待ち
    assert all(j.model_name == "base" for j in jobs if j.status in ("pending", "retrying"))
    # backoff を待たずに再実行
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE meeting_id = 'm-1'")
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    assert all(c.model_name == "base" for c in stt_provider.calls[1:])


_TRANSITIONS: dict[str, tuple[str, Callable[[Any, Job], object]]] = {
    "lease": ("pending", lambda c, j: repo.lease_job(c, "w", ["transcribe_chunk"], now_ms())),
    "heartbeat": ("processing", lambda c, j: repo.heartbeat_job(c, j.id, "w", now_ms())),
    "mark_processing": ("leased", lambda c, j: repo.mark_processing(c, j.id, "w", None)),
    "finish": ("processing", lambda c, j: repo.finish_job(c, j.id, "w", 1, "completed")),
    "committed": ("processing", lambda c, j: repo.mark_job_committed(c, j.id, "w", 1)),
    "unreadable": ("processing", lambda c, j: repo.mark_job_unreadable(c, j.id, "w", 1, "missing")),
    "requeue": ("processing", lambda c, j: repo.requeue_job(c, j.id, "w", 1)),
    "sweep": ("processing", lambda c, j: repo.sweep_expired(c, now_ms())),
    "exhausted": ("processing", lambda c, j: repo.fail_exhausted_expired(c, now_ms())),
    "retry": ("failed", lambda c, j: repo.retry_job(c, j.id)),
    "rerun": ("completed", lambda c, j: repo.reset_job_for_rerun(c, "m", "transcribe_chunk")),
    "exclude": ("failed", lambda c, j: pipeline.exclude_failed(c, "m")),
    "smaller_model": ("failed", lambda c, j: pipeline.retry_on_smaller_model(c, j, "small", 0)),
}


@pytest.mark.parametrize("name", list(_TRANSITIONS))
async def test_every_job_transition_advances_updated_at_when_the_clock_goes_back(ctx: AppContext, name: str) -> None:
    """時計が戻っても、ジョブの updated_at は遷移のたびに進む。戻ると、画面が後の状態を古い行とみなして捨て、前の状態のまま止まる。"""
    # Arrange: 前の遷移は、時計が 1 時間進んでいたときに書かれた
    status, transition = _TRANSITIONS[name]
    before = now_ms() + 3_600_000
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                     "VALUES ('m','t','transcribing',0,16000,1,'base',1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,attempts,max_attempts,lease_owner,lease_until,created_at,updated_at) "
                     "VALUES ('j','m','transcribe_chunk',?,1,1,'w',1,1,?)", (status, before))
        # Act
        transition(conn, repo.get_job(conn, "j"))
        # Assert
        assert repo.get_job(conn, "j").updated_at == before + 1


async def test_allowed_types_excludes_summary_while_stt_running(ctx: AppContext) -> None:
    runner = JobRunner(ctx, {})
    ctx.models.allow_concurrent_stt_and_llm = False
    assert "synthesize_minutes" in runner.allowed_types()
    async with ctx.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','transcribing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('j','m','transcribe_chunk','processing',100,?,?)", (t, t))
    assert "synthesize_minutes" not in runner.allowed_types()


@pytest.mark.parametrize("status", ["leased", "processing"])
async def test_allowed_types_excludes_stt_while_summary_running(ctx: AppContext, status: str) -> None:
    """重ねない設定では、要約の実行中に STT も始めない。片方向だけだと、要約の途中で始まった STT が同じ GPU に載る。"""
    # Arrange
    runner = JobRunner(ctx, {})
    ctx.models.allow_concurrent_stt_and_llm = False
    assert "transcribe_chunk" in runner.allowed_types()
    # Act
    async with ctx.db.write() as conn:
        t = now_ms()
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) VALUES ('m','t','summarizing',0,16000,1,?,?)", (t, t))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,priority,created_at,updated_at) VALUES ('j','m','synthesize_minutes',?,300,?,?)", (status, t, t))
    # Assert: 録音中の会議の vad と、GPU を使わない merge は止めない。重ねてよい設定なら従来どおり
    types = runner.allowed_types()
    assert "transcribe_chunk" not in types and {"vad_chunk", "merge_transcript"} <= set(types)
    ctx.models.allow_concurrent_stt_and_llm = True
    assert "transcribe_chunk" in runner.allowed_types()


@pytest.mark.parametrize("fails", [False, True], ids=["completes", "fails"])
@pytest.mark.parametrize("vanished_by", ["rerun", "delete", "lease-expired"])
@pytest.mark.parametrize(("running", "blocked"), [("synthesize_minutes", "transcribe_chunk"), ("transcribe_chunk", "synthesize_minutes")])
async def test_exclusion_holds_until_the_handler_ends_even_if_its_row_vanishes(client: httpx.AsyncClient, ctx: AppContext, running: JobType, blocked: str,
                                                                              vanished_by: str, fails: bool) -> None:
    """実行中のジョブの行が消えても（STT の再実行・会議の削除・lease 切れの回収）、推論は止まらない。ハンドラが抜けるまで STT と要約を重ねない。"""
    # Arrange: 重ねない設定で、片方のハンドラが推論の途中
    ctx.models.allow_concurrent_stt_and_llm = False
    await create_meeting(client)
    async with ctx.db.write() as conn:
        repo.set_meeting_status(conn, "m-1", "transcribed")
        repo.insert_job(conn, "m-1", running)
    started, release = asyncio.Event(), asyncio.Event()

    async def infer(_ctx: AppContext, _job: Job) -> str | None:
        started.set()
        await release.wait()
        if fails:
            raise JobError("inference failed")
        return None
    other = JobRunner(ctx, {}, 1)
    task = asyncio.create_task(JobRunner(ctx, {running: infer}, 0).run_once())
    try:
        await asyncio.wait_for(started.wait(), 10)
        # Act
        if vanished_by == "rerun":
            assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
        elif vanished_by == "delete":
            assert (await delete_meeting(client, "m-1")).status_code == 204
        else:
            async with ctx.db.write() as conn:
                conn.execute("UPDATE processing_jobs SET lease_until = 0")
            assert await sweep_once(ctx.db, ctx.events) == 1
        # Assert: 行からは走っていないように見えても、もう片方は始めない
        with ctx.db.read() as conn:
            assert repo.count_jobs(conn, None, running, ["leased", "processing"]) == 0
        assert blocked not in other.allowed_types()
    finally:
        release.set()
        await asyncio.wait_for(task, 10)
    # Assert: ハンドラが抜ければ始められる
    assert blocked in other.allowed_types()


@pytest.mark.parametrize("with_model", [True, False], ids=["server-vad", "browser-vad"])
async def test_vad_publishes_the_transcribe_job_it_creates(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                           with_model: bool) -> None:
    """VAD が作った transcribe ジョブは、コミットの後に pending で流す。流さないと、lease されるまで画面のジョブ一覧に出ない。"""
    # Arrange: vad ジョブだけを実行する。流した時点の行は、コミットした内容だけが見える読み取りの接続で読む
    await _seed(client, 1)
    if not with_model:
        ctx.vad = None
    runner = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    pending: list[str] = []

    def record(_meeting_id: str, event: dict[str, Any]) -> None:
        if event["type"] == "job" and event["job"]["job_type"] == "transcribe_chunk" and event["job"]["status"] == "pending":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]) is not None
            pending.append(event["job"]["id"])
    monkeypatch.setattr(ctx.events, "publish", record)
    # Act
    assert await runner.run_once()
    # Assert
    with ctx.db.read() as conn:
        created = [j.id for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert len(created) == 1 and pending == created


async def test_schema_failure_is_regenerated_only_once(client: httpx.AsyncClient, ctx: AppContext, llm_provider: FakeSummaryProvider) -> None:
    """スキーマ不一致の再生成は 1 回だけ（基本設計 §9.4）。要約の合成が作り直した後に、ジョブの再試行がもう一度 2 回生成しない。"""
    # Arrange
    await _seed(client, 1)
    llm_provider._responses = ["{broken"] * 10
    runner = JobRunner(ctx, handlers.HANDLERS)
    # Act: backoff を待たずに再実行の機会も与える
    for _ in range(3):
        await runner.run_until_idle()
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    # Assert
    assert len(llm_provider.requests) == 2
    with ctx.db.read() as conn:
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]
        assert (job.status, job.error_class) == ("failed", "SCHEMA_VALIDATION")
        assert repo.get_meeting(conn, "m-1").status == "failed"


async def test_runner_loop_survives_failed_iteration(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """1 回の失敗（DB のロック・ディスク満杯）で常駐ループが終わらない。終わると、以後のジョブが 1 件も動かない。"""
    # Arrange: 1 回目の run_once だけ失敗させる
    runner = JobRunner(ctx, {})
    calls = 0

    async def flaky() -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database or disk is full")
        runner.stop()
        return False

    monkeypatch.setattr(runner, "run_once", flaky)
    # Act
    await asyncio.wait_for(runner.run_forever(idle_sleep_s=0.01), timeout=5)
    # Assert: 失敗の後も次の周回が回った
    assert calls == 2


async def test_heartbeat_keeps_renewing_after_a_failed_renewal(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """lease の延長が 1 回失敗しても（DB のロック・ディスク満杯）次の周で延長する。終わると、走っているジョブの lease が切れて二重に実行される。"""
    # Arrange: 1 回目の延長だけ失敗させる
    monkeypatch.setattr("minutes_local.jobs.runner.HEARTBEAT_INTERVAL_S", 0.01)
    renewed = asyncio.Event()
    calls = 0

    def flaky(*_args: object) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database is locked")
        renewed.set()
        return True

    monkeypatch.setattr(repo, "heartbeat_job", flaky)
    # Act
    beating = asyncio.create_task(JobRunner(ctx, {})._heartbeat("j"))
    await asyncio.wait_for(renewed.wait(), timeout=2)
    # Assert: 失敗の後も延長した。取り消しは握りつぶさず、取り消されたタスクとして終わる
    beating.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(beating, timeout=2)
    assert calls >= 2 and beating.cancelled()


async def test_sweeper_loop_survives_failed_iteration(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """回収ループも 1 回の失敗で終わらない。終わると、落ちたワーカーの lease が期限切れのまま回収されない。"""
    # Arrange
    stop = asyncio.Event()
    calls = 0

    async def flaky(_db: object, _events: object) -> int:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise sqlite3.OperationalError("database is locked")
        stop.set()
        return 0

    monkeypatch.setattr(sweeper, "sweep_once", flaky)
    # Act
    await asyncio.wait_for(sweeper.run_forever(ctx.db, ctx.events, stop, interval_s=0.01), timeout=5)
    # Assert
    assert calls == 2


async def test_sweeper_fails_job_whose_lease_keeps_expiring(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """実行するたびにワーカーごと落ちるジョブは、試行回数を使い切ったら failed にする（再起動のたびに永久に実行しない）。"""
    # Arrange: VAD まで進め、transcribe ジョブを待機にする
    await _seed(client, 1)
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once() is True
    # Act: lease しては結果を報告せずに落ちる、を max_attempts 回くり返す
    job_id = ""
    for attempt in range(1, 6):
        async with ctx.db.write() as conn:
            job = repo.lease_job(conn, "w-dead", ["transcribe_chunk"], now_ms())
            assert job is not None and job.attempts == attempt and job.max_attempts == 5
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
            job_id = job.id
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 6 回目は lease できず、Chunk は failed（利用者が再試行か除外を選ぶ。§12）
    async with ctx.db.write() as conn:
        assert repo.lease_job(conn, "w-new", ["transcribe_chunk"], now_ms()) is None
        failed = repo.get_job(conn, job_id)
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert failed is not None and (failed.status, failed.error_class) == ("failed", "INTERNAL")
    assert chunk is not None and chunk.stt_status == "failed"


async def _run_until_job(ctx: AppContext, runner: JobRunner, job_type: str) -> None:
    """job_type のジョブが作られるまで 1 件ずつ実行する（そのジョブ自体は実行しない）。"""
    while True:
        with ctx.db.read() as conn:
            if any(j.job_type == job_type for j in repo.list_jobs(conn, "m-1")):
                return
        assert await runner.run_once() is True


async def _expire_exhausted(ctx: AppContext, job_type: str) -> Job:
    """job_type を旧ワーカーとして lease し、試行回数を使い切った状態で lease を切らす。戻り値は旧ワーカーが持つ Job。"""
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-dead", [job_type], now_ms())
        assert job is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts, lease_until = 0 WHERE id = ?", (job.id,))
        # 保存した attempts（fencing token）を持たせる。lease 時点の Job のままだと、attempts の不一致だけで弾かれる
        stored = repo.get_job(conn, job.id)
    assert stored is not None
    return stored


async def test_summary_from_expired_lease_does_not_complete_failed_meeting(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner) -> None:
    """lease を失った旧ワーカーの要約は書かない。書くと failed のジョブと completed の会議の組になる（基本設計 §9.3）。"""
    # Arrange: 要約ジョブを抱えたワーカーが落ち、回数切れで回収されて会議は failed になる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    stale = await _expire_exhausted(ctx, "synthesize_minutes")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの要約が後から終わる
    await handlers.handle_summary(ctx, stale)
    # Assert: 要約は書かれず、会議は failed のまま
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        job = repo.get_job(conn, stale.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert meeting is not None and meeting.status == "failed"
    assert job is not None and job.status == "failed"
    assert n == 0


async def test_summary_is_not_saved_when_merge_advances_transcript_during_synthesis(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """合成の間に merge が transcript の版を進めたら、古い版の要約を保存せず、会議も completed にしない（§12.7）。

    merge の on_merge_completed が作ろうとする要約ジョブは、実行中のこの行が一意制約で先にあるので作られない。
    同じ行を pending に戻し（試行回数は戻す）、新しい版で合成し直させる。Runner の finish_job はこの試行を completed にしない。
    """
    # Arrange: 合成が終わった直後に、撮り直しの merge が版を進める
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    real = handlers.synthesize

    async def advancing(*args: Any, **kwargs: Any) -> Any:
        out = await real(*args, **kwargs)
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, "m-1")
            assert m is not None
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        return out
    monkeypatch.setattr(handlers, "synthesize", advancing)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    # Assert: 要約は無く、会議は completed でなく、同じ行が pending に戻っている
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        job = repo.get_job(conn, before.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert n == 0
    assert meeting is not None and meeting.status != "completed"
    assert job is not None and (job.status, job.lease_owner, job.attempts) == ("pending", None, before.attempts)


async def test_summary_failure_after_merge_advances_transcript_requeues_instead_of_failing(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """合成の間に merge が版を進めた後に合成が失敗したら、failed にせず同じ行を pending に戻す（試行回数は戻す。§12.7）。

    失敗は古い版に対するもの。failed にすると会議も failed になり、新しい版の要約ジョブは一意制約で作られない。
    版が進んでいなければ従来どおり失敗として記録する。
    """
    # Arrange: 合成の途中で merge が版を進め、その後に再試行しない失敗が起きる
    from minutes_local.jobs.retry import BusinessValidationError
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    advance = True

    async def failing(*_args: Any, **_kwargs: Any) -> Any:
        if advance:
            async with ctx.db.write() as conn:
                m = repo.get_meeting(conn, "m-1")
                assert m is not None
                repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        raise BusinessValidationError("empty summary")
    monkeypatch.setattr(handlers, "synthesize", failing)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        requeued = repo.get_job(conn, before.id)
        meeting = repo.get_meeting(conn, "m-1")
    # 版が進まなかった次の試行の失敗は、従来どおり failed になる
    advance = False
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        failed = repo.get_job(conn, before.id)
    # Assert
    assert requeued is not None and (requeued.status, requeued.lease_owner, requeued.attempts) == ("pending", None, before.attempts)
    assert meeting is not None and meeting.status != "failed"
    assert failed is not None and failed.status == "failed"


async def test_summary_failure_requeues_when_merge_advances_after_handler_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """ハンドラが失敗を投げた後・Runner が失敗を記録する前に merge が版を進めても、failed にせず pending に戻す（§12.7）。

    版の比較と失敗の記録が別のトランザクションだと、その間の merge を見落として failed になる。
    """
    # Arrange: 合成は版を進めずに失敗し、Runner の _on_failure に入る直前に merge が版を進める
    from minutes_local.jobs.retry import BusinessValidationError, JobError
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")

    async def failing(*_args: Any, **_kwargs: Any) -> Any:
        raise BusinessValidationError("empty summary")
    monkeypatch.setattr(handlers, "synthesize", failing)
    original = runner._on_failure

    async def advance_then_fail(job: Job, err: JobError, duration_ms: int) -> None:
        async with ctx.db.write() as conn:
            m = repo.get_meeting(conn, "m-1")
            assert m is not None
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        await original(job, err, duration_ms)
    monkeypatch.setattr(runner, "_on_failure", advance_then_fail)
    with ctx.db.read() as conn:
        before = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes")
    # Act
    assert await runner.run_once() is True
    # Assert
    with ctx.db.read() as conn:
        job = repo.get_job(conn, before.id)
        meeting = repo.get_meeting(conn, "m-1")
    assert job is not None and (job.status, job.lease_owner, job.attempts) == ("pending", None, before.attempts)
    assert meeting is not None and meeting.status != "failed"


@pytest.mark.parametrize("advanced", [True, False])
async def test_sweep_requeues_expired_summary_only_when_transcript_advanced(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch, advanced: bool) -> None:
    """要約を抱えたワーカーが合成の途中で落ち、その間に merge が版を進めていたら、Sweeper は回数切れでも failed にせず同じ行を
    pending に戻す（試行回数は戻す。§12.7）。版が同じなら従来どおり回数切れで failed にする。

    落ちたワーカーは失敗を報告しないので、合成に使った版は handle_summary が合成の前にジョブの行へ控える。
    """
    # Arrange: 回数を使い切った最後の試行が合成の途中で止まる（落ちたワーカー）。その間に merge が版を進め、lease が切れる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    started, never = asyncio.Event(), asyncio.Event()

    async def stuck(*_args: Any, **_kwargs: Any) -> Any:
        started.set()
        await never.wait()
    monkeypatch.setattr(handlers, "synthesize", stuck)
    async with ctx.db.write() as conn:
        leased = repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms())
        assert leased is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (leased.id,))
        job = repo.get_job(conn, leased.id)
    assert job is not None
    task = asyncio.create_task(handlers.handle_summary(ctx, job))
    await started.wait()
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None
        if advanced:
            repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    # Act
    try:
        swept = await sweep_once(ctx.db, ctx.events)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
    # Assert
    assert swept == 1
    assert after is not None and meeting is not None
    if not advanced:
        assert (after.status, after.error_class) == ("failed", "INTERNAL")
        assert meeting.status == "failed"
        return
    assert (after.status, after.lease_owner, after.attempts) == ("pending", None, job.attempts - 1)
    assert meeting.status != "failed"
    # 次の試行が版を控える前に落ちたら、前の試行が控えた古い版で比べない（lease で消す）。回数切れで failed になる
    again = await _expire_exhausted(ctx, "synthesize_minutes")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        last = repo.get_job(conn, again.id)
    assert last is not None and last.status == "failed"



async def test_committed_summary_is_not_requeued_when_transcript_advanced_before_lease_expired(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """要約をコミットした後、Runner の finish_job の前にワーカーが落ち、その後に transcript の版が進んでも、Sweeper は
    古い版に対する試行として戻さない（§14・§12.7。戻すと利用者の操作に限る「進んだ後の再生成」が自動で走る）。
    要約と同じトランザクションでジョブを completed にしている（repo.mark_job_committed）。版が同じときは
    test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired。
    """
    # Arrange: 回数を使い切った最後の試行が要約をコミットし、finish_job の前に落ちる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    async with ctx.db.write() as conn:
        leased = repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms())
        assert leased is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (leased.id,))
        job = repo.get_job(conn, leased.id)
        assert job is not None and repo.mark_processing(conn, job.id, "w-dead", job.model_name)
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        m = repo.get_meeting(conn, "m-1")
        assert m is not None
        repo.update_meeting(conn, "m-1", transcript_version=m.transcript_version + 1)
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    # Act
    swept = await sweep_once(ctx.db, ctx.events)
    # Assert: 回収せず、ジョブは completed・会議は completed のまま。要約は 1 版だけ
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert swept == 0
    assert after is not None and after.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert n == 1


async def test_committed_summary_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """要約のコミット後に Runner の完了の記録が失敗しても、job（completed）と meeting_status を流す（§13）。行は completed なので
    Sweeper も拾わず、ここで流さないと画面は summarizing のまま止まる。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act: 失敗は隠さない（run_forever が記録して続ける）
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["type"], e["job"]["status"] if e["type"] == "job" else e.get("status")) for e in published]
    assert events[-3:] == [("summary_version", None), ("job", "completed"), ("meeting_status", "completed")]


async def test_committed_transcribe_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の結果のコミット後に Runner の完了の記録が失敗しても、job（completed）を流す（要約と同じ。Sweeper も拾わない行）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"]) for e in published if e["type"] == "job"]
    assert events[-1] == ("transcribe_chunk", "completed")


async def test_committed_merge_publishes_completion_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """merge のコミット後に Runner の完了の記録が失敗しても、job（completed）と meeting_status を流す（STT・要約と同じ。Sweeper も拾わない行）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"]) if e["type"] == "job" else (e["type"], e.get("status")) for e in published]
    assert events[-2:] == [("merge_transcript", "completed"), ("meeting_status", "transcribed")]


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_unreadable_job_publishes_its_failure_even_when_finish_job_raises(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """録音を読めなかった失敗は、ハンドラが先にコミットする。Runner の記録が失敗しても、job（failed）を流す（Sweeper も拾わない行なので、
    ここで流さないと画面が processing のまま止まる）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))

    def locked(*_args: Any, **_kwargs: Any) -> bool:
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(repo, "finish_job", locked)
    # Act
    with pytest.raises(sqlite3.OperationalError):
        await runner.run_once()
    # Assert
    events = [(e["job"]["job_type"], e["job"]["status"], e["job"]["error_class"]) for e in published if e["type"] == "job"]
    assert events[-1] == (job_type, "failed", "INVALID_AUDIO")


@pytest.mark.parametrize(("job_type", "created_type"), [
    ("vad_chunk", "transcribe_chunk"), ("transcribe_chunk", "merge_transcript"), ("merge_transcript", "synthesize_minutes")])
async def test_created_job_is_published_without_reading_after_the_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                         monkeypatch: pytest.MonkeyPatch, job_type: str, created_type: str) -> None:
    """ハンドラが作ったジョブのイベントは、作ったトランザクションの中で確定する。コミットの後に読み直すと、その読み取りの失敗で
    pending のイベントが流れず、画面は lease されるまで待ちのジョブを知らない（§13）。"""
    # Arrange: 作ったジョブが見えるようになった（コミットした）後の読み取りは、すべて失敗する
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    real_read = ctx.db.read

    @contextmanager
    def failing_after_commit() -> Iterator[sqlite3.Connection]:
        with real_read() as conn:
            if any(j.job_type == created_type for j in repo.list_jobs(conn, "m-1")):
                raise sqlite3.OperationalError("database is locked")
            yield conn
    monkeypatch.setattr(ctx.db, "read", failing_after_commit)
    # Act
    assert await runner.run_once() is True
    # Assert: 作ったジョブと、そのときの会議の状態が流れる
    at = [i for i, e in enumerate(published) if e["type"] == "job" and (e["job"]["job_type"], e["job"]["status"]) == (created_type, "pending")]
    assert len(at) == 1 and published[at[0] + 1]["type"] == "meeting_status"


@pytest.mark.parametrize(("job_type", "failing"), [
    ("vad_chunk", "transcribe_chunk"), ("transcribe_chunk", "merge_transcript"),       # 作ったジョブのイベント
    ("merge_transcript", "transcript_version"), ("synthesize_minutes", "summary_version")])
async def test_failed_notification_does_not_rerun_a_committed_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
                                                                  job_type: str, failing: str) -> None:
    """コミットの後の配信の失敗を Runner へ伝えない。伝えると、completed にした行が retrying に戻り（lease は Runner が外すまで残っている）、
    終わった merge・要約をもう一度行って版だけが進む。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    published: list[str] = []

    def publish(_meeting_id: str, event: dict[str, Any]) -> None:
        if failing in (event["type"], event.get("job", {}).get("job_type")):
            raise RuntimeError("publish failed")
        published.append(event["type"])
    monkeypatch.setattr(ctx.events, "publish", publish)
    # Act
    with caplog.at_level(logging.ERROR):
        assert await runner.run_once() is True
    # Assert: ジョブは完了のまま。失敗は記録し、ほかのイベントは流す
    with ctx.db.read() as conn:
        [job] = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == job_type]
    assert (job.status, job.error_class) == ("completed", None)
    assert any(r.exc_info is not None and "publish failed" in str(r.exc_info[1]) for r in caplog.records)
    assert "job" in published


@pytest.mark.parametrize("job_type", ["vad_chunk", "merge_transcript"])
async def test_vad_or_merge_failure_keeps_meeting_transcribing_until_retry(client: httpx.AsyncClient, ctx: AppContext,
                                                                          runner: JobRunner, job_type: str) -> None:
    """vad / merge の失敗では会議を failed にしない（failed は merge 済みを意味する。§21.1 MERGED_STATUSES）。再試行で進む（§14）。"""
    # Arrange
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    failed = await _expire_exhausted(ctx, job_type)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 会議は transcribing。vad の失敗では Chunk も pending のまま残り、merge を作らない
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert meeting is not None and meeting.status == "transcribing"
    if job_type == "vad_chunk":
        assert chunk is not None and chunk.stt_status == "pending"
        assert "merge_transcript" not in types
    # 除外の対象ではなく、失敗したジョブの再試行で完了まで進む
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 0
    assert (await client.post(f"/v1/jobs/{failed.id}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_sweeper_publishes_recovered_jobs_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """回収したジョブと会議の状態を SSE に流す（流さないと画面が processing のまま止まる）。流すのはコミットの後。"""
    # Arrange: vad ジョブ 2 件を旧ワーカーが抱えたまま落ちる。1 件は回数が残り、1 件は使い切っている
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        requeued = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms())
        exhausted = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms())
        assert requeued is not None and exhausted is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE meeting_id = 'm-1'")
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts WHERE id = ?", (exhausted.id,))
    # 配信した時点で、別の接続から読めた（コミット済みの）状態も記録する
    seen: list[tuple[dict[str, Any], str | None]] = []

    def spy(meeting_id: str, event: dict[str, Any]) -> None:
        with ctx.db.read() as conn:
            if event["type"] == "job":
                job = repo.get_job(conn, event["job"]["id"])
                seen.append((event, job.status if job else None))
            else:
                meeting = repo.get_meeting(conn, meeting_id)
                seen.append((event, meeting.status if meeting else None))

    monkeypatch.setattr(ctx.events, "publish", spy)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 2
    # Assert: pending に戻したジョブと failed にしたジョブの両方を、コミット済みの状態で流す。会議の状態は 1 回
    jobs = {e["job"]["id"]: (e["job"]["status"], committed) for e, committed in seen if e["type"] == "job"}
    assert jobs == {requeued.id: ("pending", "pending"), exhausted.id: ("failed", "failed")}
    assert [(e["status"], committed) for e, committed in seen if e["type"] == "meeting_status"] == [("transcribing", "transcribing")]


async def test_sweeper_publishes_recovered_jobs_without_reading_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """コミット後の読み直しが失敗しても回収したジョブを流す。次の周は回収済みのジョブを選ばないので、ここで落とすと二度と流れない。"""
    # Arrange: vad ジョブを旧ワーカーが抱えたまま落ち、コミット後の読み取りは失敗する
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-dead", ["vad_chunk"], now_ms(), lease_ms=1)
        assert job is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: events.append(event))

    def broken_read() -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ctx.db, "read", broken_read)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    assert [(e["type"], e.get("job", {}).get("status", e.get("status"))) for e in events] == [
        ("job", "pending"), ("meeting_status", "transcribing")]


@pytest.mark.parametrize("outcome", ["completed", "retrying"])
async def test_runner_publishes_job_events_without_reading_after_commit(client: httpx.AsyncClient, ctx: AppContext,
                                                                       runner: JobRunner, monkeypatch: pytest.MonkeyPatch,
                                                                       outcome: str) -> None:
    """Runner は流す job と meeting_status を書き込みトランザクションの中で確定し、コミット後に読み直さない（§13。Sweeper と同じ）。
    開始の後の読み直しが失敗するとハンドラが走らずに lease 切れまで止まり、完了・失敗の後の読み直しが失敗するとイベントが二度と流れない。"""
    # Arrange: vad ジョブだけを lease させ（allowed_types は DB を読むので固定する）、ハンドラは DB を読まない Fake にする。
    # lease の後の読み取りはすべて失敗する
    await _seed(client, 1)
    ran: list[str] = []

    async def fake_handler(_ctx: AppContext, job: Job) -> str | None:
        ran.append(job.id)
        if outcome == "retrying":
            raise RuntimeError("handler failed")   # INTERNAL の再試行可能な失敗。1 回目なので retrying
        return None

    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    monkeypatch.setitem(runner.handlers, "vad_chunk", fake_handler)
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: events.append(event))
    committed_read = ctx.db.read

    def broken_read() -> Any:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ctx.db, "read", broken_read)
    # Act
    assert await runner.run_once()
    # Assert: ハンドラは走り、開始と終わりの job と meeting_status を、コミット済みの状態で流す
    assert len(ran) == 1
    with committed_read() as conn:
        job = repo.get_job(conn, ran[0])
        meeting = repo.get_meeting(conn, "m-1")
    assert job is not None and job.status == outcome and meeting is not None
    assert [(e["type"], e["job"]["status"] if e["type"] == "job" else e["status"]) for e in events] == [
        ("job", "processing"), ("meeting_status", meeting.status), ("job", outcome), ("meeting_status", meeting.status)]


async def test_committed_transcribe_is_not_recovered_and_does_not_block_the_merge(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  runner: JobRunner) -> None:
    """結果をコミットした後・finish_job の前にワーカーが落ち、最後の試行の lease が切れても、Sweeper はジョブを failed にしない。
    failed にすると、Chunk は completed なのに、利用者が再試行か除外をするまで merge が作られない（§14 repo.mark_job_committed）。"""
    # Arrange: 2 件のうち 1 件目の STT が、結果のコミットの直後に落ちた（最後の試行）。もう 1 件はまだ終わっていない
    await _seed(client, 2)
    for _ in range(2):
        assert await runner.run_once() is True       # vad
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 0
    await runner.run_until_idle()
    # Assert: 利用者の操作なしに、残りの STT の後で merge と要約まで進む
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
        meeting = repo.get_meeting(conn, "m-1")
        chunk_ids = {s.chunk_id for s in repo.list_segments(conn, "m-1")}
    assert after is not None and after.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert len(chunk_ids) == 2


@pytest.mark.parametrize("exhausted", [False, True], ids=["attempts-left", "last-attempt"])
async def test_committed_merge_is_not_recovered_and_does_not_reopen_the_meeting(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                exhausted: bool) -> None:
    """merge が書き込みをコミットした後・finish_job の前にワーカーが落ちて lease が切れても、Sweeper は merge を戻さず、failed にもしない。
    戻すと、同じ内容で版だけが進み、要約まで終えた会議が transcribed に戻る（要約ジョブは一意制約で作り直されない）。"""
    # Arrange: merge のコミットの直後にワーカーが落ち、lease が切れる前に要約まで終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    async with ctx.db.write() as conn:
        merge = repo.lease_job(conn, "w-dead", ["merge_transcript"], now_ms())
        assert merge is not None and repo.mark_processing(conn, merge.id, "w-dead", None)
    await handlers.handle_merge(ctx, merge)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (merge.id,))
        if exhausted:
            conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (merge.id,))
    # Act
    swept = await sweep_once(ctx.db, ctx.events)
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, merge.id)
        meeting = repo.get_meeting(conn, "m-1")
    assert swept == 0
    assert after is not None and after.status == "completed"
    assert meeting is not None and (meeting.status, meeting.transcript_version) == ("completed", 1)


async def _expire_as_uncommitted(ctx: AppContext, job: Job) -> None:
    """結果をコミットした試行を、最後の試行の lease 切れにする。handle_transcribe は結果と同じトランザクションでジョブも completed にする
    （repo.mark_job_committed）ので、その印を外して、「Chunk は completed、ジョブは failed」の組（完了済みの Chunk の再試行）を作る。"""
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'processing', lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))


async def test_sweeper_keeps_chunk_completed_by_worker_before_lease_expired(client: httpx.AsyncClient, ctx: AppContext,
                                                                            runner: JobRunner) -> None:
    """結果をコミットした transcribe のジョブが failed で確定しても、Chunk を failed に戻さない（今は mark_job_committed で起きない。念のため）。"""
    # Arrange: transcribe の結果は書けたが、完了報告の前に lease が切れて回数も使い切った
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: ジョブは failed だが、書き込み済みの結果は残る（再試行・除外のどちらでも gap にならない。§14）
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        swept = repo.get_job(conn, job.id)
    assert swept is not None and swept.status == "failed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_transcribe_retry_after_committed_result_keeps_chunk_completed(client: httpx.AsyncClient, ctx: AppContext,
                                                                             runner: JobRunner) -> None:
    """結果のコミット後に回収された transcribe ジョブを再試行しても Chunk を queued に戻さない。再試行が失敗しても completed のまま（§14）。"""
    # Arrange: transcribe の結果は書けたが、完了報告の前に lease が切れて回数切れで回収された
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 再試行し、その再試行もワーカーが落ちて回数切れで回収される（ハンドラの実装に依らず失敗させる）
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    with ctx.db.read() as conn:
        after_retry = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    await _expire_exhausted(ctx, "transcribe_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 再試行の受付でも失敗の後でも Chunk は completed。書き込み済みの segments は gap にならない
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        retried = repo.get_job(conn, job.id)
    assert after_retry is not None and after_retry.stt_status == "completed"
    assert retried is not None and retried.status == "failed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_transcribe_retry_replaces_segments_and_remerges(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                               stt_provider: FakeSTTProvider) -> None:
    """結果のコミット後に回収された transcribe の再試行は、Chunk の segments を置き換え、終わっていた merge を作り直す（§14）。"""
    # Arrange: 1 回目の結果（3 件）を書いた後、完了報告の前に lease が切れて回数切れで回収される。
    # 1 回目のコミットで作られた merge と要約は、回収とは関係なく先に終わる
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05), STTSegment(10.0, 15.0, "旧い二", -0.2, 0.05),
                STTSegment(20.0, 25.0, "旧い三", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05), STTSegment(12.0, 18.0, "新しい二", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        merged = repo.get_meeting(conn, "m-1")
    assert merged is not None and merged.transcript_version == 1
    # Act: 1 回目と件数・区切りの違う結果を返す再試行
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    await runner.run_until_idle()
    # Assert: Chunk には新しい結果だけが残り、merge が作り直されて版が上がり、transcript にも新しい結果だけが載る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        retried = repo.get_job(conn, job.id)
    assert all_texts == ["新しい一", "新しい二"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一", "新しい二"]
    assert retried is not None and retried.status == "completed"
    # 要約は自動では作り直さない（手動 STT と同じ。transcribed に戻る）
    assert meeting.status == "transcribed"


async def test_transcribe_retry_keeps_published_transcript_until_remerge_commits(client: httpx.AsyncClient, ctx: AppContext,
                                                                                runner: JobRunner, stt_provider: FakeSTTProvider,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """撮り直した結果は、作り直す merge のコミットまで公開中の版を変えない。merge が失敗しても公開中の版は残る（§12 handle_transcribe）。"""
    # Arrange: 1 回目の結果で merge まで終え（版 1）、結果のコミット後に回収された transcribe を撮り直す
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05), STTSegment(10.0, 15.0, "旧い二", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    while True:
        with ctx.db.read() as conn:
            retried = repo.get_job(conn, job.id)
        if retried is not None and retried.status == "completed":
            break
        assert await runner.run_once() is True
    # Assert 1: 撮り直しをコミットしても、merge の前は版 1 がそのまま読める
    with ctx.db.read() as conn:
        before = [s.text for s in repo.list_segments(conn, "m-1", merged_version=1)]
    assert before == ["旧い一", "旧い二"]

    # Act 2: 作り直す merge が、入れ替えと版の更新を書いた後で失敗する
    real_run_merge = handlers.run_merge

    def crashing_merge(conn: sqlite3.Connection, meeting_id: str, th: Any) -> Any:
        real_run_merge(conn, meeting_id, th)
        raise RuntimeError("merge crashed")

    monkeypatch.setattr(handlers, "run_merge", crashing_merge)
    async with ctx.db.write() as conn:
        merge_job = repo.lease_job(conn, "w-merge", ["merge_transcript"], now_ms())
        assert merge_job is not None
    with pytest.raises(RuntimeError):
        await handlers.handle_merge(ctx, merge_job)
    # Assert 2: 入れ替えごと巻き戻り、版 1 が残る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        after_crash = [s.text for s in repo.list_segments(conn, "m-1", merged_version=1)]
    assert meeting is not None and meeting.transcript_version == 1
    assert after_crash == ["旧い一", "旧い二"]

    # Act 3: merge をやり直す
    monkeypatch.undo()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (merge_job.id,))
    assert await sweep_once(ctx.db, ctx.events) == 1
    await runner.run_until_idle()
    # Assert 3: 版 2 は新しい結果だけになり、置き場は空になる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        staged = conn.execute("SELECT COUNT(*) AS n FROM staged_segments").fetchone()["n"]
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and all_texts == ["新しい一"]
    assert staged == 0 and marks == 0


async def test_transcribe_retry_during_merge_schedules_followup_merge(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                       stt_provider: FakeSTTProvider,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    """merge の書き込みの後・完了の記録の前にコミットした撮り直しは、その merge の完了後に作り直す merge が入れ替える（§14）。"""
    # Arrange: 1 回目の結果のコミット後に transcribe が回収され、その結果で merge が作られている
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # merge のハンドラが入れ替えと版 1 をコミットした後（ジョブはまだ processing）に、撮り直しをコミットする
    real_merge = runner.handlers["merge_transcript"]
    retried_during_merge = False

    async def merge_then_retry(c: AppContext, merge_job: Job) -> str | None:
        nonlocal retried_during_merge
        result = await real_merge(c, merge_job)
        if not retried_during_merge:
            retried_during_merge = True
            stt_provider.script = second
            assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
            async with c.db.write() as conn:
                again = repo.lease_job(conn, "w-retry", ["transcribe_chunk"], now_ms())
                assert again is not None
            await handlers.handle_transcribe(c, again)
            async with c.db.write() as conn:
                assert repo.finish_job(conn, again.id, "w-retry", again.attempts, "completed")
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_retry)   # HANDLERS は共有なのでテスト後に戻す
    published: list[dict] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner.run_until_idle()
    # Assert: 消した最初の merge の完了と、作り直した merge（pending）のイベントが流れる
    merges = [e["job"] for e in published if e.get("type") == "job" and e["job"]["job_type"] == "merge_transcript"]
    completed = [j["id"] for j in merges if j["status"] == "completed"]
    assert len(set(completed)) == 2
    assert completed[-1] in {j["id"] for j in merges if j["status"] == "pending"}
    # Assert: 作り直した merge が撮り直しを入れ替え、版 2 は新しい結果だけになる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        pending = repo.has_replacements(conn, "m-1")
    assert retried_during_merge
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and pending is False


async def _stage_retry_while_merge_runs(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                        stt_provider: FakeSTTProvider, commit_merge: bool) -> Job:
    """merge を旧ワーカーとして lease し（commit_merge なら書き込みまでコミットし）、その間に撮り直しを staged に置く。

    その後、merge の lease を回数切れの状態で切らす。戻り値は旧ワーカーが持つ merge の Job
    """
    def first(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(0.0, 5.0, "旧い一", -0.2, 0.05)]

    def second(req: STTRequest) -> list[STTSegment]:
        return [STTSegment(1.0, 8.0, "新しい一", -0.2, 0.05)]

    # 1 回目の結果のコミット後に transcribe が回収され（再試行できる failed）、その結果で merge が作られている
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stt_provider.script = first
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["transcribe_chunk"], now_ms())
        assert job is not None
    await handlers.handle_transcribe(ctx, job)
    await _expire_as_uncommitted(ctx, job)
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        merge = repo.lease_job(conn, "w-merge", ["merge_transcript"], now_ms())
        assert merge is not None and repo.mark_processing(conn, merge.id, "w-merge", None)
    if commit_merge:
        await handlers.handle_merge(ctx, merge)   # 入れ替えと版 1 をコミットする（finish_job はまだ）
    # merge が processing の間に撮り直しをコミットする（handle_transcribe は staged に置き、merge の行を消さない）
    stt_provider.script = second
    assert (await client.post(f"/v1/jobs/{job.id}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        again = repo.lease_job(conn, "w-retry", ["transcribe_chunk"], now_ms())
        assert again is not None
    await handlers.handle_transcribe(ctx, again)
    async with ctx.db.write() as conn:
        assert repo.finish_job(conn, again.id, "w-retry", again.attempts, "completed")
        assert repo.has_replacements(conn, "m-1")
        # merge の行と撮り直しを同じミリ秒にする（時刻の大小では前後が分からない。前後は撮り直しが記録した merge の id で決める）
        conn.execute("UPDATE processing_jobs SET created_at = (SELECT created_at FROM segment_replacements WHERE meeting_id = 'm-1') "
                     "WHERE id = ?", (merge.id,))
        # merge のワーカーが finish_job の前に落ち、回数を使い切っている
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (merge.id,))
    return merge


async def test_committed_merge_expiring_after_staged_retry_schedules_followup_merge(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """merge が書き込みをコミットした後・finish_job の前にワーカーが落ちても、その間に置いた撮り直しは、作り直した merge が入れ替える（§14）。
    コミットした merge は completed なので、撮り直しの完了がその行を消して merge を作り直す（Sweeper の回収を待たない）。"""
    # Arrange
    await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=True)
    # Act: Sweeper が回収するものは無い。作り直した merge を実行する
    assert await sweep_once(ctx.db, ctx.events) == 0
    with ctx.db.read() as conn:
        merges = [j.status for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
    await runner.run_until_idle()
    # Assert: merge は作り直されて pending。版 2 は新しい結果だけになる
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        latest = [s.text for s in repo.list_segments(conn, "m-1", merged_version=2)]
        pending = repo.has_replacements(conn, "m-1")
    assert merges == ["pending"]
    assert meeting is not None and meeting.transcript_version == 2
    assert latest == ["新しい一"] and pending is False


async def test_merge_failing_without_commit_is_not_recreated_endlessly(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """書き込みの前に落ちて回数切れになった merge も 1 度は作り直すが、作り直した merge も落ちて回数切れになれば、それ以上作らない
    （撮り直しはその行より前に置かれている。落ち続ける merge を際限なく作り直さない。§8 fail_exhausted_expired）。"""
    # Arrange: 書き込みをコミットしない merge の間に撮り直しを置く。回収で 1 度だけ作り直される
    await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    assert await sweep_once(ctx.db, ctx.events) == 1
    # 作り直した merge も、書き込みの前に落ちて回数を使い切る
    async with ctx.db.write() as conn:
        rerun = repo.lease_job(conn, "w-dead", ["merge_transcript"], now_ms())
        assert rerun is not None
        conn.execute("UPDATE processing_jobs SET attempts = max_attempts, lease_until = 0 WHERE id = ?", (rerun.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: merge は作り直した行が failed で残るだけで、新しい行を作らない。撮り直しは利用者の再試行を待つ
    with ctx.db.read() as conn:
        merges = [(j.id, j.status) for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
        pending = repo.has_replacements(conn, "m-1")
    assert merges == [(rerun.id, "failed")] and pending is True
    assert (await client.post(f"/v1/jobs/{rerun.id}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.has_replacements(conn, "m-1") is False


async def test_failed_merge_replaced_for_staged_retry_still_publishes_its_failure(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
        monkeypatch: pytest.MonkeyPatch) -> None:
    """ハンドラの失敗で merge が failed になり、入れ替え待ちの撮り直しのために後続処理がその行を消して作り直しても、
    失敗のイベントを流す（§12 rerun_merge_for_staged。消した後は行を引けないので、消す前に控えた行を流す）。"""
    # Arrange: merge の間に撮り直しを置き、merge のワーカー（Runner）が回数を使い切った最後の試行で、書き込みの前に失敗する
    leased = await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    with ctx.db.read() as conn:
        merge = repo.get_job(conn, leased.id)   # 回数を使い切った max_attempts を持たせる（lease 時点の Job は前の上限のまま）
    assert merge is not None
    runner.owner = "w-merge"
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner._on_failure(merge, JobError("merge crashed"), 0)
    # Assert: failed の行は消えて作り直した merge が pending で残り、イベントは failed → 作り直した merge の順に流れる
    with ctx.db.read() as conn:
        merges = [(j.id, j.status) for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]
    assert len(merges) == 1 and merges[0][0] != merge.id and merges[0][1] == "pending"
    jobs = [(e["job"]["id"], e["job"]["status"]) for e in published if e["type"] == "job"]
    assert jobs == [(merge.id, "failed"), merges[0]]
    assert any(e["type"] == "meeting_status" for e in published)


async def test_vad_from_expired_lease_does_not_advance_chunk(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """lease を失った旧ワーカーの VAD 結果は書かない。書くと failed の vad ジョブを残したまま Chunk が進む（基本設計 §9.3）。"""
    # Arrange: vad ジョブを抱えたワーカーが落ち、回数切れで回収される
    await _seed(client, 1)
    stale = await _expire_exhausted(ctx, "vad_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの VAD が後から終わる
    await handlers.handle_vad(ctx, stale)
    # Assert: Chunk は pending のまま、transcribe ジョブも作らない
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert chunk is not None and chunk.stt_status == "pending"
    assert "transcribe_chunk" not in types


async def test_vad_from_expired_lease_does_not_mark_chunk_missing(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """lease を失った旧ワーカーが音声を読めなくても、Chunk を missing にしない。例外は投げる（基本設計 §9.3）。"""
    # Arrange: vad ジョブを抱えたワーカーが落ちて回収された後、その Chunk のファイルが読めなくなる
    await _seed(client, 1)
    stale = await _expire_exhausted(ctx, "vad_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        before = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert before is not None
    (ctx.settings.data_dir / before.local_path).write_bytes(b"corrupted")
    # Act / Assert: 失敗は Runner の失敗処理へ渡す（旧ワーカーの報告は finish_job が無視する）
    with pytest.raises(InvalidAudioError):
        await handlers.handle_vad(ctx, stale)
    with ctx.db.read() as conn:
        after = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert after is not None and after.save_status == before.save_status


async def test_vad_does_not_mark_chunk_missing_after_repair(client: httpx.AsyncClient, ctx: AppContext,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """VAD が音声を読めなかった後、missing を書く前に再 PUT の修復がファイルを書き戻していれば、missing にせず VAD を続ける。"""
    # Arrange: VAD が読む時点ではファイルが壊れていて、VAD が書き込みロックを取る直前に修復が書き戻す
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    path = ctx.settings.data_dir / chunk.local_path
    original = path.read_bytes()
    path.write_bytes(b"corrupted")
    real_write = ctx.db.write

    def write_after_repair():  # type: ignore[no-untyped-def]
        path.write_bytes(original)     # 修復は書き込みロックの下で書き戻す。VAD のトランザクションより先にコミットした
        return real_write()
    monkeypatch.setattr(ctx.db, "write", write_after_repair)
    # Act
    await handlers.handle_vad(ctx, vad)
    # Assert: Chunk は missing にならず、VAD の結果で次へ進む
    monkeypatch.undo()
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"
    assert after.stt_status != "pending"


async def _fail_on_missing_audio(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """1 Chunk の会議を job_type の直前まで進め、録音を消して INVALID_AUDIO で失敗させる。戻り値は failed のジョブ。"""
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        job = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == job_type)
        missing = repo.get_chunk(conn, chunk.id)
    assert (job.status, job.error_class) == ("failed", "INVALID_AUDIO")
    assert missing is not None and missing.save_status == "missing"
    return job


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_restarts_the_job_that_failed_on_missing_audio(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """録音が無くて failed になった VAD・STT は、同じ内容の再 PUT が録音を書き戻したら待機に戻る。戻さないと、録音は直ったのに、
    利用者がジョブを再試行するまで会議が止まる（確定の再送は、確定済みの会議にジョブを作らない）。"""
    # Arrange
    job = await _fail_on_missing_audio(client, ctx, runner, job_type)
    published: list[dict[str, Any]] = []
    real_publish = ctx.events.publish
    monkeypatch.setattr(ctx.events, "publish", lambda meeting_id, event: (published.append(event), real_publish(meeting_id, event)))
    # Act
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    # Assert: 待機に戻ったことを流し、完了まで進む
    assert [(e["job"]["id"], e["job"]["status"]) for e in published if e["type"] == "job"] == [(job.id, "pending")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert meeting is not None and meeting.status == "completed"
    assert chunk is not None and chunk.stt_status == "completed"


async def test_repair_does_not_restart_an_excluded_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """利用者が除外した STT は、録音を書き戻しても再開しない（除外は利用者の判断。gap のまま merge が進んでいる）。"""
    # Arrange
    job = await _fail_on_missing_audio(client, ctx, runner, "transcribe_chunk")
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    # Act
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, job.id)
    assert after is not None and after.status == "cancelled"


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_between_the_missing_mark_and_the_failure_record_restarts_the_job(client: httpx.AsyncClient, ctx: AppContext,
                                                                                       runner: JobRunner, job_type: str) -> None:
    """ハンドラが missing と一緒に failed を記録した後・Runner が失敗を記録する前に、修復の再 PUT が入る（確かめ直しの間ロックを待った PUT は、
    必ずこの間に入る）。PUT が待機に戻したジョブを、後から来た Runner の記録が failed に戻さない。"""
    # Arrange: ハンドラが missing を書いて失敗した直後に、修復の PUT が終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()
    repairs = 0

    async def fail_then_repair(c: AppContext, job: Job) -> str | None:
        nonlocal repairs
        try:
            return await handlers.HANDLERS[job_type](c, job)
        except InvalidAudioError:
            repairs += 1
            assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
            raise
    racing = JobRunner(ctx, {**handlers.HANDLERS, job_type: fail_then_repair})
    # Act
    await racing.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
    assert repairs == 1
    assert meeting is not None and meeting.status == "completed"


async def test_vad_repair_recheck_is_bounded_and_does_not_mark_missing_on_timeout(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """読めなかった後の修復の確かめ直し（書き込みロックの下）が上限を超えたら、missing にせず、ロックを手放して TIMEOUT で再試行に回す。"""
    # Arrange: VAD はファイルを読めず、確かめ直しの読み取りは止まったままになる（取り外し中の記憶装置など）
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).write_bytes(b"corrupted")
    release = threading.Event()

    def hanging(*_args: object, **_kwargs: object) -> bytes | None:
        release.wait(10)
        return None
    monkeypatch.setattr(handlers, "_read_stored_pcm", hanging)
    monkeypatch.setattr(handlers, "VAD_RECHECK_TIMEOUT_S", 0.05, raising=False)
    try:
        # Act
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handlers.handle_vad(ctx, vad), 2)
        # Assert: 書き込みロックは手放している（すぐに取れる）
        async with asyncio.timeout(1):
            async with ctx.db.write() as conn:
                after = repo.get_chunk(conn, chunk.id)
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる（残すと pytest の終了を待たせる）
    assert after is not None and after.save_status != "missing"


async def test_vad_repair_recheck_keeps_capacity_while_timed_out_reads_run(client: httpx.AsyncClient, ctx: AppContext,
                                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    """打ち切った確かめ直しの読み取りは、スレッドが終わるまで専用の枠を占める。枠が無ければ読み取りを始めずに TIMEOUT にする。

    共有の executor（asyncio.to_thread）で読むと、止まった読み取りが積み重なって VAD・STT などの to_thread まで止める。
    読み取りのスレッドはデーモンで、止まったままでもサーバーの終了を止めない（ThreadPoolExecutor のワーカーは終了時に join される）。
    """
    # Arrange: 専用の枠をこのテスト用に作り直す（他のテストと共有しない）。読み取りは止まったままになる
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
        assert vad is not None
        chunk = repo.get_chunk(conn, vad.chunk_id or "")
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).write_bytes(b"corrupted")
    release = threading.Event()
    started: list[bool] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes | None:
        started.append(threading.current_thread().daemon)
        release.wait(10)
        return None
    monkeypatch.setattr(handlers, "_recheck_slots", threading.BoundedSemaphore(handlers.VAD_RECHECK_MAX_WORKERS))
    monkeypatch.setattr(handlers, "_read_stored_pcm", hanging)
    monkeypatch.setattr(handlers, "VAD_RECHECK_TIMEOUT_S", 0.05)
    errors: list[str] = []
    try:
        # Act: 枠の数より 1 回多く VAD を走らせる（どれも打ち切られ、読み取りのスレッドは止まったまま）
        for _ in range(handlers.VAD_RECHECK_MAX_WORKERS + 1):
            with pytest.raises(JobTimeoutError) as info:
                await asyncio.wait_for(handlers.handle_vad(ctx, vad), 2)
            errors.append(str(info.value))
        # Assert: 読み取りを始めたのは枠の数だけ。最後の 1 回は始めずに TIMEOUT になり、共有の executor は使わない
        assert started == [True] * handlers.VAD_RECHECK_MAX_WORKERS   # 止まったままでも終了を止めないデーモンのスレッド
        assert "busy" in errors[-1]
        assert await asyncio.wait_for(asyncio.to_thread(lambda: "free"), 1) == "free"
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"


async def test_transcribe_from_expired_lease_does_not_mark_chunk_missing(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner) -> None:
    """lease を失った旧ワーカーの STT が音声を読めなくても、Chunk を missing にしない。例外は投げる（基本設計 §9.3・handle_vad と同じ）。"""
    # Arrange: transcribe ジョブを抱えたワーカーが落ちて回収された後、その Chunk のファイルが読めなくなる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    stale = await _expire_exhausted(ctx, "transcribe_chunk")
    assert await sweep_once(ctx.db, ctx.events) == 1
    with ctx.db.read() as conn:
        before = repo.get_chunk(conn, stale.chunk_id or "")
    assert before is not None
    (ctx.settings.data_dir / before.local_path).write_bytes(b"corrupted")
    # Act / Assert: 失敗は Runner の失敗処理へ渡す（旧ワーカーの報告は finish_job が無視する）
    with pytest.raises(InvalidAudioError):
        await handlers.handle_transcribe(ctx, stale)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, before.id)
    assert after is not None and after.save_status == before.save_status


async def test_transcribe_does_not_mark_chunk_missing_after_repair(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    """STT が音声を読めなかった後、missing を書く前に再 PUT の修復がファイルを書き戻していれば、missing にせず STT を続ける。"""
    # Arrange: STT が読む時点ではファイルが壊れていて、STT が書き込みロックを取る直前に修復が書き戻す
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms())
        assert job is not None
        chunk = repo.get_chunk(conn, job.chunk_id or "")
    assert chunk is not None
    path = ctx.settings.data_dir / chunk.local_path
    original = path.read_bytes()
    path.write_bytes(b"corrupted")
    real_write = ctx.db.write

    def write_after_repair():  # type: ignore[no-untyped-def]
        path.write_bytes(original)     # 修復は書き込みロックの下で書き戻す。STT のトランザクションより先にコミットした
        return real_write()
    monkeypatch.setattr(ctx.db, "write", write_after_repair)
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: Chunk は missing にならず、STT の結果で完了する
    monkeypatch.undo()
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status != "missing"
    assert after.stt_status == "completed"


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
@pytest.mark.parametrize("repaired", [True, False])
async def test_os_error_while_reading_audio_goes_through_the_repair_recheck(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                           monkeypatch: pytest.MonkeyPatch, job_type: str, repaired: bool) -> None:
    """音声の読み取りの OSError（権限・I/O エラー）も、欠損・破損と同じ扱いにする。確かめ直して読めれば続け、読めなければ missing にする。
    そのまま上げると INTERNAL として回数切れまで再試行し、Chunk は無事と記録されたまま（ブラウザの再送で直せることが分からない）。"""
    # Arrange: 最初の読み取りが OSError になる。repaired なら確かめ直しでは読める
    await _seed(client, 1)
    job = await _lease_reader_job(ctx, runner, job_type)
    real_read, reads = handlers.read_pcm, 0

    def failing_read(*args: Any) -> bytes:
        nonlocal reads
        reads += 1
        if reads == 1 or not repaired:
            raise PermissionError(13, "Permission denied")
        return real_read(*args)
    monkeypatch.setattr(handlers, "read_pcm", failing_read)
    # Act
    if repaired:
        await handlers.HANDLERS[job_type](ctx, job)
    else:
        with pytest.raises(InvalidAudioError):
            await handlers.HANDLERS[job_type](ctx, job)
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, job.chunk_id or "")
    assert after is not None and (after.save_status == "missing") is not repaired and reads == 2


async def test_transcribe_with_unreadable_previous_chunk_runs_without_overlap(client: httpx.AsyncClient, ctx: AppContext,
                                                                              stt_provider: FakeSTTProvider) -> None:
    """Overlap に使う前の Chunk が読めなくても、今の Chunk は missing にせず Overlap なしで STT する。前の Chunk もここでは missing にしない。"""
    # Arrange: 2 Chunk の VAD を済ませ、seq 1 の transcribe ジョブを lease する。その後 seq 0 のファイルが壊れる
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        vads = [repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms()) for _ in range(2)]
    for vad in vads:
        assert vad is not None
        await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        leased = [repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms()) for _ in range(2)]
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
    assert first is not None and second is not None
    job = next(j for j in leased if j is not None and j.chunk_id == second.id)
    (ctx.settings.data_dir / first.local_path).write_bytes(b"corrupted")
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: seq 1 は完了し、STT への入力は seq 1 の音声だけ（前の Chunk の末尾を付けていない）
    with ctx.db.read() as conn:
        prev_after = repo.get_chunk(conn, first.id)
        after = repo.get_chunk(conn, second.id)
    assert after is not None and after.save_status != "missing" and after.stt_status == "completed"
    assert prev_after is not None and prev_after.save_status == first.save_status
    assert len(stt_provider.calls[-1].pcm) == len(sine_pcm(30))


@pytest.mark.parametrize(("start_ms", "prefix_ms"), [(30_000, 3_000), (45_000, 0), (29_000, 0)], ids=["contiguous", "gap", "overlapping"])
async def test_transcribe_overlaps_only_with_audio_that_ends_where_the_chunk_starts(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider, start_ms: int, prefix_ms: int) -> None:
    """前の Chunk の末尾を付けるのは、その終わりが今の Chunk の始まりと一致するときだけ。離れた音声をつなぐと、またいだセグメントの
    時刻が録音の無い区間に入り、離れた発話が 1 つの文になる。"""
    # Arrange: seq 1 の開始だけを変える（seq 0 は 0〜30 秒）
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    meta = {"meetingId": "m-1", "source": "mic", "sequenceNo": 1, "sampleCount": 480_000, "startOffsetMs": start_ms,
            "endOffsetMs": start_ms + 30_000, "vadScore": 0.5, "hasVoice": True}
    encoded = base64.urlsafe_b64encode(json.dumps(meta).encode()).decode().rstrip("=")
    assert (await put_chunk(client, "m-1", 1, sine_pcm(30), meta=encoded)).status_code == 201
    assert (await finalize(client, "m-1", mic=2)).status_code == 200
    stt_provider.script = lambda _req: [STTSegment(0.0, 5.0, "冒頭", -0.2, 0.05)]
    # Act
    await runner.run_until_idle()
    # Assert: 入力の長さと、セグメントの時刻のずらしがそろう
    with ctx.db.read() as conn:
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
        starts = [s.start_ms for s in repo.list_segments(conn, "m-1") if second is not None and s.chunk_id == second.id]
    assert sorted(len(c.pcm) for c in stt_provider.calls) == sorted([30_000 * 32, (30_000 + prefix_ms) * 32])
    assert starts == [start_ms - prefix_ms]


async def test_transcribe_runs_without_overlap_when_no_read_slot_for_previous_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    stt_provider: FakeSTTProvider,
                                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """Overlap に使う前の Chunk の読み取りの枠が無ければ（ReadSlotBusyError）、待たずに Overlap なしで STT する（5 分後の再試行にしない）。"""
    # Arrange: 2 Chunk の VAD を済ませ、seq 1 の transcribe ジョブを lease する。前の Chunk の読み取りだけ枠が無い
    await _seed(client, 2)
    async with ctx.db.write() as conn:
        vads = [repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms()) for _ in range(2)]
    for vad in vads:
        assert vad is not None
        await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        leased = [repo.lease_job(conn, "w-1", ["transcribe_chunk"], now_ms()) for _ in range(2)]
        first = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        second = repo.get_chunk_by_key(conn, "m-1", "mic", 1)
    assert first is not None and second is not None
    job = next(j for j in leased if j is not None and j.chunk_id == second.id)
    prev_id = first.id
    real_read = handlers._read_off_loop

    async def busy_for_previous(fn: Any, what: str, *args: Any) -> bytes:
        if what == prev_id:
            raise ReadSlotBusyError(f"chunk read skipped: all read workers are busy ({what})")
        return await real_read(fn, what, *args)
    monkeypatch.setattr(handlers, "_read_off_loop", busy_for_previous)
    # Act
    await handlers.handle_transcribe(ctx, job)
    # Assert: seq 1 は完了し、STT への入力は seq 1 の音声だけ
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, second.id)
    assert after is not None and after.stt_status == "completed"
    assert len(stt_provider.calls[-1].pcm) == len(sine_pcm(30))


async def _lease_reader_job(ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """音声を読むジョブ（vad_chunk / transcribe_chunk）を 1 件 lease する。transcribe は VAD を済ませてから。"""
    if job_type == "transcribe_chunk":
        await _run_until_job(ctx, runner, "transcribe_chunk")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-1", [job_type], now_ms())
    assert job is not None
    return job


@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_chunk_read_runs_off_event_loop_and_times_out(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch, job_type: str) -> None:
    """VAD・STT の音声の読み取りはイベントループではなくデーモンのスレッドで行い、CHUNK_READ_TIMEOUT_S で打ち切って TIMEOUT にする。

    ループで読むと、止まった記憶装置の読み取りが API・SSE・heartbeat まで止める。打ち切った読み取りは無事か分からないので missing にしない
    """
    # Arrange: 読み取りが止まる（取り外し中の記憶装置など）。読んだスレッドを控える
    await _seed(client, 1)
    job = await _lease_reader_job(ctx, runner, job_type)
    release = threading.Event()
    readers: list[threading.Thread] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        readers.append(threading.current_thread())
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers, "read_pcm", hanging)
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(4), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    handler = handlers.handle_vad if job_type == "vad_chunk" else handlers.handle_transcribe
    try:
        # Act
        with pytest.raises(JobTimeoutError):
            await asyncio.wait_for(handler(ctx, job), 5)
    finally:
        release.set()   # 止めた読み取りのスレッドを終わらせる
    # Assert: 読み取りはメインスレッド（イベントループ）ではなく、終了を止めないデーモンのスレッドで動いた。Chunk は missing にしない
    assert readers and all(t is not threading.main_thread() and t.daemon for t in readers)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, job.chunk_id or "")
    assert after is not None and after.save_status != "missing"


async def test_chunk_read_fails_fast_when_read_workers_are_busy(client: httpx.AsyncClient, ctx: AppContext,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """打ち切った読み取りはスレッドが終わるまで枠を占める。枠が無ければ読み取りを始めずに TIMEOUT にする（待たない）。"""
    # Arrange: 枠を 1 つにし、読み取りは止まったままになる
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-1", ["vad_chunk"], now_ms())
    assert vad is not None
    release = threading.Event()
    started: list[bool] = []

    def hanging(*_args: object, **_kwargs: object) -> bytes:
        started.append(True)
        release.wait(2)
        raise OSError("stalled read")
    monkeypatch.setattr(handlers, "read_pcm", hanging)
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    errors: list[str] = []
    try:
        # Act: 1 回目は打ち切られ、読み取りのスレッドは枠を持ったまま止まっている。2 回目を走らせる
        for _ in range(2):
            with pytest.raises(JobTimeoutError) as info:
                await asyncio.wait_for(handlers.handle_vad(ctx, vad), 5)
            errors.append(str(info.value))
    finally:
        release.set()
    # Assert: 読み取りを始めたのは 1 回だけで、2 回目は枠が無いことを理由に TIMEOUT
    assert started == [True]
    assert "busy" in errors[-1]


async def test_busy_read_slots_retry_without_using_attempts(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """枠が無く読み取りを始めなかった試行は回数（attempts）を使わない。止まった読み取りが枠を占める間に、無事なファイルのジョブを回数切れの failed にしない。"""
    # Arrange: 枠を 1 つにし、止まった読み取りがそれを持ったままにする
    await _seed(client, 1)
    slots = threading.BoundedSemaphore(1)
    monkeypatch.setattr(handlers, "_read_slots", slots, raising=False)
    assert slots.acquire(blocking=False)
    # Act: VAD ジョブを max_attempts（5）回、待ち時間を飛ばして実行する
    for _ in range(5):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE job_type = 'vad_chunk'")
        assert await runner.run_once() is True
    with ctx.db.read() as conn:
        waiting = next(j for j in repo.list_jobs(conn, "m-1") if j.job_type == "vad_chunk")
    # Assert: 回数を使わずに retrying のまま（TIMEOUT。理由は枠が無いこと）
    assert (waiting.status, waiting.attempts, waiting.error_class) == ("retrying", 0, "TIMEOUT")
    assert "busy" in (waiting.last_error or "")
    # Act: 止まった読み取りが終わって枠が空いた後に実行する
    slots.release()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE job_type = 'vad_chunk'")
    assert await runner.run_once() is True
    with ctx.db.read() as conn:
        done = repo.get_job(conn, waiting.id)
    # Assert: 無事なファイルを読んで完了する
    assert done is not None and done.status == "completed"


@pytest.mark.parametrize("stored", [0, -1, MAX_CONCURRENT_STT_LIMIT + 1, 16])
def test_out_of_range_max_concurrent_stt_override_is_ignored(stored: int) -> None:
    """settings テーブルの max_concurrent_stt が 1〜上限の外なら捨てる（Runner の本数が音声の読み取りの枠を使い切らない）。

    Runner の本数が枠（CHUNK_READ_MAX_WORKERS）以上だと、止まった読み取りが無くても正常な読み取りが枠不足で TIMEOUT になる
    """
    # Arrange
    base = Settings(data_dir=Path("/tmp/minutes-test"))
    # Act
    s = base.with_overrides({"max_concurrent_stt": stored})
    # Assert: 既定の選定（None）のまま
    assert s.max_concurrent_stt is None


@pytest.mark.parametrize("stored", [True, False])
def test_boolean_max_concurrent_stt_override_is_ignored(stored: bool) -> None:
    """settings テーブルの max_concurrent_stt が真偽値なら捨てる（bool は int の派生型で、True を 1 本として受け付けない）。"""
    # Arrange
    base = Settings(data_dir=Path("/tmp/minutes-test"))
    # Act
    s = base.with_overrides({"max_concurrent_stt": stored})
    # Assert: 既定の選定（None）のまま
    assert s.max_concurrent_stt is None


def test_max_concurrent_stt_limit_leaves_read_slots_for_stalled_reads() -> None:
    """Runner の本数の上限は読み取りの枠より小さい。全 Runner が読んでも、止まった読み取りの分の枠が残る。"""
    # Arrange / Act
    s = Settings(data_dir=Path("/tmp/minutes-test")).with_overrides({"max_concurrent_stt": MAX_CONCURRENT_STT_LIMIT})
    # Assert
    assert s.max_concurrent_stt == MAX_CONCURRENT_STT_LIMIT
    assert MAX_CONCURRENT_STT_LIMIT < handlers.CHUNK_READ_MAX_WORKERS


@pytest.mark.parametrize("outcome", ["success", "os_timeout", "os_error"])
async def test_chunk_read_unfinished_at_deadline_is_job_timeout(monkeypatch: pytest.MonkeyPatch, outcome: str) -> None:
    """上限の時点で終わっていない読み取りは、その直後に何で終わっても打ち切り（JobTimeoutError）にする。

    上限の後に失敗で終わった読み取りの OSError（TimeoutError を含む）を投げ直すと、呼び出し側の except OSError が
    打ち切りを読めないファイルとして確かめ直しへ進め、正常な Chunk を missing にしうる
    """
    # Arrange: 読み取りは上限まで止まり、上限を報告した後・呼び出し側が状態を確かめる前に終わる
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)
    monkeypatch.setattr(handlers, "CHUNK_READ_TIMEOUT_S", 0.05, raising=False)
    release = threading.Event()

    def stalled_read() -> bytes:
        release.wait(5)
        if outcome == "os_timeout":
            raise TimeoutError("ETIMEDOUT")
        if outcome == "os_error":
            raise OSError("read failed")
        return b"pcm"

    real_wait = asyncio.wait

    async def wait_then_finish(fs: set[asyncio.Future[bytes]], *, timeout: float | None = None
                               ) -> tuple[set[asyncio.Future[bytes]], set[asyncio.Future[bytes]]]:
        result = await real_wait(fs, timeout=timeout)
        assert result[1] == fs                         # 上限の時点では終わっていない
        release.set()
        settled, _ = await real_wait(fs, timeout=5)    # 読み取りのスレッドが終わり、結果がループへ届くまで待つ
        assert settled == fs
        return result                                  # 呼び出し側には、上限の時点の結果をそのまま返す
    monkeypatch.setattr(handlers.asyncio, "wait", wait_then_finish)
    try:
        # Act / Assert
        with pytest.raises(JobTimeoutError):
            await handlers._read_off_loop(stalled_read, "c-1")
    finally:
        release.set()


async def test_chunk_read_failing_before_deadline_raises_read_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """上限の前に失敗で終わった読み取りは、その例外（ETIMEDOUT の TimeoutError も）をそのまま投げる（打ち切りにしない）。"""
    # Arrange
    monkeypatch.setattr(handlers, "_read_slots", threading.BoundedSemaphore(1), raising=False)

    def failing_read() -> bytes:
        raise TimeoutError("ETIMEDOUT")
    # Act / Assert
    with pytest.raises(TimeoutError) as info:
        await handlers._read_off_loop(failing_read, "c-1")
    assert not isinstance(info.value, JobTimeoutError)


async def test_merge_from_expired_lease_does_not_write_transcript(client: httpx.AsyncClient, ctx: AppContext,
                                                                  runner: JobRunner) -> None:
    """lease を失った旧ワーカーの merge は書かない。書くと failed の merge ジョブを残したまま transcript が進み、要約ジョブまで作る（基本設計 §9.3）。"""
    # Arrange: merge ジョブを抱えたワーカーが落ち、回数切れで回収される
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "merge_transcript")
    stale = await _expire_exhausted(ctx, "merge_transcript")
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 旧ワーカーの merge が後から終わる
    await handlers.handle_merge(ctx, stale)
    # Assert: transcript の版は進まず、会議は transcribing のまま、要約ジョブも作らない
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        types = [j.job_type for j in repo.list_jobs(conn, "m-1")]
    assert meeting is not None and (meeting.status, meeting.transcript_version) == ("transcribing", 0)
    assert "synthesize_minutes" not in types


async def test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired(client: httpx.AsyncClient, ctx: AppContext,
                                                                              runner: JobRunner) -> None:
    """要約をコミットした後、finish_job の前に lease が切れて回数も使い切っていても、回収せず会議を failed に戻さない（§14）。
    要約と同じトランザクションでジョブを completed にしている（repo.mark_job_committed）。"""
    # Arrange: 要約と会議の completed は書けたが、完了報告の前に lease が切れて回数も使い切った
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "synthesize_minutes")
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-slow", ["synthesize_minutes"], now_ms())
        assert job is not None
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (job.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 0
    # Assert: ジョブは completed のままで、書き込み済みの要約と会議の completed も残る
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        swept = repo.get_job(conn, job.id)
        n = conn.execute("SELECT COUNT(*) AS n FROM meeting_summary_versions WHERE meeting_id = 'm-1'").fetchone()["n"]
    assert swept is not None and swept.status == "completed"
    assert meeting is not None and meeting.status == "completed"
    assert n == 1


async def test_vad_retry_after_committed_result_does_not_requeue_completed_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 runner: JobRunner) -> None:
    """VAD の結果をコミットした後に lease が切れて回数切れで回収され、その vad ジョブを再試行しても、完了済みの Chunk を queued に戻さない（§14）。"""
    # Arrange: VAD の結果は書けたが完了報告の前に止まり、その間に transcribe が完了した
    await _seed(client, 1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-slow", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers.handle_vad(ctx, vad)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (vad.id,))
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Act: 利用者が failed の vad ジョブを再試行する
    assert (await client.post(f"/v1/jobs/{vad.id}/retry")).status_code == 200
    await runner.run_until_idle()
    # Assert: Chunk は completed のまま、会議は要約まで進む
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        meeting = repo.get_meeting(conn, "m-1")
    assert chunk is not None and chunk.stt_status == "completed"
    assert meeting is not None and meeting.status == "completed"


async def test_vad_expiring_after_its_committed_result_still_schedules_the_merge(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """最後の Chunk を無音と記録した後・完了の記録の前に、最後の試行の lease が切れても、merge を作って会議を進める。
    作らないと、後に終わる Chunk が無い会議は、利用者が vad を再試行するまで transcribing のまま止まる。"""
    # Arrange: VAD の結果（無音）はコミットしたが、完了報告の前に止まった
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    await finalize(client, "m-1", mic=1)
    async with ctx.db.write() as conn:
        vad = repo.lease_job(conn, "w-slow", ["vad_chunk"], now_ms())
        assert vad is not None
    await handlers.handle_vad(ctx, vad)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0, max_attempts = attempts WHERE id = ?", (vad.id,))
    published: list[dict[str, Any]] = []
    with monkeypatch.context() as m:
        m.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event["job"]) if event["type"] == "job" else None)
        # Act
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 作った merge もイベントで流し、会議は要約まで進む
    assert [(j["job_type"], j["status"]) for j in published] == [("vad_chunk", "failed"), ("merge_transcript", "pending")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def _interrupted_after_missing(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, job_type: str) -> Job:
    """録音が無くて job_type の最後の試行が missing を記録し、Runner が失敗を記録する前に落ちた状態を作る。"""
    await _seed(client, 1)
    await _run_until_job(ctx, runner, job_type)
    async with ctx.db.write() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        job = repo.lease_job(conn, "w-dead", [job_type], now_ms())
        assert chunk is not None and job is not None
        conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (job.id,))
    (ctx.settings.data_dir / chunk.local_path).unlink()
    with pytest.raises(InvalidAudioError):
        await handlers.HANDLERS[job_type](ctx, job)
    with ctx.db.read() as conn:
        after = repo.get_chunk(conn, chunk.id)
    assert after is not None and after.save_status == "missing"
    return job


async def _expire(ctx: AppContext, job: Job) -> None:
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (job.id,))
    await sweep_once(ctx.db, ctx.events)


@pytest.mark.parametrize("repair_first", [True, False], ids=["repair-then-sweep", "sweep-then-repair"])
@pytest.mark.parametrize("job_type", ["vad_chunk", "transcribe_chunk"])
async def test_repair_resumes_the_meeting_when_the_failing_worker_was_interrupted(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                  job_type: str, repair_first: bool) -> None:
    """missing を記録した最後の試行が、失敗の記録の前に落ちても、録音の修復で会議が進む。missing と失敗を別々に記録すると、修復の PUT は戻すジョブを
    見つけられず、後で lease 切れ（INTERNAL）として failed になったジョブは、もう一度の PUT でも戻らない。"""
    # Arrange
    job = await _interrupted_after_missing(client, ctx, runner, job_type)
    # Act
    if not repair_first:
        await _expire(ctx, job)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code == 200
    if repair_first:
        await _expire(ctx, job)
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert meeting is not None and meeting.status == "completed"
    assert chunk is not None and (chunk.save_status, chunk.stt_status) == ("registered", "completed")


async def test_unreadable_chunk_can_be_excluded_when_the_failing_worker_was_interrupted(client: httpx.AsyncClient, ctx: AppContext,
                                                                                        runner: JobRunner) -> None:
    """録音を直せないときは、落ちた試行の STT も除外して先へ進める。Chunk が queued のまま残ると、除外しても merge が作られない。"""
    # Arrange
    await _interrupted_after_missing(client, ctx, runner, "transcribe_chunk")
    # Act
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        meeting = repo.get_meeting(conn, "m-1")
    assert meeting is not None and meeting.status == "completed"


async def test_exclusion_before_the_failure_record_is_kept(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """読めなかった STT を利用者が除外した後に、Runner が失敗を記録しても、除外したジョブを failed に戻さない（戻すと、後の merge がまた止まる）。"""
    # Arrange: ハンドラが失敗した直後に、除外が終わる
    await _seed(client, 1)
    await _run_until_job(ctx, runner, "transcribe_chunk")
    with ctx.db.read() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
    assert chunk is not None
    (ctx.settings.data_dir / chunk.local_path).unlink()

    async def fail_then_exclude(c: AppContext, job: Job) -> str | None:
        try:
            return await handlers.handle_transcribe(c, job)
        except InvalidAudioError:
            assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
            raise
    racing = JobRunner(ctx, {**handlers.HANDLERS, "transcribe_chunk": fail_then_exclude})
    # Act
    await racing.run_until_idle()
    # Assert
    with ctx.db.read() as conn:
        statuses = {j.job_type: j.status for j in repo.list_jobs(conn, "m-1")}
        meeting = repo.get_meeting(conn, "m-1")
    assert statuses["transcribe_chunk"] == "cancelled"
    assert meeting is not None and meeting.status == "completed"


@pytest.mark.parametrize(("started", "expected"), [(True, "transcribed"), (False, "completed")])
async def test_expired_summary_returns_the_meeting_to_a_readable_status(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        monkeypatch: pytest.MonkeyPatch, started: bool, expected: str) -> None:
    """要約の途中でワーカーが落ちて待機に戻ったら、会議も transcribed に戻す（Runner の後回しと同じ）。summarizing のままだと、走っていない要約を
    実行中と見せる。始める前（lease しただけ）に落ちた再生成では、会議の状態は変わっていないので触らない。"""
    # Arrange: 要約まで終えた会議の再生成
    await _seed(client, 1)
    await runner.run_until_idle()
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202

    async def lost(_ctx: AppContext, _job: Job) -> str | None:
        raise asyncio.CancelledError
    if started:
        with pytest.raises(asyncio.CancelledError):
            await JobRunner(ctx, {"synthesize_minutes": lost}).run_once()
    async with ctx.db.write() as conn:
        if not started:
            assert repo.lease_job(conn, "w-dead", ["synthesize_minutes"], now_ms()) is not None
        conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE job_type = 'synthesize_minutes'")
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == expected
    assert [e["status"] for e in published if e["type"] == "meeting_status"] == [expected]


async def _two_silent_chunks(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """2 つの Chunk が無音と判定され、版 1 の transcript と要約まで終えた会議。手動 STT を受け付けられる。"""
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await _seed(client, 2)
    await runner.run_until_idle()


async def _transcribe_silent(client: httpx.AsyncClient, seq: int) -> str:
    r = await client.post(f"/v1/meetings/m-1/chunks/mic/{seq}/transcribe")
    assert r.status_code == 202
    return str(r.json()["jobId"])


def _merges(ctx: AppContext) -> list[Job]:
    with ctx.db.read() as conn:
        return [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript"]


@pytest.mark.parametrize("stt_ends", ["retrying", "failed"])
async def test_waiting_merge_does_not_start_while_a_chunk_is_unfinished(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch, stt_ends: str) -> None:
    """待機中の merge は、後から受け付けた手動 STT が終わるまで始めない。始めると、その Chunk を欠いた版を公開する。"""
    # Arrange: 1 つ目の手動 STT で merge が待機に入った後、2 つ目の手動 STT を受け付け、その STT が失敗する
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    only_stt = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(only_stt, "allowed_types", lambda: ["transcribe_chunk"])
    assert await only_stt.run_once()
    second = await _transcribe_silent(client, 1)
    assert [j.status for j in _merges(ctx)] == ["pending"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = ? WHERE id = ?", (5 if stt_ends == "retrying" else 1, second))
    stt_provider.fail_first = JobError("stt failed")
    # Act: 待つ間、merge を取っては戻すことも繰り返さない
    ran = await runner.run_until_idle(max_jobs=20)
    # Assert
    with ctx.db.read() as conn:
        assert ran == 1 and repo.get_job(conn, second).status == stt_ends
        assert repo.get_meeting(conn, "m-1").transcript_version == 1
    # Act / Assert: STT が終われば、両方の Chunk を載せて 1 回だけ版を上げる
    if stt_ends == "failed":
        assert (await client.post(f"/v1/jobs/{second}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert transcript["transcriptVersion"] == 2 and {s["chunkSequenceNo"] for s in transcript["segments"]} == {0, 1}


async def test_excluding_the_unfinished_chunk_lets_the_waiting_merge_start(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                           stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """待っていた merge は、失敗した Chunk を利用者が除外すれば進む（除外は merge を作り直さない。待機の行が既にある）。"""
    # Arrange
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    only_stt = JobRunner(ctx, handlers.HANDLERS)
    monkeypatch.setattr(only_stt, "allowed_types", lambda: ["transcribe_chunk"])
    assert await only_stt.run_once()
    second = await _transcribe_silent(client, 1)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE id = ?", (second,))
    stt_provider.fail_first = JobError("stt failed")
    await runner.run_until_idle()
    # Act
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert transcript["transcriptVersion"] == 2 and {s["chunkSequenceNo"] for s in transcript["segments"]} == {0}


async def test_leased_merge_waits_for_a_chunk_requested_before_it_writes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """lease した後・書き込む前に手動 STT を受け付けた merge は、その Chunk を欠いた版を書かずに待機へ戻る。"""
    # Arrange
    await _two_silent_chunks(client, ctx, runner)
    await _transcribe_silent(client, 0)
    real_merge = handlers.HANDLERS["merge_transcript"]
    requested = False

    async def request_then_merge(c: AppContext, job: Job) -> str | None:
        nonlocal requested
        if not requested:
            requested = True
            await _transcribe_silent(client, 1)
        return await real_merge(c, job)
    racing = JobRunner(ctx, {**handlers.HANDLERS, "merge_transcript": request_then_merge})
    # Act
    await racing.run_until_idle()
    # Assert: 版は 1 回だけ上がり、両方の Chunk が載る。試行回数も使わない
    transcript = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert requested and transcript["transcriptVersion"] == 2 and {s["chunkSequenceNo"] for s in transcript["segments"]} == {0, 1}
    assert [(j.status, j.attempts) for j in _merges(ctx)] == [("completed", 1)]


async def test_removing_the_merge_without_a_replacement_publishes_the_whole_list(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の完了が終わった merge の行を消し、ほかの Chunk を待つので作り直せないときは、今の全件を流す。流さないと、消えた merge が画面に残る。"""
    # Arrange: merge の実行中に 2 つの手動 STT を受け付け（実行中の merge は消せない）、その merge が終わる
    await _two_silent_chunks(client, ctx, runner)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'processing' WHERE job_type = 'merge_transcript'")
    for seq in range(2):
        await _transcribe_silent(client, seq)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'completed' WHERE job_type = 'merge_transcript'")
    [merge] = _merges(ctx)
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act: 1 つ目の STT だけが終わる
    monkeypatch.setattr(runner, "allowed_types", lambda: ["transcribe_chunk"])
    assert await runner.run_once()
    # Assert
    assert _merges(ctx) == []
    lists = [[j["id"] for j in e["jobs"]] for e in published if e["type"] == "jobs"]
    assert len(lists) == 1 and merge.id not in lists[0] and len(lists[0]) == 5          # vad 2 件・STT 2 件・要約


@pytest.mark.parametrize("ended_by", ["failure", "lease-expired"])
async def test_failed_merge_removed_without_a_replacement_publishes_the_whole_list(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                  stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch,
                                                                                  ended_by: str) -> None:
    """failed になった merge の行を入れ替え待ちの撮り直しのために消しても、ほかの Chunk を待つので作り直せないことがある。失敗を流した後に
    今の全件も流す。流さないと、もう無い merge が失敗のまま画面に残り、再試行もできない。"""
    # Arrange: merge の間に撮り直しが置かれ、別の Chunk の STT がまだ残っている
    leased = await _stage_retry_while_merge_runs(client, ctx, runner, stt_provider, commit_merge=False)
    async with ctx.db.write() as conn:
        [chunk] = repo.list_chunks(conn, "m-1")
        repo.upsert_chunk(conn, chunk.model_copy(update={"id": "c-waiting", "sequence_no": 1, "stt_status": "queued"}))
        merge = repo.get_job(conn, leased.id)
    assert merge is not None
    runner.owner = "w-merge"
    published: list[dict[str, Any]] = []
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    if ended_by == "failure":
        await runner._on_failure(merge, JobError("merge crashed"), 0)
    else:
        assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert: 失敗 → 全件の順
    assert _merges(ctx) == []
    seen = [(e["type"], [j["id"] for j in e["jobs"]] if e["type"] == "jobs" else e["job"]["id"]) for e in published if e["type"] in ("job", "jobs")]
    with ctx.db.read() as conn:
        assert seen == [("job", merge.id), ("jobs", [j.id for j in repo.list_jobs(conn, "m-1")])]


async def test_downgrade_advances_updated_at_of_the_waiting_jobs_it_changes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """モデルを落としたときの一括更新も updated_at を進める。進めないと、落とす前に読んだ一覧と区別できず、後から届いた古い応答が画面の新しいモデルを戻す。"""
    # Arrange: 2 件目は待機中
    await _seed(client, 2)
    monkeypatch.setattr(runner, "allowed_types", lambda: ["vad_chunk"])
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        running = repo.lease_job(conn, runner.owner, ["transcribe_chunk"], now_ms())
        assert running is not None
        conn.execute("UPDATE processing_jobs SET updated_at = ? WHERE status = 'pending'", (now_ms() + 3_600_000,))
        [before] = [j for j in repo.list_jobs(conn, "m-1") if j.status == "pending"]
    # Act
    await runner._on_failure(running, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        after = repo.get_job(conn, before.id)
    assert (before.model_name, after.model_name) == ("small", "base") and after.updated_at == before.updated_at + 1
```

### 23.4.1 既存 DB のアップグレードと fencing token

```python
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
```

## 23.5 パイプライン全体

```python
# tests/test_pipeline.py
from __future__ import annotations

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import _sampled_for_stt, handle_transcribe
from minutes_local.jobs.retry import InvalidAudioError
from minutes_local.jobs.runner import JobRunner
from minutes_local.stt.fake_provider import FakeSTTProvider
from minutes_local.stt.provider import STTSegment
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm


async def test_full_pipeline_with_silent_chunk(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    for seq, pcm in enumerate([sine_pcm(30), silence_pcm(30), sine_pcm(30)]):
        await put_chunk(client, "m-1", seq, pcm)
    await finalize(client, "m-1", mic=3)
    n = await runner.run_until_idle()
    assert n == 3 + 2 + 1 + 1   # vad×3, transcribe×2, merge, summary
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        chunks = repo.list_chunks(conn, "m-1")
        segs = repo.list_segments(conn, "m-1", merged_version=1)
        summary = repo.latest_summary(conn, "m-1")
    assert m.status == "completed" and m.transcript_version == 1 and m.stt_model_used == "small"
    assert [c.stt_status for c in chunks] == ["completed", "skipped", "completed"]
    assert all(c.vad_source == "server_silero" for c in chunks)
    # Chunk 0: 6 セグメント。Chunk 2: 前 Chunk 末尾 3 秒を連結した 33 秒入力から 7 セグメント（先頭は境界を跨ぐため保持）
    assert len(segs) == 13
    assert segs[0].start_ms == 0 and segs[-1].end_ms == 90000
    boundary = [x for x in segs if x.start_ms == 57000]
    assert len(boundary) == 1 and boundary[0].end_ms == 62000     # 60000 − 3000 + 0 〜 60000 − 3000 + 5000
    assert summary is not None and summary.version == 1
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["status"] == "completed" and detail["latestSummaryVersion"] == 1
    tr = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert tr["transcriptVersion"] == 1 and len(tr["segments"]) == 13 and tr["gaps"] == []
    sm = (await client.get("/v1/meetings/m-1/summary")).json()
    assert sm["summary"]["rejected"] == [] and sm["validation"]["mapWindows"] == 1


async def test_all_silent_meeting_still_completes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


@pytest.mark.parametrize("server_vad", [True, False], ids=["server-vad", "browser-vad"])
@pytest.mark.parametrize(("ratio", "status"), [(0.0, "skipped"), (1.0, "completed")])
async def test_sampling_ratio_sends_silent_chunks_to_stt(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                                         server_vad: bool, ratio: float, status: str) -> None:
    """設定 vadSamplingRatio の割合だけ、無音と判定した Chunk も STT に回す（基本設計 §13.2）。既定の 0 では回さない。VAD の判定は書き換えない。"""
    # Arrange: サーバーの VAD があればその判定、無ければブラウザの判定（hasVoice）で無音になる Chunk。STT は小声の発話を拾う
    stt_provider.script = lambda _req: [STTSegment(0.0, 2.0, "小声の発話", -0.2, 0.05)]
    if not server_vad:
        ctx.vad = None
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30))
    async with ctx.db.write() as conn:
        repo.update_chunk(conn, repo.list_chunks(conn, "m-1")[0].id, has_voice=False)
    assert (await client.put("/v1/settings", json={"vadSamplingRatio": ratio})).status_code == 200
    await finalize(client, "m-1", mic=1)
    # Act
    await runner.run_until_idle()
    # Assert: 文字起こしの結果があれば、無音の判定の誤りとして数える
    with ctx.db.read() as conn:
        chunk = repo.list_chunks(conn, "m-1")[0]
        missed = conn.execute("SELECT COUNT(*) AS n FROM usage_metrics WHERE metric = 'vad_false_negative'").fetchone()["n"]
        assert repo.get_meeting(conn, "m-1").status == "completed"
        assert bool(repo.list_segments(conn, "m-1", merged_version=1)) is (ratio == 1.0)
    assert chunk.stt_status == status and chunk.has_voice is False
    assert missed == (1 if ratio == 1.0 else 0)


async def test_sampling_is_decided_by_the_chunk_id(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """サンプリングは Chunk の ID で決める。再試行で結果が変わらず、選ばれる割合は設定に近い。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(1))
    with ctx.db.read() as conn:
        base = repo.list_chunks(conn, "m-1")[0]
    chunks = [base.model_copy(update={"id": f"chunk-{i}"}) for i in range(2000)]
    # Act
    picked = [_sampled_for_stt(c, 0.1) for c in chunks]
    # Assert
    assert picked == [_sampled_for_stt(c, 0.1) for c in chunks]
    assert 140 <= sum(picked) <= 260
    assert not any(_sampled_for_stt(c, 0.0) for c in chunks) and all(_sampled_for_stt(c, 1.0) for c in chunks)


async def test_expired_worker_with_no_segments_does_not_complete_chunk(client: httpx.AsyncClient, ctx: AppContext,
                                                                       stt_provider: FakeSTTProvider) -> None:
    """無音で segments が空でも、lease を失った旧ワーカーは Chunk を完了にしない（基本設計 §9.3）。現行の所有者は完了できる。"""
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    stt_provider.script = lambda _req: []
    async with ctx.db.write() as conn:
        chunk = repo.get_chunk_by_key(conn, "m-1", "mic", 0)
        assert chunk is not None
        repo.insert_job(conn, "m-1", "transcribe_chunk", chunk_id=chunk.id)
        old = repo.lease_job(conn, "worker-old", ["transcribe_chunk"], now_ms())
        repo.sweep_expired(conn, now_ms() + 10**7)                 # 旧ワーカーの lease を回収
        new = repo.lease_job(conn, "worker-new", ["transcribe_chunk"], now_ms())
    assert old is not None and new is not None and new.attempts == old.attempts + 1

    await handle_transcribe(ctx, old)
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status != "completed"

    await handle_transcribe(ctx, new)
    with ctx.db.read() as conn:
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "completed"


async def test_failed_chunk_blocks_until_excluded(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                  stt_provider: FakeSTTProvider) -> None:
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")     # non-retryable
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        counts = repo.count_chunks_by_stt(conn, "m-1")
    assert m.status == "transcribing" and counts["failed"] == 1 and counts["completed"] == 1
    jobs = (await client.get("/v1/meetings/m-1/jobs")).json()
    assert jobs["counts"]["failed"] == 1
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    assert r.json()["excluded"] == 1
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    tr = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert len(tr["gaps"]) == 1                                # 失敗区間は gap として明示


async def test_retry_failed_job_via_api(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                        stt_provider: FakeSTTProvider) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    jobs = (await client.get("/v1/meetings/m-1/jobs")).json()["jobs"]
    failed = [j for j in jobs if j["status"] == "failed"][0]
    assert failed["errorClass"] == "INVALID_AUDIO"
    assert (await client.post(f"/v1/jobs/{failed['jobId']}/retry")).status_code == 200
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_regenerate_creates_new_version_and_keeps_notes(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [{"type": "p", "content": "手動"}]}, headers={"If-Match": "0"})
    assert r.status_code == 200 and r.json()["revision"] == 1
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    await runner.run_until_idle()
    assert (await client.get("/v1/meetings/m-1/summary")).json()["version"] == 2
    assert (await client.get("/v1/meetings/m-1/summary", params={"version": 1})).json()["version"] == 1
    notes = (await client.get("/v1/meetings/m-1/notes")).json()
    assert notes["blocknoteJson"] == [{"type": "p", "content": "手動"}] and notes["revision"] == 1   # Invariant 6
    stale = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": []}, headers={"If-Match": "0"})
    assert stale.status_code == 409

async def _merged_two_chunk_meeting(client: httpx.AsyncClient, runner: JobRunner) -> dict:  # type: ignore[type-arg]
    """2 Chunk の会議を merge・要約まで終え、その transcript（版 1）を返す。"""
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    before = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert before["transcriptVersion"] == 1 and before["segments"] and not before["gaps"]
    return before   # type: ignore[no-any-return]


async def test_transcript_of_a_version_that_is_not_kept_is_rejected(client: httpx.AsyncClient, runner: JobRunner) -> None:
    """読めるのは今の版だけ（merge は残す行の版を新しい版に付け替える）。ほかの版を空の一覧の 200 で返すと、発話の無い会議と区別できない。"""
    async def get(version: int | None = None) -> httpx.Response:
        return await client.get("/v1/meetings/m-1/transcript", params={} if version is None else {"version": version})
    # Arrange / Assert: merge の前（版 0）と、やり直しの途中（今の版は 1 のまま）は、今の版として読める
    await create_meeting(client)
    assert (await get()).status_code == 200 and (await get(0)).json() == (await get()).json()
    before = await _merged_two_chunk_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    assert (await get(1)).json() == before
    # Act: やり直しの merge が版を 2 に進める
    await runner.run_until_idle()
    # Assert: 前の版・まだ無い版は 404。今の版は、明示しても省略と同じ
    for version in (0, 1, 3, -1, 2**70):
        r = await get(version)
        assert (r.status_code, r.json()["code"]) == (404, "NOT_FOUND"), version
    current = await get(2)
    assert current.status_code == 200 and current.json()["segments"] and current.json() == (await get()).json()


async def test_rerun_keeps_published_transcript_until_its_merge_replaces_it(client: httpx.AsyncClient, ctx: AppContext,
                                                                           runner: JobRunner) -> None:
    """手動 STT は公開中の segments を消さない。やり直しの結果は merge が版を上げるときに入れ替える（§12 request_rerun_stt）。"""
    # Arrange
    before = await _merged_two_chunk_meeting(client, runner)
    old_texts = [s["text"] for s in before["segments"]]
    assert all(not t.startswith("base-") for t in old_texts)
    # Act 1: 別のモデルで再実行を受け付ける（まだジョブは走らせない）
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})
    assert r.status_code == 202
    # Assert 1: やり直しの間も、前の版の行を欠かさずに返す
    during = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert during["transcriptVersion"] == 1 and [s["text"] for s in during["segments"]] == old_texts
    assert during["gaps"] == []
    # Act 2: やり直しを最後まで走らせる
    await runner.run_until_idle()
    # Assert 2: 版 2 は新しいモデルの結果だけで、前の行と混ざらない（置き場も空になる）
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        all_texts = [s.text for s in repo.list_segments(conn, "m-1")]
        staged = conn.execute("SELECT COUNT(*) AS n FROM staged_segments").fetchone()["n"]
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert after["transcriptVersion"] == 2 and after["segments"]
    assert all(s["text"].startswith("base-") for s in after["segments"])
    assert all(t.startswith("base-") for t in all_texts)
    assert staged == 0 and marks == 0


async def test_rerun_keeps_previous_rows_of_chunk_whose_stt_failed_and_was_excluded(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    runner: JobRunner,
                                                                                    stt_provider: FakeSTTProvider) -> None:
    """やり直しの STT に失敗して除外した Chunk は、前の行を残して merge し、gap にしない（§18 render_lines）。"""
    # Arrange
    before = await _merged_two_chunk_meeting(client, runner)
    old_by_seq: dict[int, list[str]] = {}
    for s in before["segments"]:
        old_by_seq.setdefault(s["chunkSequenceNo"], []).append(s["text"])
    stt_provider.fail_first = InvalidAudioError("corrupt")     # 再試行しない失敗。最初に走る 1 Chunk だけ
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        failed = [c for c in repo.list_chunks(conn, "m-1") if c.stt_status == "failed"]
    assert len(failed) == 1
    assert (await client.post("/v1/meetings/m-1/jobs/exclude-failed")).json()["excluded"] == 1
    await runner.run_until_idle()
    # Assert: 失敗した Chunk は前のモデルの行のまま、もう 1 つは新しいモデルの行になり、gap は出ない
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    by_seq: dict[int, list[str]] = {}
    for s in after["segments"]:
        by_seq.setdefault(s["chunkSequenceNo"], []).append(s["text"])
    kept_seq = failed[0].sequence_no
    assert after["transcriptVersion"] == 2 and after["gaps"] == []
    assert len(old_by_seq[kept_seq]) > 1 and by_seq[kept_seq] == old_by_seq[kept_seq]
    assert all(t.startswith("base-") for t in by_seq[1 - kept_seq])


async def test_rerun_drops_previous_rows_of_chunk_that_vad_now_finds_silent(client: httpx.AsyncClient, ctx: AppContext,
                                                                            runner: JobRunner) -> None:
    """やり直しの VAD が無音にした Chunk の前の行は、merge で消える（空の入れ替え。§12 on_vad_completed）。"""
    # Arrange
    await _merged_two_chunk_meeting(client, runner)
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # やり直しの VAD はすべて無音と判定する
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner.run_until_idle()
    # Assert: 前の行は残らず、版 2 は空になる（無音の Chunk は gap ではない）
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        remaining = repo.list_segments(conn, "m-1")
        marks = conn.execute("SELECT COUNT(*) AS n FROM segment_replacements").fetchone()["n"]
    assert after["transcriptVersion"] == 2 and after["segments"] == [] and after["gaps"] == []
    assert remaining == [] and marks == 0


async def test_rerun_before_merge_drops_unmerged_rows_of_chunk_that_vad_now_finds_silent(
        client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider) -> None:
    """merge 前に再実行すると、どの版にも載っていない前の行は捨て、やり直しの VAD が無音にした Chunk の行を公開しない（§12 request_rerun_stt）。"""
    # Arrange: 1 Chunk は completed（merge を通っていない行）、もう 1 Chunk は failed で merge が止まった会議
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        unmerged = repo.list_segments(conn, "m-1")
    assert unmerged and all(s.merge_reason is None for s in unmerged)
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # やり直しの VAD はすべて無音と判定する
    # Act
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})).status_code == 202
    await runner.run_until_idle()
    # Assert: 版 1 は空で、前の行は残らない
    after = (await client.get("/v1/meetings/m-1/transcript")).json()
    with ctx.db.read() as conn:
        remaining = repo.list_segments(conn, "m-1")
    assert after["transcriptVersion"] == 1 and after["segments"] == [] and after["gaps"] == []
    assert remaining == []


async def test_summary_regeneration_waits_for_an_unfinished_rerun(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """STT の再実行の途中で受け付けた要約の再生成は、再実行の merge が終わるまで始めない。始めると、やり直しが残っているのに会議が completed になり、
    先に終わった要約の行が一意制約で残って、新しい版の要約も作られない（§8 lease_job）。"""
    # Arrange: 再実行を受け付けたが、VAD はまだ走れない
    await _merged_two_chunk_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})).status_code == 202
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = ?", (now_ms() + 3_600_000,))
    # Act 1
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    await runner.run_until_idle()
    # Assert 1: 再実行中のまま。前の版の transcript と要約は読める
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "transcribing"
    assert (await client.get("/v1/meetings/m-1/transcript")).json()["transcriptVersion"] == 1
    assert (await client.get("/v1/meetings/m-1/summary")).json()["version"] == 1
    # Act 2: やり直しを最後まで走らせる
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    # Assert 2: 要約は、新しい版の transcript から 1 回だけ作る
    latest = (await client.get("/v1/meetings/m-1/summary")).json()
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "completed"
    assert latest["version"] == 2 and latest["summary"]["transcriptVersion"] == 2
```

## 23.6 Overlap と Merger

```python
# tests/test_overlap_and_merge.py
from __future__ import annotations

import httpx
import pytest

from minutes_local.config import Thresholds
from minutes_local.db import repo
from minutes_local.db.models import Segment
from minutes_local.jobs.context import AppContext
from minutes_local.merge.dedupe import Candidate, decide_pair, similarity
from minutes_local.merge.merger import resolve_source, run_merge
from minutes_local.merge.normalize import normalize, normalize_words
from minutes_local.stt.overlap import build_input, to_absolute
from minutes_local.stt.provider import STTSegment
from tests.conftest import create_meeting, put_chunk, sine_pcm


def test_build_input_prepends_tail_and_reports_prefix() -> None:
    prev = bytes(range(256)) * 400       # 102,400 bytes = 3,200 ms
    cur = b"\x01\x00" * 16000
    joined, prefix_ms = build_input(prev, cur, 3000)
    assert prefix_ms == 3000 and len(joined) == 3000 * 32 + len(cur)
    assert joined[:3000 * 32] == prev[-3000 * 32:]
    short_prev = b"\x00\x00" * 8000      # 500 ms
    joined, prefix_ms = build_input(short_prev, cur, 3000)
    assert prefix_ms == 500
    assert build_input(None, cur, 3000) == (cur, 0)


def test_build_input_prefix_is_a_whole_number_of_milliseconds() -> None:
    """付けた Overlap の長さと、返す ms が一致する。前 Chunk の端数（1ms 未満のサンプル）を付けると、切り捨てた分だけ時刻がずれる。"""
    # Arrange: 前 Chunk は 500ms と 15 サンプル（1ms = 16 サンプル）
    prev = b"\x00\x00" * 15 + b"\x02\x00" * 8000
    cur = b"\x01\x00" * 16000
    # Act
    joined, prefix_ms = build_input(prev, cur, 3000)
    # Assert: 端数は先頭（古い側）から落とし、今の Chunk に接する末尾を残す
    assert prefix_ms == 500 and joined == b"\x02\x00" * 8000 + cur
    assert build_input(b"\x00\x00" * 15, cur, 3000) == (cur, 0)      # 1ms に満たなければ付けない


def test_to_absolute_drops_prefix_only_segments_and_shifts() -> None:
    segs = [STTSegment(0.5, 2.5, "前 Chunk 担当", -0.1, 0.0),
            STTSegment(2.0, 4.0, "境界跨ぎ", -0.1, 0.0),
            STTSegment(5.0, 7.0, "本体", -0.1, 0.0)]
    out = to_absolute(segs, chunk_start_ms=30000, prefix_ms=3000)
    assert [s.text for s in out] == ["境界跨ぎ", "本体"]
    assert out[0].start_ms == 29000 and out[0].end_ms == 31000
    assert out[1].start_ms == 32000


def test_to_absolute_uses_actual_prefix_and_keeps_opening_segments_without_overlap() -> None:
    """捨てる範囲とずらす幅は実際に付けた長さ（prefix_ms）。Overlap を付けなかった（0）ときは冒頭のセグメントを捨てず、ずらさない。"""
    # Arrange: 冒頭 0.4 秒で終わるセグメントと、その後のセグメント
    segs = [STTSegment(0.0, 0.4, "冒頭", -0.1, 0.0), STTSegment(0.4, 2.0, "続き", -0.1, 0.0)]
    # Act
    short = to_absolute(segs, chunk_start_ms=30000, prefix_ms=500)
    none = to_absolute(segs, chunk_start_ms=30000, prefix_ms=0)
    # Assert: 前 Chunk が短く 500 ms だけ付けたときは、その中に収まる「冒頭」だけを捨て、500 ms ずらす
    assert [(s.text, s.start_ms, s.end_ms) for s in short] == [("続き", 29900, 31500)]
    # Assert: 付けなかったときは捨てず、Chunk の開始からの時刻のまま
    assert [(s.text, s.start_ms, s.end_ms) for s in none] == [("冒頭", 30000, 30400), ("続き", 30400, 32000)]


def test_normalize_and_similarity() -> None:
    assert normalize("仕様について、確認します。") == normalize("仕様について確認します")
    assert normalize("ＡＢＣ 123") == "abc123"
    assert normalize_words("The quick, brown fox.") == ("the", "quick", "brown", "fox")
    assert _sim("仕様について確認します", "仕様について確認しました") > 0.8
    assert _sim("the quick brown fox", "the quick brown dog") == 0.75
    assert _sim("全く別の話", "予算の見直し") < 0.5


def test_similarity_treats_empty_normalized_text_as_different() -> None:
    """正規化で全部落ちた発話同士を「完全一致」にしない（基本設計 §11.3）。

    記号やフィラーだけの発話は normalize 後に空になる。これを 1.0 にすると必ず重複判定され、
    片方が削除される。除算（max(len_a, len_b) == 0）も起きない。
    """
    assert normalize("……") == ""
    assert _sim("……", "……") == 0.0
    assert _sim("……", "予算の見直し") == 0.0
    assert _sim("予算の見直し", "……") == 0.0


def test_empty_candidates_are_kept_both() -> None:
    a = _cand("a", "c1", 0, 2000, "……")
    b = _cand("b", "c2", 1000, 3000, "〜〜")
    assert decide_pair(a, b, overlap_ratio=0.5, text_similarity=0.8,
                       containment_min=0.3, containment_max=0.95) == "keep_both"


def _cand(i: str, chunk: str, s: int, e: int, text: str, conf: float = 0.5) -> Candidate:
    return Candidate(i, chunk, s, e, normalize(text), normalize_words(text), conf)


def _sim(a: str, b: str) -> float:
    return similarity(_cand("a", "c0", 0, 1000, a), _cand("b", "c1", 0, 1000, b))


def test_decide_pair_rules() -> None:
    th = dict(overlap_ratio=0.5, text_similarity=0.8, containment_min=0.3, containment_max=0.95)
    a = _cand("a", "c0", 28000, 30000, "来週までに対応します")
    b = _cand("b", "c1", 28100, 30100, "来週までに対応します。")
    assert decide_pair(a, b, **th) == "keep_a"                                   # ほぼ同一 → 先行側
    b_hi = _cand("b", "c1", 28100, 30100, "来週までに対応します", conf=0.9)
    assert decide_pair(a, b_hi, **th) == "keep_b"                                # confidence が高い方
    part = _cand("a", "c0", 28000, 30000, "来週までに")
    full = _cand("b", "c1", 27500, 31000, "来週までに対応します")
    assert decide_pair(part, full, **th) == "keep_b"                             # 部分重複 → 長い方
    other = _cand("b", "c1", 28100, 30100, "予算は据え置きです")
    assert decide_pair(a, other, **th) == "keep_both"                            # 別発話
    far = _cand("b", "c1", 31000, 33000, "来週までに対応します")
    assert decide_pair(a, far, **th) == "keep_both"                              # 時間が重ならない
    same_chunk = _cand("b", "c0", 28100, 30100, "来週までに対応します")
    assert decide_pair(a, same_chunk, **th) == "keep_both"


def _seg(i: str, chunk: str, s: int, e: int, text: str, conf: float = 0.5) -> Segment:
    return Segment(id=i, meeting_id="m", chunk_id=chunk, source="mic", segment_index=0, start_ms=s, end_ms=e,
                   text=text, normalized_text=normalize(text), confidence=conf, created_at=0)


def test_resolve_source_is_deterministic_and_marks_dups() -> None:
    th = Thresholds()
    segs = [
        _seg("s1", "c0", 0, 5000, "はじめに"),
        _seg("s2", "c0", 27000, 30500, "来週までに対応"),
        _seg("s3", "c1", 27200, 31000, "来週までに対応します"),      # s2 を包含 → s2 が dup
        _seg("s4", "c1", 31000, 36000, "次の議題です"),
        _seg("s5", "c1", 57000, 60000, "以上です"),
        _seg("s6", "c2", 57100, 60100, "以上です。"),                 # ほぼ同一 → 後続が dup
    ]
    r1 = resolve_source(segs, th)
    r2 = resolve_source(list(reversed(segs)), th)
    assert r1 == r2
    assert r1["s2"] == "dup_of:s3" and r1["s3"] == "kept"
    assert r1["s6"] == "dup_of:s5" and r1["s5"] == "kept"
    assert r1["s1"] == "kept" and r1["s4"] == "kept"


@pytest.mark.parametrize("separate_start_ms", [27100, 26900], ids=["starts-after", "starts-before"])
def test_rows_dropped_for_a_replaced_row_are_reconsidered(separate_start_ms: int) -> None:
    """重複として残した行（a）が、後で別の行（c）に置き換わったら、a の重複として外した行（x）を見直す。x と c は同じ Chunk の別の発話なので、
    x を外したままにすると、どの行にも残らない。x が a より先に始まる（x の番で a に負けた）ときも同じ。"""
    # Arrange: 前の Chunk の a は、後の Chunk の x（a の前半）と c（言い直した全文。確信度が高い）の両方に重なる
    th = Thresholds()
    segs = [_seg("a", "c0", 27000, 31000, "来週までに仕様書を更新して共有します", 0.6),
            _seg("x", "c1", separate_start_ms, 28500, "来週までに仕様書", 0.5),
            _seg("c", "c1", 28500, 31500, "来週までに仕様書を更新して共有します", 0.9)]
    # Act / Assert
    expected = {"a": "dup_of:c", "x": "kept", "c": "kept"}
    assert resolve_source(segs, th) == expected
    assert resolve_source(list(reversed(segs)), th) == expected


def test_reconsidered_row_stays_dropped_when_another_kept_row_covers_it() -> None:
    """見直した行が、残っている別の行の重複なら外したままにする（指すのは残っている行）。どちらも残さない・どちらも外す、にはしない。"""
    # Arrange: x と y は同じ発話（続いた 2 つの Chunk）。どちらも a の重複として外れ、a は c に置き換わる
    th = Thresholds()
    segs = [_seg("a", "c1", 27000, 31000, "来週までに仕様書を更新して共有します", 0.6),
            _seg("x", "c0", 27100, 28500, "来週までに仕様書", 0.5),
            _seg("y", "c2", 27200, 28500, "来週までに仕様書", 0.5),
            _seg("c", "c0", 28500, 31500, "来週までに仕様書を更新して共有します", 0.9)]
    # Act
    result = resolve_source(segs, th)
    # Assert
    assert (result["a"], result["c"]) == ("dup_of:c", "kept")
    assert sorted((result["x"], result["y"])) in (["dup_of:y", "kept"], ["dup_of:x", "kept"])
    assert result["x"] != "dup_of:x" and result["y"] != "dup_of:y"


async def test_separate_utterance_survives_the_merge_when_its_cover_is_replaced(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """上の見直しは、続いた Chunk の境界だけを比べる本番の経路（run_merge）でも効く。外れた行はどの版にも載らず、transcript から発話が消える。"""
    # Arrange
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, end_offset_ms=second.start_offset_ms)      # 続いた Chunk
        for index, (sid, chunk, start, end, text, conf) in enumerate((
                ("a", first, 27000, 31000, "来週までに仕様書を更新して共有します", 0.6), ("x", second, 27100, 28500, "来週までに仕様書", 0.5),
                ("c", second, 28500, 31500, "来週までに仕様書を更新して共有します", 0.9))):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',?,?,?,?,?,0)", (sid, chunk.id, index, start, end, text, conf))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == ["x", "c"]


def test_english_overlap_is_deduplicated_by_words() -> None:
    """英語の重複は単語単位の類似度で見つける。保存する normalized_text には空白が無く、それを分けると全文が 1 語になって、1 語違うだけで 0 になる。"""
    # Arrange: normalized_text は本番と同じ normalize の結果。8 語のうち 1 語だけ違う組と、別の発話の組
    th = Thresholds()
    same = [_seg("a", "c0", 27000, 30000, "We should ship the new release on Friday."),
            _seg("b", "c1", 27100, 30100, "we should ship this new release on Friday")]
    different = [_seg("a", "c0", 27000, 30000, "We should ship the new release on Friday."),
                 _seg("b", "c1", 27100, 30100, "Please review the budget before the next meeting")]
    # Act / Assert
    assert resolve_source(same, th) == {"a": "kept", "b": "dup_of:a"}
    assert resolve_source(different, th) == {"a": "kept", "b": "kept"}


async def test_only_adjacent_chunks_are_deduplicated(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """重複を解決するのは連番が隣り合う Chunk の間だけ（基本設計 §11）。Overlap は直前の Chunk からしか付けないので、離れた Chunk の行は
    時刻と文面が重なっても別の発話。"""
    # Arrange: 連番 0・1・2 に同じ文面の行を置く。0 と 2 は時刻が重なり、1 はどちらとも重ならない
    await create_meeting(client)
    for seq in range(3):
        await put_chunk(client, "m-1", seq, sine_pcm(1))

    async def merged(starts: dict[int, int]) -> list[str]:
        async with ctx.db.write() as conn:
            conn.execute("DELETE FROM transcript_segments")
            chunks = repo.list_chunks(conn, "m-1")
            for c in chunks:      # 30 秒の続いた Chunk
                repo.update_chunk(conn, c.id, end_offset_ms=c.start_offset_ms + 30000)
            for seq, start in starts.items():
                conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                             "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',0.5,0)", (f"s{seq}", chunks[seq].id, start, start + 3000))
            version = run_merge(conn, "m-1", ctx.settings.thresholds).transcript_version
            return [s.id for s in repo.list_segments(conn, "m-1", merged_version=version)]
    # Act / Assert
    assert await merged({0: 27000, 1: 90000, 2: 27200}) == ["s0", "s2", "s1"]
    assert await merged({0: 27000, 1: 27200, 2: 90000}) == ["s0", "s2"]             # 隣り合う組は従来どおり


@pytest.mark.parametrize(("later_confidence", "kept"), [(0.5, "from-chunk-0"), (0.9, "from-chunk-1")])
async def test_equal_confidence_keeps_the_preceding_chunk_even_if_it_starts_later(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  later_confidence: float, kept: str) -> None:
    """同点なら先行 Chunk を残す（基本設計 §11.3）。境界の時刻は揺れるので、後の Chunk の行が先に始まることがある。開始時刻の順では決めない。"""
    # Arrange: 後の Chunk（連番 1）の行の方が 200ms 早く始まる
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, end_offset_ms=second.start_offset_ms)      # 続いた Chunk
        for chunk, sid, start, conf in ((first, "from-chunk-0", 27200, 0.5), (second, "from-chunk-1", 27000, later_confidence)):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',?,0)", (sid, chunk.id, start, start + 3000, conf))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert: 確信度が違えば、従来どおり高い方
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == [kept]


@pytest.mark.parametrize(("second_start_ms", "rows", "kept"), [
    # 続いた Chunk の境界（30 秒）の重複は、境界をまたぐ長い行も含めて従来どおり 1 つにする
    (30000, ((28000, 30000), (28100, 30100)), ["s1"]),
    (30000, ((18000, 30000), (27000, 31000)), ["s1"]),
    # 続いていない Chunk には Overlap を付けない（handle_transcribe）。時刻が重なっていても別の発話
    (29000, ((28000, 30000), (28100, 30100)), ["s1", "s2"]),
    (31000, ((28000, 30000), (28100, 30100)), ["s1", "s2"]),
    # 続いていても、境界から離れた行は Overlap の音声ではない（STT の時刻が Chunk の外まで伸びたとき）
    (30000, ((36000, 40000), (36500, 40000)), ["s1", "s2"]),
    (30000, ((20000, 24000), (20500, 24000)), ["s1", "s2"]),
], ids=["contiguous", "long-segment", "overlapping-chunks", "gap", "after-the-window", "before-the-window"])
async def test_only_rows_near_a_contiguous_boundary_are_deduplicated(client: httpx.AsyncClient, ctx: AppContext, second_start_ms: int,
                                                                     rows: tuple[tuple[int, int], tuple[int, int]], kept: list[str]) -> None:
    """重複を解決するのは、続いた Chunk の境界の前後（merge_window_ms）に両方の行が掛かる組だけ（基本設計 §11.3）。"""
    # Arrange: 0〜30 秒の Chunk と、second_start_ms から始まる Chunk に、同じ文面の行を 1 つずつ置く
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(1))
    async with ctx.db.write() as conn:
        first, second = repo.list_chunks(conn, "m-1")
        repo.update_chunk(conn, first.id, start_offset_ms=0, end_offset_ms=30000)
        repo.update_chunk(conn, second.id, start_offset_ms=second_start_ms, end_offset_ms=second_start_ms + 30000)
        for sid, chunk, (start, end) in zip(("s1", "s2"), (first, second), rows, strict=True):
            conn.execute("INSERT INTO transcript_segments (id,meeting_id,chunk_id,source,segment_index,start_ms,end_ms,text,confidence,created_at) "
                         "VALUES (?,'m-1',?,'mic',0,?,?,'来週までに対応します',0.5,0)", (sid, chunk.id, start, end))
        # Act
        run_merge(conn, "m-1", ctx.settings.thresholds)
        # Assert
        assert [s.id for s in repo.list_segments(conn, "m-1", merged_version=1)] == kept
```

## 23.7 要約の検証と Map-Reduce

```python
# tests/test_summary.py
from __future__ import annotations

import json
import re

import pytest

from minutes_local.jobs.retry import BusinessValidationError, SchemaValidationError
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.map_reduce import estimate_tokens, split_windows, synthesize
from minutes_local.llm.prompts import reduce_prompt
from minutes_local.llm.provider import LLMRequest
from minutes_local.llm.schema import MeetingSummaryDraft
from minutes_local.llm.validate import SegmentIndex, _deadline_supported, parse_draft, validate
from minutes_local.merge.merger import TranscriptLine, format_for_llm
from tests.conftest import valid_summary_response

SEGS = {
    "aaaaaaaa-1111-4000-8000-000000000001": "田中さんが来週までに仕様書を更新します",
    "bbbbbbbb-2222-4000-8000-000000000002": "予算は据え置きで決定しました",
}
A, B = list(SEGS)


def _draft(**over: object) -> MeetingSummaryDraft:
    base = {"summary": "要約", "topics": [], "decisions": [], "actionItems": []}
    base.update(over)
    return MeetingSummaryDraft.model_validate(base)


def test_parse_draft_stage1_and_2() -> None:
    with pytest.raises(SchemaValidationError):
        parse_draft("not json")
    with pytest.raises(SchemaValidationError):
        parse_draft(json.dumps({"topics": []}))            # summary 欠落
    d = parse_draft(json.dumps({"summary": "s", "topics": [{"title": "t", "description": "d", "sourceSegmentIds": ["x"]}], "extra": 1}))
    assert d.topics[0].title == "t"


# JSON の読み取りの上限（整数の桁数・入れ子の深さ）を超える出力。最後の 1 つは、版によっては読み取りを通り、スキーマの検査で落ちる
OVER_DECODER_LIMITS = {
    "digits": '{"summary": "s", "extra": ' + "1" * 5_000 + "}",
    "nesting": '{"summary": "s", "extra": ' + "[" * 200_000 + "]" * 200_000 + "}",
    "nested-summary": '{"summary": ' + "[" * 100_000 + "]" * 100_000 + "}",
}


@pytest.mark.parametrize("content", OVER_DECODER_LIMITS.values(), ids=OVER_DECODER_LIMITS.keys())
async def test_output_beyond_the_decoder_limits_is_regenerated(content: str) -> None:
    """読み取りの上限を超える出力も、壊れた JSON と同じく 1 回だけ作り直す。ほかの例外のまま上げると、作り直さずにジョブの想定外の失敗になる。"""
    # Arrange
    fake = FakeSummaryProvider([content, valid_summary_response])
    # Act
    r = await synthesize(fake, "fake", "ja", "[00:00] [mic] [seg:aaaaaaaa] こんにちは", model_ctx_tokens=8192, fill_ratio=0.6)
    # Assert
    assert r.schema_retries == 1 and [q.temperature for q in fake.requests] == [0.2, 0.0]
    with pytest.raises(SchemaValidationError):
        parse_draft(content)


def test_schema_mismatch_does_not_carry_the_output() -> None:
    """失敗の文言はジョブの last_error に残る。生成した中身（会議の内容）は載せず、場所と理由だけにする。"""
    with pytest.raises(SchemaValidationError) as e:
        parse_draft(json.dumps({"summary": ["会議の中身"]}, ensure_ascii=False))
    assert "summary" in e.value.message and "会議の中身" not in e.value.message


# SEGS の本文をそのまま引用する根拠（段階2 を通る形）
QA = SEGS[A]                                            # 田中さんが来週までに仕様書を更新します
QB = SEGS[B]                                            # 予算は据え置きで決定しました
EV_A = {"quote": QA, "evidenceSpan": {"segmentId": A[:8], "start": 0, "end": len(QA)}}
EV_B = {"quote": QB, "evidenceSpan": {"segmentId": B[:8], "start": 0, "end": len(QB)}}


def test_validate_stage3_to_7() -> None:
    index = SegmentIndex(SEGS)
    draft = _draft(
        topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": [A[:8]]},
                {"title": "幻覚", "description": "d", "sourceSegmentIds": ["deadbeef"]},
                {"title": "空", "description": "d", "sourceSegmentIds": []},
                {"title": "仕様", "description": "dup", "sourceSegmentIds": [A[:8]]}],
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **EV_B}],
        actionItems=[{"task": "仕様書を更新", "assignee": "田中", "deadline": "来週", "sourceSegmentIds": [A[:8]], **EV_A},
                     {"task": "仕様書を更新", "assignee": "佐藤", "deadline": None, "sourceSegmentIds": [A[:8]], **EV_A},
                     {"task": "予算を確定", "assignee": None, "deadline": "月末", "sourceSegmentIds": [B[:8]], **EV_B}],
    )
    accepted, rejected, unresolved = validate(draft, index)
    assert [t.title for t in accepted.topics] == ["仕様"]
    assert accepted.topics[0].sourceSegmentIds == [A]                     # 短縮 ID → 完全 ID
    assert len(accepted.decisions) == 1
    assert [a.task for a in accepted.actionItems] == ["仕様書を更新"]
    reasons = {(r.kind, r.item.get("title") or r.item.get("assignee") or r.item.get("task")): r.reasons for r in rejected}
    assert reasons[("topic", "幻覚")] == ["SEGMENT_ID_NOT_FOUND"]
    assert reasons[("topic", "空")] == ["SEGMENT_ID_EMPTY"]
    assert reasons[("topic", "仕様")] == ["DUPLICATE"]
    assert reasons[("actionItem", "佐藤")] == ["ASSIGNEE_NOT_IN_TRANSCRIPT", "DUPLICATE"]
    assert reasons[("actionItem", "予算を確定")] == ["DEADLINE_NOT_IN_TRANSCRIPT", "CLAIM_NOT_SUPPORTED"]
    assert unresolved == ["deadbeef"]
    with pytest.raises(BusinessValidationError):
        validate(_draft(summary="   "), index)


def test_rejected_item_does_not_suppress_a_later_valid_duplicate() -> None:
    """重複の基準は採用した項目だけ（段 6）。根拠の無い項目が先に来ても、同じ内容の正しい項目を落とさない。採用した後の重複は落とす。"""
    # Arrange: どの種類も「根拠の無い項目 → 正しい項目 → その重複」の順
    draft = _draft(
        topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": ids} for ids in (["deadbeef"], [A[:8]], [A[:8]])],
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": ids, **EV_B} for ids in (["deadbeef"], [B[:8]], [B[:8]])],
        actionItems=[{"task": "仕様書を更新", "sourceSegmentIds": ids, **EV_A} for ids in (["deadbeef"], [A[:8]], [A[:8]])],
    )
    # Act
    accepted, rejected, _ = validate(draft, SegmentIndex(SEGS))
    # Assert
    assert [t.sourceSegmentIds for t in accepted.topics] == [[A]]
    assert [d.sourceSegmentIds for d in accepted.decisions] == [[B]]
    assert [a.sourceSegmentIds for a in accepted.actionItems] == [[A]]
    for kind in ("topic", "decision", "actionItem"):
        first, second = [r.reasons for r in rejected if r.kind == kind]
        assert "SEGMENT_ID_NOT_FOUND" in first and "DUPLICATE" not in first and second == ["DUPLICATE"]


def test_colliding_segment_refs_resolve_to_their_own_line() -> None:
    """transcript の行に出した短縮 ID は、先頭が何件衝突しても、それぞれ元の行に解決する。衝突した長さの ID はどれにも解決しない（§11.5）。"""
    # Arrange: 8 桁で 3 件、12 桁でも 2 件が衝突する。最後の 1 件は衝突しない
    ids = ["aaaaaaaa-1111-4000-8000-000000000001", "aaaaaaaa-2222-4000-8000-000000000001", "aaaaaaaa-3333-4000-8000-000000000001",
           "bbbbbbbb-1111-4000-8000-000000000001", "bbbbbbbb-1111-4000-8000-000000000002", "cccccccc-1111-4000-8000-000000000001"]
    text = format_for_llm([TranscriptLine(i, "mic", n, n + 1, "発言") for n, i in enumerate(ids)], [])
    index = SegmentIndex({i: "発言" for i in ids})
    # Act
    refs = re.findall(r"\[seg:([^\]]+)\]", text)
    # Assert
    assert [index.resolve(ref) for ref in refs] == ids
    assert [len(ref) for ref in refs] == [12, 12, 12, 36, 36, 8]
    assert [index.resolve(ref) for ref in ("aaaaaaaa", "bbbbbbbb", "bbbbbbbb-111")] == [None, None, None]


def test_nonexistent_full_id_is_not_resolved_by_its_prefix() -> None:
    """実在しない完全 ID は、先頭が実在の行と同じでも解決しない。切り詰めて解決すると、AI が作った ID が別の行の引用になる（段 3）。"""
    # Arrange
    made_up = A[:8] + "-ffff-4fff-8fff-ffffffffffff"
    draft = _draft(topics=[{"title": "仕様", "description": "d", "sourceSegmentIds": [made_up]}])
    # Act
    accepted, rejected, unresolved = validate(draft, SegmentIndex(SEGS))
    # Assert
    assert accepted.topics == [] and unresolved == [made_up]
    assert [r.reasons for r in rejected] == [["SEGMENT_ID_NOT_FOUND"]]


def test_validate_rejects_unquoted_and_misplaced_claims() -> None:
    """sourceSegmentIds が実在するだけでは段階2 を通らない（v4.0 §66）。"""
    index = SegmentIndex(SEGS)
    off_by_one = {"quote": "予算は据え置き", "evidenceSpan": {"segmentId": B[:8], "start": 2, "end": 9}}
    other_segment = {"quote": QB, "evidenceSpan": {"segmentId": A[:8], "start": 0, "end": len(QB)}}
    draft = _draft(
        decisions=[
            # 実在するIDを引きながら、そのセグメントにない文を引用する
            {"text": "全員リモート勤務へ移行", "sourceSegmentIds": [B[:8]],
             "quote": "全員リモート勤務へ移行すると決定しました",
             "evidenceSpan": {"segmentId": B[:8], "start": 0, "end": len(QB)}},
            # 引用は本文にあるが、位置がずれている
            {"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **off_by_one},
            # 引用元として挙げていないセグメントを根拠位置に指定する
            {"text": "予算は据え置きとする", "sourceSegmentIds": [B[:8]], **other_segment},
            # 引用は正しいが、主張が引用に裏付けられていない
            {"text": "来期の採用計画を承認", "sourceSegmentIds": [B[:8]], **EV_B},
        ],
    )
    accepted, rejected, _ = validate(draft, index)
    assert accepted.decisions == []
    assert [r.reasons for r in rejected] == [
        ["QUOTE_NOT_VERBATIM"],
        ["EVIDENCE_SPAN_MISMATCH"],
        ["EVIDENCE_SPAN_MISMATCH"],
        ["CLAIM_NOT_SUPPORTED"],
    ]


def test_deadline_needs_the_same_expression_in_quote() -> None:
    """quote に期限らしい表現があるだけでは、別の期限を通さない（段 5）。"""
    # Arrange: QA は「田中さんが来週までに仕様書を更新します」
    index = SegmentIndex(SEGS)
    deadlines = ["来週", "来週中", "月末", "11月20日", "再来週", "次回の定例まで"]

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "仕様書を更新", "assignee": "田中", "deadline": deadline, "sourceSegmentIds": [A[:8]], **EV_A}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons]
    # Act
    results = {d: reasons_for(d) for d in deadlines}
    # Assert: 「来週」と、「来週」を言い換えた期限は通る。別の相対表現・日付に換算した期限・quote に無い文言は落ちる
    assert results == {
        "来週": [], "来週中": [],
        "月末": ["DEADLINE_NOT_IN_TRANSCRIPT"], "11月20日": ["DEADLINE_NOT_IN_TRANSCRIPT"],
        "再来週": ["DEADLINE_NOT_IN_TRANSCRIPT"], "次回の定例まで": ["DEADLINE_NOT_IN_TRANSCRIPT"],
    }


def test_compound_deadline_is_not_matched_by_its_part() -> None:
    """「来月末」は 1 つの表現。quote の「来月上旬」は「来月」を含んでも「来月末」を裏付けない（段 5）。"""
    # Arrange
    sid = "cccccccc-3333-4000-8000-000000000003"
    quote = "鈴木さんが来月上旬に見積もりを出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons]
    # Act / Assert
    assert reasons_for("来月上旬") == []
    assert reasons_for("来月末") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_qualifier_after_no_is_one_expression() -> None:
    """「来月の末」は「来月末」と同じ 1 つの表現。quote の「来月の末」は裏付け、「来月に提出」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000044"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来月の末", "鈴木さんが来月の末までに見積もりを出します") == []
    assert reasons_for("来月末", "鈴木さんが来月の末までに見積もりを出します") == []
    assert reasons_for("来月の末", "鈴木さんが来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週の末", "鈴木さんが来週に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("今月の上旬", "鈴木さんが今月上旬に見積もりを出します") == []


def test_numbered_month_period_is_one_expression() -> None:
    """「11月末」「11月上旬」は月の番号と時期で 1 つの表現。quote の「12月末」「12月上旬」は裏付けない（「月末」「上旬」に縮めない。段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000045"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("11月末", "鈴木さんが11月末までに見積もりを出します") == []
    assert reasons_for("11月末", "鈴木さんが11月の末までに見積もりを出します") == []
    assert reasons_for("11月末", "鈴木さんが12月末までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月上旬", "鈴木さんが12月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2027年11月末", "鈴木さんが2026年11月末までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月末", "鈴木さんが来年11月末までに見積もりを出します") == []
    assert reasons_for("月末", "鈴木さんが月末までに見積もりを出します") == []
    # 時期の後ろの曜日（「11月末金曜」）も 1 つの表現。別の句の曜日を寄せ集めて裏付けない
    assert reasons_for("11月末金曜", "鈴木さんが11月末の金曜日に見積もりを出します") == []
    assert reasons_for("11月末金曜", "鈴木さんが11月末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月末金曜", "鈴木さんが11月末木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月上旬金曜", "鈴木さんが来月上旬に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 相対の年の月・年度の時期の後ろの曜日（「来年11月末金曜」「来年度末の金曜日」）も 1 つの表現。別の句の曜日を寄せ集めて裏付けない
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末の金曜日に見積もりを出します") == []
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年度末金曜", "鈴木さんが来年度末に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote"), [("来年11月末金曜", "鈴木さんが来年11月末。金曜に提出します"),
                                                 ("11月末金曜", "鈴木さんが11月末！金曜に提出します"),
                                                 ("明日午後5時", "鈴木さんが明日？午後5時に提出します"),
                                                 ("11/20 17:00", "鈴木さんが11/20。17:00に提出します")])
def test_deadline_expression_does_not_cross_sentence_end(deadline: str, quote: str) -> None:
    """期限の表現は文の終わり（「。」「！」「？」）をまたがない。別の文の時期と曜日・日と時刻・日付と時刻を寄せ集めて
    1 つの表現にし、deadline を裏付けない（段 5。数字と数字の間の「。」も同じ）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000053"
    index = SegmentIndex({sid: quote})
    item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
            "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), index)
    # Assert
    assert [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"] == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の文の曜日・週・日付と時刻を寄せ集めない（英語の表現・月名の日付・組にならない修飾・数字の日付）
    ("Friday 5pm", "Suzuki reviews it Friday. 5pm is the call.", False),
    ("Friday 5pm", "鈴木さんはFriday。5pmは別の会議です", False),
    ("Friday 17:00", "Suzuki submits it Friday! 17:00 is the review", False),
    ("tomorrow 5pm", "Will Suzuki submit it tomorrow? 5pm is the call", False),
    ("next week Friday", "Suzuki submits it next week. Friday is a holiday", False),
    ("November 20 5pm", "Suzuki submits it on November 20. 5pm is the call", False),
    ("next week 5pm", "Suzuki submits it next week. 5pm is the call", False),
    ("11/20 5pm", "鈴木さんの提出は11/20. 5pmは別の会議です", False),
    ("Friday 5pm", 'Suzuki said "I submit it Friday." 5pm is the call', False),
    ("Friday 5pm", "Suzuki submits it Friday.5pm is the call", False),
    # 同じ文の中なら従来どおり通る。略記の「.」は文の終わりではない
    ("Friday at 5pm", "Suzuki will submit it Friday at 5pm.", True),
    ("Friday 5pm", "It is late. Suzuki will submit it Friday at 5pm. Thanks.", True),
    ("November 20 5pm", "Suzuki will submit it on Nov. 20 at 5pm", True),
    ("Friday, Nov. 20", "Suzuki will submit it by Friday, Nov. 20.", True),
    ("the Acme Inc. meeting", "Suzuki will submit it by the Acme Inc. meeting", True),
    # 別の文の時刻だけの表現は、時刻だけの期限を裏付ける
    ("5pm", "Suzuki reviews it 11/20. Submit it by 5pm", True),
    ("5pm", "鈴木さんが11/20。5pmに提出", True),
])
def test_english_deadline_does_not_cross_sentence_end(deadline: str, quote: str, supported: bool) -> None:
    """英語の期限も文の終わり（「.」「!」「?」「。」）をまたがない。1 つの文に書いた期限は通る（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 日が違えば、時刻・時間帯が同じでも通さない
    ("今日午後5時", "鈴木さんが昨日午後5時に提出", False),
    ("昨日17時", "鈴木さんが今日17時に提出", False),
    ("本日17:00", "鈴木さんが昨日の17:00に提出", False),
    ("今日 5pm", "鈴木さんが昨日 5pmに提出", False),
    ("今日午後", "鈴木さんが昨日午後に提出", False),
    ("昨日午後5時", "鈴木さんが一昨日午後5時に提出", False),
    ("今日午後5時", "今日確認し、明日午後5時に提出", False),
    ("今日午後5時", "鈴木さんが午後5時に提出", False),
    # 日と時刻がそろえば通す（「の」・「本日」と「今日」の違いは問わない）
    ("今日午後5時", "鈴木さんが今日の午後5時に提出", True),
    ("今日17時", "鈴木さんが本日17時に提出", True),
    ("昨日 5pm", "鈴木さんが昨日 5pmに提出", True),
    ("一昨日午後5時", "鈴木さんが一昨日の午後5時に提出", True),
    ("今日中", "鈴木さんが今日中に提出", True),
    # 区切りを落としてつながった語の中の「今日」「本日」は数えず、曜日を切り落とさない
    ("日曜", "基本、日曜に提出", True),
    ("今日", "今、日程を調整中", False),
])
def test_japanese_today_and_yesterday_are_part_of_the_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「今日」「昨日」も「明日」と同じく、後ろの時刻と 1 つの表現として比べる。時刻だけで比べると、別の日の同じ時刻が裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 日が違えば、時刻が同じでも通さない（12 時間制・24 時間制）
    ("today 5pm", "Suzuki will submit it yesterday at 5pm", False),
    ("today at 5pm", "Suzuki will submit it by 5pm", False),
    ("yesterday 17:00", "Suzuki submitted it today at 17:00", False),
    ("today 5pm", "Suzuki reviews it today at 9am and submits it tomorrow at 5pm", False),
    ("yesterday 5pm", "Suzuki submitted it the day before yesterday at 5pm", False),
    ("yesterday", "Suzuki submitted it the day before yesterday", False),
    ("today 5pm", "Suzuki reviews it today. 5pm is the call", False),
    # 日と時刻がそろえば通す
    ("today", "Suzuki will submit it today.", True),
    ("today at 5pm", "Suzuki will submit it today, 5 p.m.", True),
    ("today 17:00", "Suzuki will submit it Today at 17:00", True),
    ("yesterday 5pm", "Suzuki submitted it yesterday at 5pm", True),
    ("the day before yesterday", "Suzuki submitted it the day before yesterday", True),
])
def test_today_and_yesterday_are_part_of_the_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「today」「yesterday」も、後ろの時刻と 1 つの表現として比べる。日を切り出さないと時刻だけが残り、別の日の同じ時刻が裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    ("5 p.m.", "Suzuki will submit it by 5 p.m.", True),
    ("5pm", "Suzuki will submit it by 5 p.m.", True),                          # 書き方の違いは問わない
    ("5 p.m.", "Suzuki will submit it by 5 PM", True),
    ("Friday 5 p.m.", "Suzuki will submit it Friday at 5:00 p.m.", False),     # 5:00 と 5 は従来どおり別の書き方
    ("Friday 5:30pm", "Suzuki will submit it Friday at 5:30 P.M. sharp", True),
    ("tomorrow 9 a.m.", "Suzuki will submit it tomorrow at 9 a.m., then call", True),
    ("next week 5 p.m.", "Suzuki will submit it next week 5pm", True),
    ("November 20, 5pm", "Suzuki will submit it on Nov. 20 at 5 p.m.", True),
    ("11/20 5pm", "鈴木さんが11/20 5 p.m.に提出", True),
    # 午前と午後、別の時刻は区別する
    ("5 p.m.", "Suzuki will submit it by 5 a.m.", False),
    ("Friday 5 p.m.", "Suzuki submits Friday 9 a.m. and reviews Monday 5 p.m.", False),
    # 日付に付いた時刻は、時刻だけの期限を裏付けない（従来の規則のまま）
    ("5pm", "鈴木さんが11/20 5 p.m.に提出", False),
    # 文の終わりはまたがない
    ("Friday 5pm", "Suzuki reviews it Friday. 5 p.m. is the call", False),
    # 数字の後ろの「a. m…」「p. m…」は時刻ではない
    ("5am", "Suzuki will finish section 5 a. moreover it is late", False),
])
def test_dotted_am_pm_is_the_same_time_expression(deadline: str, quote: str, supported: bool) -> None:
    """「5 p.m.」「5 P.M.」は「5pm」と同じ時刻。quote の側だけ「.」が空白に変わり、時刻として読めずに、そのまま引用した期限まで落ちていた（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の曜日と時刻を寄せ集めない
    ("Friday 午後5時", "鈴木さんがFriday 午前9時に確認し、Monday 午後5時に提出します", False),
    ("Friday 17時", "鈴木さんがFriday 9時に確認し、Monday 17時に提出します", False),
    ("Friday 午後5:30", "鈴木さんがFriday 午前5:30に確認し、Monday 午後5:30に提出します", False),
    ("Friday午後", "鈴木さんがFriday午前に確認し、Monday午後に提出します", False),
    ("tomorrow 午後5時", "鈴木さんがtomorrow 午前9時に確認し、Monday 午後5時に提出します", False),
    ("Friday 午後5時", "鈴木さんはFriday。午後5時は別の会議です", False),
    ("Friday 5時", "鈴木さんがFriday 5時半に提出します", False),
    # 時刻の付いた曜日は、曜日だけ・時刻だけの deadline を裏付けない（「金曜17時」「Friday 5pm」と同じ）
    ("17時", "鈴木さんがFriday 17時に提出します", False),
    ("Friday", "鈴木さんがFriday 17時に提出します", False),
    # 一緒に現れれば、書き方の違い（空白・「の」・読点・「at」・週の位置）を問わない
    ("Friday 午後5時", "鈴木さんがFriday 午後5時に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday 午後 5 時に提出します", True),
    ("Friday午後5時", "鈴木さんがFridayの午後5時に提出します", True),
    ("Fridayの17時", "鈴木さんがFriday、17時に提出します", True),
    ("Friday 17時まで", "鈴木さんがFriday at 17時に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday at 午後5時に提出します", True),
    ("next Friday 17時半", "鈴木さんがnext Friday 17時半に提出します", True),
    ("Friday next week 17時", "鈴木さんがnext week Friday 17時に提出します", True),
    ("Friday午後", "鈴木さんがFriday の午後に提出します", True),
    ("Friday 午後5時", "鈴木さんがFriday 午後5時 next to the lobby で渡します", True),      # 後ろに英語の語が続く
    ("Friday", "鈴木さんがFridayに確認し、17時に提出します", True),
    ("Friday", "鈴木さんがFridayに2時間で終えます", True),
    # 語の途中に当たった曜日（「Simon day」の「monday」）は曜日とみなさず、後ろの時刻は時刻として数える
    ("Monday 午後5時", "Simon day 午後5時に提出します", False),
    ("午後5時", "Simon day 午後5時に提出します", True),
])
def test_english_day_and_japanese_time_are_one_expression(deadline: str, quote: str, supported: bool) -> None:
    """英語の曜日・日の後ろの日本語の時刻・時間帯も、英語の時刻（「Friday 5pm」）と同じく 1 つの期限の表現にする（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_expression_within_a_sentence_ignores_commas() -> None:
    """同じ文の中なら、読点・「の」を挟んでも 1 つの表現のまま通る（区切りの違いを問わない。文の終わりだけを境目にする）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000054"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来年11月末金曜", "鈴木さんが来年11月末の金曜日に見積もりを出します") == []
    assert reasons_for("来週金曜", "鈴木さんが来週、金曜に見積もりを出します") == []
    assert reasons_for("11/20 17:00", "鈴木さんが11/20、17:00に提出します") == []


def test_month_period_shojun_is_one_expression() -> None:
    """「初旬」も月の時期。「来月初旬」は 1 つの表現で、quote の「来月中に」「来月上旬」「今月初旬」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000046"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ「初旬」なら（「の」・時刻付きも）通る
    assert reasons_for("来月初旬", "鈴木さんが来月初旬に見積もりを出します") == []
    assert reasons_for("来月の初旬", "鈴木さんが来月初旬に見積もりを出します") == []
    assert reasons_for("来年11月初旬", "鈴木さんが来年11月初旬に見積もりを出します") == []
    # 月だけ・別の時期・別の月の「初旬」では通さない
    assert reasons_for("来月初旬", "鈴木さんが来月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月初旬", "鈴木さんが来月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月初旬", "鈴木さんが今月初旬に確認し、来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月初旬", "鈴木さんが来年11月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_numbered_week_is_one_expression() -> None:
    """「第N週」も月の時期。「来月第2週」は 1 つの表現で、quote の「来月第3週」「来月中に」「今月第2週」は裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ月の同じ週なら（「の」・全角数字・時刻付きも）通る
    assert reasons_for("来月第2週", "鈴木さんが来月第2週に見積もりを出します") == []
    assert reasons_for("来月の第2週", "鈴木さんが来月第２週に見積もりを出します") == []
    assert reasons_for("来月第2週午後5時", "鈴木さんが来月第2週の午後5時までに見積もりを出します") == []
    # 同じ月の別の週・月だけ・別の月の同じ週では通さない
    assert reasons_for("来月第2週", "鈴木さんが来月第3週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週", "鈴木さんが来月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週", "鈴木さんが今月第2週に確認し、来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_numbered_week_with_weekday_is_one_expression() -> None:
    """「来月第2週金曜」は月・週・曜日を 1 つの表現として比べ、quote の別の句の週と曜日の寄せ集めでは裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000048"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ月・週・曜日なら（「の」・「曜日」・全角数字・時刻付きも）通る
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週金曜に見積もりを出します") == []
    assert reasons_for("来月第2週の金曜日", "鈴木さんが来月第２週の金曜に見積もりを出します") == []
    assert reasons_for("来月第2週金曜午後5時", "鈴木さんが来月第2週金曜の午後5時までに見積もりを出します") == []
    # 別の句の週と曜日の寄せ集め・別の曜日・別の週・別の月・曜日の無い quote では通さない
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週に確認し、来月第3週金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが今月第2週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月第2週金曜", "鈴木さんが来月第2週に見積もりを出し、金曜に報告します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_year_month_numbered_week_is_one_expression() -> None:
    """「来年11月第2週」は相対の年・月・週を 1 つの表現として比べ、quote の別の週では裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000049"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年・月・週なら（「の」・全角数字・曜日・時刻付きも）通る
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月第2週に見積もりを出します") == []
    assert reasons_for("来年11月の第2週", "鈴木さんが来年11月第２週に見積もりを出します") == []
    assert reasons_for("来年11月第2週金曜", "鈴木さんが来年11月第2週の金曜日に見積もりを出します") == []
    assert reasons_for("来年11月第2週午後5時", "鈴木さんが来年11月第2週の午後5時までに見積もりを出します") == []
    # 別の週・週の無い月・別の年・別の曜日では通さない
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月第3週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週", "鈴木さんが来年11月中に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週", "鈴木さんが再来年11月第2週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年11月第2週金曜", "鈴木さんが来年11月第2週木曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 週の付いた quote は、週の無い deadline「来年11月」を裏付けない（相対の月と日と同じ扱い）
    assert reasons_for("来年11月", "鈴木さんが来年11月第2週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_numbered_week_keeps_year_and_month_with_weekday() -> None:
    """月の無い相対の年の週（「来年第2週金曜」）、絶対の年・月の週（「2027年11月第2週金曜」「11月第2週金曜」）も年・月・週・曜日を 1 つの表現として比べ、
    quote の「金曜」や別の年・週では裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000050"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年・月・週・曜日なら（「の」・「日」付きも）通る
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが2027年11月第2週の金曜日に見積もりを出します") == []
    assert reasons_for("11月第2週金曜", "鈴木さんが11月第2週金曜に見積もりを出します") == []
    assert reasons_for("来年第2週金曜", "鈴木さんが来年の第2週金曜に見積もりを出します") == []
    # 曜日だけ・別の年・別の週では通さない
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2027年11月第2週金曜", "鈴木さんが2026年11月第2週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月第2週金曜", "鈴木さんが11月第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来年第2週金曜", "鈴木さんが来年第3週金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_following_week_weekday_is_one_expression() -> None:
    """「翌週金曜」は週と曜日を 1 つの表現として比べ、quote の「金曜」だけでは裏付けない。修飾の無い「金曜」は従来どおり通る（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000051"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("翌週金曜", "鈴木さんが金曜に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("翌週金曜", "鈴木さんが翌週金曜に見積もりを出します") == []
    assert reasons_for("金曜", "鈴木さんが金曜に見積もりを出します") == []


def test_following_weekend_is_one_expression() -> None:
    """「翌週末」は週と末を 1 つの表現として比べ、quote の「週末」「来週末」では裏付けない。同じ「翌週末」なら通る（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000052"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 別の週末は通さない
    assert reasons_for("翌週末", "鈴木さんが週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("翌週末", "鈴木さんが来週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("週末", "鈴木さんが翌週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 同じ週末は通る（「翌週の末」も「翌週末」と同じ。時刻も 1 つの表現）
    assert reasons_for("翌週末", "鈴木さんが翌週末に見積もりを出します") == []
    assert reasons_for("翌週末", "鈴木さんが翌週の末に見積もりを出します") == []
    assert reasons_for("翌週末午後5時", "鈴木さんが翌週末午後5時に見積もりを出します") == []
    assert reasons_for("翌週末午後5時", "鈴木さんが週末午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("週末", "鈴木さんが週末に見積もりを出します") == []


def test_attached_english_time_ends_at_word_boundary() -> None:
    """日付・相対の日に付いた英語の時刻は語の境目で終わる。quote の「明日5pmish」は deadline の「明日5pm」を裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000050"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 付いた時刻は（区切りの有無・後ろの日本語・別の日付が続いても）これまでどおり 1 つの表現で通る
    assert reasons_for("明日5pm", "鈴木さんが明日5pmに見積もりを出します") == []
    assert reasons_for("明日5pm", "鈴木さんが明日 5pm、11月20日に確認します") == []
    assert reasons_for("11月20日5pm", "鈴木さんが11月20日 5pm までに見積もりを出します") == []
    assert reasons_for("明日午後5時", "鈴木さんが明日午後5時に見積もりを出します") == []
    # 英字が続く長い語の中の時刻は切り出さない
    assert reasons_for("明日5pm", "鈴木さんが明日5pmishに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日5pm", "鈴木さんが11月20日 5pmish までに見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_deadline_is_not_assembled_from_parts_of_other_dates() -> None:
    """quote の別々の日付の部品（「今月上旬」の「上旬」と「来月下旬」の「来月」）を寄せ集めても「来月上旬」を裏付けない（段 5）。"""
    # Arrange
    sid = "dddddddd-4444-4000-8000-000000000004"
    quote = "鈴木さんが今月上旬に確認し、来月下旬に提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "確認して提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある組だけが通る
    assert reasons_for("来月下旬") == []
    assert reasons_for("今月上旬") == []
    assert reasons_for("来月上旬") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_month_period_and_time_are_one_expression() -> None:
    """「来月上旬午後5時」は月の時期と時刻で 1 つの表現。quote の別の月の時期に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dededede-4545-4000-8000-000000000045"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来月上旬午後5時", "鈴木さんが来月上旬の午後5時までに見積もりを出します") == []
    # 別の月の時期に付いた時刻と、時刻の無い「来月上旬」を寄せ集めても通さない
    assert reasons_for("来月上旬午後5時", "鈴木さんが今月上旬午後5時に確認し、来月上旬に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 月の時期に付いた英語の時刻は、時刻だけの deadline を裏付けない（日付に付いた時刻と同じ。_ATTACHED_TIME_EN）
    assert reasons_for("5pm", "鈴木さんが来月上旬 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月上旬5pm", "鈴木さんが来月上旬 5pm に見積もりを出します") == []


def test_relative_week_or_month_and_time_are_one_expression() -> None:
    """「来月午後5時」は相対の月と時刻で 1 つの表現。quote の別の月・週に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "d9d9d9d9-4747-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来月午後5時", "鈴木さんが来月の午後5時までに見積もりを出します") == []
    assert reasons_for("来週17時", "鈴木さんが来週17時に見積もりを出します") == []
    # 別の月・週に付いた時刻と、時刻の無い「来月」「来週」を寄せ集めても通さない
    assert reasons_for("来月午後5時", "鈴木さんが今月午後5時に確認し、来月に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週午後5時", "鈴木さんが今週午後5時に確認し、来週に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付いた quote は、時刻の付かない deadline を裏付けない（年・月の時期と同じ）
    assert reasons_for("来月", "鈴木さんが来月午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月", "鈴木さんが来月に見積もりを出します") == []
    # 相対の月に付いた英語の時刻は、時刻だけの deadline を裏付けない（_ATTACHED_TIME_EN）
    assert reasons_for("5pm", "鈴木さんが来月 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月5pm", "鈴木さんが来月 5pm に見積もりを出します") == []


def test_week_end_and_time_are_one_expression() -> None:
    """「来週末午後5時」は週末と時刻で 1 つの表現。quote の別の週末に付いた時刻を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dfdfdfdf-4646-4000-8000-000000000046"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無は問わない）なら通る
    assert reasons_for("来週末午後5時", "鈴木さんが来週末の午後5時までに見積もりを出します") == []
    assert reasons_for("週末17時", "鈴木さんが週末17時に見積もりを出します") == []
    # 時刻の違う週末、別の週末に付いた時刻と時刻の無い「来週末」の寄せ集めは通さない
    assert reasons_for("来週末午後5時", "鈴木さんが来週末午前9時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週末午後5時", "鈴木さんが今週末午後5時に確認し、来週末に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付かない週末は従来どおり（「来週の末」も「来週末」と同じ）
    assert reasons_for("来週末", "鈴木さんが来週の末に見積もりを出します") == []
    # 日本語の助詞・語（「中に」）は修飾として扱わない（「来週中に11月20日」は「来週」と「11月20日」の両方で比べる）
    assert reasons_for("来週中に11月20日", "鈴木さんが来週、11月20日までに見積もりを出します") == []


def test_relative_day_and_time_are_one_expression() -> None:
    """「明日午後5時」は相対の日と時刻で 1 つの表現。quote の別の句の「明日」と「午後5時」を寄せ集めても裏付けない（段 5）。"""
    # Arrange
    sid = "dfdfdfdf-4747-4000-8000-000000000047"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無・英語の時刻を問わない）なら通る
    assert reasons_for("明日午後5時", "鈴木さんが明日の午後5時までに見積もりを出します") == []
    assert reasons_for("明後日17時", "鈴木さんが明後日17時に見積もりを出します") == []
    assert reasons_for("明日5pm", "鈴木さんが明日 5pm に見積もりを出します") == []
    # 別の句の「明日」と時刻、時刻の違う「明日」、別の相対の日に付いた時刻は通さない
    assert reasons_for("明日午後5時", "鈴木さんが明日確認し、明後日午後5時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("明日午後5時", "午後5時に会議があり、鈴木さんが明日見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("明日午後5時", "鈴木さんが明日午前9時に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 「明日」に付いた英語の時刻は、時刻だけの deadline を裏付けない（日付に付いた時刻と同じ）
    assert reasons_for("5pm", "鈴木さんが明日 5pm に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付かない相対の日は従来どおり
    assert reasons_for("明日", "鈴木さんが明日までに見積もりを出します") == []


def test_japanese_time_of_day_is_part_of_the_deadline_expression() -> None:
    """日付・曜日などの後ろの「午前」「午後」は時刻と同じく 1 つの表現（「来週金曜午後」）。quote の「来週金曜午前」や、別の句の
    「午後」を寄せ集めても裏付けない（段 5。英語の「friday afternoon」と同じく時間帯を落とさない）。"""
    # Arrange
    sid = "dfdfdfdf-4848-4000-8000-000000000048"

    def reasons_for(deadline: str, quote: str) -> list[str]:
        index = SegmentIndex({sid: quote})
        item = {"task": "見積もりを出す", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]],
                "quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ組（「の」の有無・「午前中」の「中」は問わない）なら通る
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜の午後に見積もりを出します") == []
    assert reasons_for("11月20日午後", "鈴木さんが11月20日午後に見積もりを出します") == []
    assert reasons_for("明日午前中", "鈴木さんが明日の午前中に見積もりを出します") == []
    # 時間帯の違う同じ日、別の句の時間帯との寄せ集めは通さない
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜午前に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日午後", "鈴木さんが11月20日午前に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週金曜午後", "鈴木さんが来週金曜に確認し、午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時間帯の付いた quote は、時間帯の無い deadline を裏付けない（時刻の付いた quote と同じ）
    assert reasons_for("来週金曜", "鈴木さんが来週金曜午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻は従来どおり時刻として比べる（「午後5時」は「午後」と別の表現）
    assert reasons_for("来週金曜午後5時", "鈴木さんが来週金曜の午後5時に見積もりを出します") == []
    assert reasons_for("来週金曜午後5時", "鈴木さんが来週金曜午後に見積もりを出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_deadline_year_must_match_the_quote() -> None:
    """年の付いた日付は年まで 1 つの表現。quote の 2026 年は deadline の 2027 年の同じ月日を裏付けない（段 5）。"""
    # Arrange
    sid = "eeeeeeee-5555-4000-8000-000000000005"
    quote = "鈴木さんが2026年11月20日と2026/12/1と26年3月5日までに提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ年なら通り、年が違えば月日が同じでも落ちる。年の無い月日も、どの年かを quote から言えないので通さない
    assert reasons_for("2026年11月20日") == []
    assert reasons_for("2027年11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1") == []
    assert reasons_for("2026/12/2") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 2 桁の年（「26年」）も年まで比べる。元号の付いた年は元号まで比べる（test_deadline_era_must_match_the_quote）
    assert reasons_for("26年3月5日") == []
    assert reasons_for("27年3月5日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    ("2027年の11月20日", "2026年の11月20日に提出します", False),
    ("2027年の11月20日", "2027年の11月20日に提出します", True),
    ("2027年11月20日", "2027年の11月20日に提出します", True),           # 「の」の有無は問わない
    ("2027年の11月20日", "2027年11月20日に提出します", True),
    ("27年の11月20日", "26年の11月20日に提出します", False),
    ("令和9年の11月20日", "平成9年の11月20日に提出します", False),
    ("令和9年の11月20日", "令和9年の11月20日に提出します", True),
    ("令和元年の5月1日", "平成元年の5月1日に提出します", False),
    ("11月20日", "2027年の11月20日に提出します", False),               # 年の無い期限は、年の付いた quote では裏付けない
])
def test_deadline_absolute_year_joined_with_no_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """数字・元号の年と月日の間に「の」が入っても、年まで 1 つの表現。落とすと、quote の 2026 年が deadline の 2027 年を裏付ける（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_relative_year_must_match_the_quote() -> None:
    """相対の年（再来年・来年・今年・去年）の付いた日付は年まで 1 つの表現。quote の「再来年11月20日」は deadline の「来年11月20日」を裏付けない（段 5）。"""
    # Arrange
    farther, same = "再来年11月20日までに提出", "来年11月20日までに提出"
    # Act / Assert: 年が違えば月日が同じでも落ちる。同じ相対の年なら通る（「の」を挟んでもよい）
    assert not _deadline_supported("来年11月20日", farther)
    assert _deadline_supported("来年11月20日", same)
    assert _deadline_supported("来年11月20日", "来年の11月20日までに提出")
    assert _deadline_supported("再来年11月20日", "再来年11月20日までに提出")
    assert not _deadline_supported("今年11月20日", "去年11月20日までに提出")
    assert not _deadline_supported("11月20日", "来年11月20日までに提出")


def test_deadline_standalone_relative_year_must_match_the_quote() -> None:
    """相対の年だけの期限（「来年」「来年末」「来年11月」「来年度」）も 1 つの表現。quote の「再来年」は deadline の「来年」を裏付けない（段 5）。

    期限の表現として切り出さないと _phrase_in の部分一致になり、「来年」が「再来年」の中に当たる。
    """
    # Act / Assert: 同じ相対の年なら通る（「の」を挟んでもよい）
    assert _deadline_supported("来年", "来年までに提出")
    assert _deadline_supported("再来年", "再来年に提出")
    assert _deadline_supported("来年末", "来年の末までに提出")
    assert _deadline_supported("来年11月", "来年の11月に提出")
    assert _deadline_supported("来年度末", "来年度末までに提出")
    assert _deadline_supported("来年春", "来年の春に提出")
    # 年が違えば落ちる（「来年」は「再来年」の中にも現れる）
    assert not _deadline_supported("来年", "再来年までに提出")
    assert not _deadline_supported("今年", "去年までに提出")
    # 後ろの月・時期・年度も年と 1 つの表現。違えば落ち、付いた quote は付いていない deadline を裏付けない
    assert not _deadline_supported("来年11月", "来年3月に提出")
    assert not _deadline_supported("来年末", "来年に提出")
    assert not _deadline_supported("来年度末", "来年度に提出")
    assert not _deadline_supported("来年春", "来年秋に提出")
    assert not _deadline_supported("来年度上期", "来年度下期に提出")
    assert not _deadline_supported("来年", "来年11月20日までに提出")
    # 後ろの時刻も年と 1 つの表現。同じ年の時刻なら通り、別の年に付いた時刻と寄せ集めて裏付けない
    assert _deadline_supported("来年度末午後5時", "来年度末の午後5時までに提出")
    assert not _deadline_supported("来年度末午後5時", "今年度末午後5時に確認し、来年度末に提出")
    # 相対の年に付いた英語の時刻は、時刻だけの deadline を裏付けない（_ATTACHED_TIME_EN）
    assert not _deadline_supported("5pm", "来年度末 5pm までに提出")
    assert _deadline_supported("来年度末5pm", "来年度末 5pm までに提出")


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 年度と月日が並んでいれば通る（「の」の有無は問わない。後ろの曜日・時刻も同じ）
    ("来年度11月20日", "来年度11月20日までに提出", True),
    ("来年度11月20日", "来年度の11月20日までに提出", True),
    ("来年度の11月20日金曜午後5時", "来年度11月20日の金曜日の午後5時に提出", True),
    # 別の句の年度と月日を寄せ集めて裏付けない
    ("来年度11月20日", "来年度に確認し、11月20日に提出", False),
    ("来年度11月20日", "今年度11月20日に確認し、来年度に提出", False),
    ("来年度11月20日", "再来年度11月20日に提出", False),
    # 「度」の有無は別の表現（来年度の 2 月は、来年の 2 月ではない）
    ("来年度11月20日", "来年11月20日に提出", False),
    ("来年11月20日", "来年度11月20日に提出", False),
    # 年の無い期限は、年度の付いた quote では裏付けない
    ("11月20日", "来年度11月20日に提出", False),
    # 年度の後ろの月・月の時期・番号の付いた週も 1 つの表現
    ("来年度11月", "来年度の11月に提出", True),
    ("来年度11月", "来年度3月に提出", False),
    ("来年度", "来年度11月に提出", False),
    ("来年度11月末", "来年度の11月末に提出", True),
    ("来年度11月末", "来年度に確認し、11月末に提出", False),
    ("来年度11月第2週金曜", "来年度11月の第2週の金曜日に提出", True),
    ("来年度11月第2週", "来年度に確認し、11月第2週に提出", False),
    ("来年度第2週金曜", "来年度に確認し、第2週金曜に提出", False),
    # スラッシュの月日も同じ（相対の年は「度」が無くても）
    ("来年度11/20", "来年度の11/20に提出", True),
    ("来年度11/20", "来年度に確認し、11/20に提出", False),
    ("来年11/20", "来年に確認し、11/20に提出", False),
    ("11/20", "来年度11/20に提出", False),
    # 数字・元号の年度も同じ
    ("2027年度11月20日", "2027年度の11月20日に提出", True),
    ("2027年度11月20日", "2027年度に確認し、11月20日に提出", False),
    ("2027年度11月20日", "2027年11月20日に提出", False),
    ("令和9年度11月20日", "令和8年度11月20日に提出", False),
    ("11月20日", "2027年度11月20日に提出", False),
    ("11月末", "2027年度11月末に提出", False),
    ("11月第2週", "2027年度11月第2週に提出", False),
])
def test_deadline_fiscal_year_must_be_attached_to_the_date_in_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """年度（「来年度」「2027年度」）も後ろの月日・月と 1 つの表現。分けると、quote の別の句の年度と月日を寄せ集めて裏付ける（段 5）。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    text = f"鈴木さんが{quote}します"
    evidence = {"quote": text, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(text)}}
    item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: text}))
    # Assert
    assert [reason for r in rejected for reason in r.reasons] == ([] if supported else ["DEADLINE_NOT_IN_TRANSCRIPT"])


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 時刻とタイムゾーンが同じなら通る（括弧・空白・「の」「at」「まで」・前後の語・日本語の語順は問わない）
    ("5pm JST", "5 p.m. (JST) に提出", True),
    ("Friday 5pm EST", "by Friday at 5pm EST", True),
    ("by 5pm JST", "at 5pm JST に提出", True),
    ("11/20 5pm JST", "11/20 の 5pm JST に提出", True),
    ("11月20日の午後5時（日本時間）", "日本時間の11月20日午後5時に提出", True),
    ("明日17時JSTまで", "明日の17時（JST）に提出", True),
    ("5pm Pacific", "5pm Pacific time に提出", True),
    ("17:00 GMT+9", "17:00（GMT+9）に提出", True),
    ("2026-11-20T17:00+09:00", "2026-11-20T17:00+09:00 に提出", True),
    # タイムゾーンが違う（時刻だけ・日付や曜日の付いた時刻）
    ("5pm JST", "5pm PST に提出", False),
    ("17:00 UTC", "17:00 JST に提出", False),
    ("5pm ET", "5pm PT に提出", False),
    ("5pm Pacific time", "5pm Eastern time に提出", False),
    ("5pm Tokyo time", "5pm London time に提出", False),
    ("Friday 5pm EST", "by Friday 5pm PST", False),
    ("11/20 5pm JST", "11/20 5pm PST に提出", False),
    ("明日17時JST", "明日17時PSTに提出", False),
    ("11月20日午後5時（日本時間）", "11月20日午後5時（米国東部時間）に提出", False),
    ("日本時間の11月20日午後5時", "太平洋時間の11月20日午後5時に提出", False),
    ("17:00 UTC", "17:00 UTC+9 に提出", False),
    ("17:00 GMT+9", "17:00 GMT+9:30 に提出", False),
    ("2026-11-20T17:00+09:00", "2026-11-20T17:00-09:00 に提出", False),
    # 別の時刻に付いたタイムゾーンを寄せ集めない
    ("11/20 5pm JST", "11/20 5pm PST に確認し、11/21 5pm JST に提出", False),
    ("6pm JST", "5pm JST, 6pm PST に提出", False),
    # quote に無いタイムゾーンを足した期限は裏付けない。知らない略記も同じ
    ("5pm JST", "5pm に提出", False),
    ("2026-11-20 17:00Z", "2026-11-20 17:00 に提出", False),
    ("5pm XYZ", "5pm JST に提出", False),
    ("5pm XYZ", "5pm XYZ に提出", True),
    ("5pm JST, 8am XYZ", "5pm JST に確認し、8am PST に提出", False),
    ("5pm JST, 8am XYZ", "5pm JST, 8am XYZ に提出", True),
    # 地名だけのタイムゾーンも、quote に無ければ・違えば落とす
    ("5pm Tokyo", "5pm London に提出", False),
    ("5pm Tokyo", "5pm Tokyo time に提出", True),
    ("5pm New York", "5pm に提出", False),
    ("17:00 Asia/Tokyo", "17:00 に提出", False),
    ("17:00 Asia/Tokyo", "17:00 (Asia/Tokyo) に提出", True),
    ("5:30 PM AoE", "5:30 PM に提出", False),
    ("午後5時（米時間）", "午後5時に提出", False),
    ("米東部時間の午後5時", "豪東部時間の午後5時に提出", False),
    ("午後5時（米東部時間）", "米東部時間の午後5時に提出", True),
    ("5pm JST Friday", "5pm JST on Friday に提出", True),
    # 時刻の後ろに続く、タイムゾーンではない語は従来どおり
    ("17時MTGまで", "17時のMTGまでに提出", True),
    ("11/20 17:00 MTG", "11/20 17:00 の定例MTGに提出", True),
    ("5pm EOD", "EOD, 5pm に提出", True),
    ("5pm Friday", "5pm on Friday に提出", True),
    # 換算はしない（同じ時差でも、書き方が違えば別の表現）
    ("5pm JST", "5pm UTC+9 に提出", False),
    # タイムゾーンの無い期限は、quote に付いていても従来どおり通す。時刻の範囲・時間の長さはタイムゾーンではない
    ("午後5時", "日本時間の午後5時に提出", True),
    ("10:00-11:00", "10:00から11:00に提出", True),
    ("11/20 at 5pm sharp", "11/20 5pm に提出", True),
    ("終了時間17時", "終了時間を17時にして提出", True),
])
def test_deadline_time_zone_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """期限の時刻にタイムゾーンが付いていれば、quote の同じ時刻にも同じものが付いていることを求める（段 5）。落とすと、「5pm PST」が「5pm JST」を裏付ける。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    text = f"鈴木さんが {quote}します"
    evidence = {"quote": text, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(text)}}
    item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    _, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: text}))
    # Assert
    assert ("DEADLINE_NOT_IN_TRANSCRIPT" not in [reason for r in rejected for reason in r.reasons]) is supported


def test_deadline_era_must_match_the_quote() -> None:
    """元号の付いた日付は元号まで 1 つの表現。quote の令和 8 年は deadline の平成 8 年の同じ月日を裏付けない（段 5）。"""
    # Arrange
    sid = "ffffffff-6666-4000-8000-000000000006"
    quote = "鈴木さんが令和8年11月20日と令和元年5月1日までに提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ元号・同じ年なら通り、元号が違えば年の数字と月日が同じでも落ちる（元年も同じ）
    assert reasons_for("令和8年11月20日") == []
    assert reasons_for("平成8年11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("令和元年5月1日") == []
    assert reasons_for("平成元年5月1日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 午前と午後が違う・片方にしか無い
    ("午後5:30", "鈴木さんが午前5:30に提出", False),
    ("午後5:30", "鈴木さんが5:30に提出", False),
    ("5:30", "鈴木さんが午後5:30に提出", False),
    ("午後の5:30", "鈴木さんが午前の5:30に提出", False),
    ("午後の5時", "鈴木さんが午前の5時に提出", False),
    ("Friday 午後5:30", "鈴木さんがFriday 午前5:30に提出", False),
    # 日付・曜日などと 1 つの表現。別の句の時間帯と時刻を寄せ集めない
    ("11月20日午後5:30", "鈴木さんが11月20日午前5:30に提出", False),
    ("11月20日午後5:30", "11月20日午後に確認し、5:30に提出", False),
    ("明日午後5:30", "明日午後に確認し、明後日5:30に提出", False),
    # 時刻が違う
    ("午後5:30", "鈴木さんが午後5:00に提出", False),
    # 午前・午後と時刻がそろえば通す（「の」・空白は問わない）
    ("午後5:30", "鈴木さんが午後5:30に提出", True),
    ("午後5:30", "鈴木さんが午後の 5:30に提出", True),
    ("午後5時", "鈴木さんが午後の5時に提出", True),
    ("11月20日午後5:30", "鈴木さんが11月20日の午後5:30に提出", True),
    ("来週金曜午後5:30", "鈴木さんが来週の金曜、午後5:30に提出", True),
    ("11/20 午後5:30", "鈴木さんが11/20 午後5:30に提出", True),
    ("5:30", "鈴木さんが5:30に提出", True),
])
def test_colon_time_keeps_the_japanese_meridiem(deadline: str, quote: str, supported: bool) -> None:
    """「午後5:30」も「午後5時」と同じく、午前・午後まで 1 つの時刻として比べる。落とすと、「午前5:30」が「午後5:30」を裏付けてしまう（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


def test_deadline_time_must_match_the_quote() -> None:
    """日付と時刻は 1 つの表現。quote の「11月20日午前9時」は deadline の「11月20日午後5時」を裏付けない（段 5）。"""
    # Arrange
    sid = "cdcdcdcd-8888-4000-8000-000000000008"
    quote = "鈴木さんが11月20日午前9時までに提出し、11/21 17:00に共有します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ日付・同じ時刻なら通り（「の」の有無は問わない）、日付が同じでも時刻が違えば落ちる
    assert reasons_for("11月20日午前9時") == []
    assert reasons_for("11月20日の午前9時") == []
    assert reasons_for("11月20日午後5時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/21 17:00") == []
    assert reasons_for("11/21 9:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻の付いた quote は、時刻の無い同じ日付の deadline を裏付けない（年の無い月日と同じ扱い）。時刻だけの deadline も同じ
    assert reasons_for("11月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("午前9時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_month_and_day_are_matched_as_a_pair() -> None:
    """相対の月と日（「来月20日」）は 1 つの表現。quote の「来月21日」の「来月」は deadline の「来月20日」を裏付けない（段 5）。"""
    # Arrange
    sid = "efefefef-9999-4000-8000-000000000009"
    quote = "鈴木さんが来月21日に提出します"
    other_sid = "fefefefe-9999-4000-8000-00000000000a"
    other_quote = "佐藤さんが来月に共有します"
    index = SegmentIndex({sid: quote, other_sid: other_quote})

    def reasons_for(deadline: str, segment: str = sid, text: str = quote) -> list[str]:
        evidence = {"quote": text, "evidenceSpan": {"segmentId": segment[:8], "start": 0, "end": len(text)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [segment[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 日が違えば別の表現（「来月」だけに縮まない）
    assert not _deadline_supported("来月20日", quote)
    assert _deadline_supported("来月21日", quote)
    # 同じ月と日なら通り（「の」の有無は問わない）、日が違えば落ちる。日の付いた quote は日の無い「来月」を裏付けない
    assert reasons_for("来月21日") == []
    assert reasons_for("来月の21日") == []
    assert reasons_for("来月20日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月21日") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日の無い相対の月は、これまでどおり同じ表現の quote で通る
    assert reasons_for("来月", other_sid, other_quote) == []
    assert reasons_for("来月20日", other_sid, other_quote) == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_weekday_and_time_are_matched_as_a_pair() -> None:
    """曜日と時刻（「来週金曜9時」「月曜17時」）は 1 つの表現。quote の別の句の曜日と時刻を寄せ集めて裏付けない（段 5）。"""
    # Arrange
    sid = "f0f0f0f0-aaaa-4000-8000-00000000000b"
    quote = "鈴木さんが来週金曜9時に確認し、月曜日の17時に提出します"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある曜日と時刻の組は、書き方（「の」・「曜日」と「曜」）が違っても通る
    assert reasons_for("来週金曜9時") == []
    assert reasons_for("来週の金曜の9時") == []
    assert reasons_for("月曜17時") == []
    assert reasons_for("月曜日17時") == []
    # 別の句の曜日と時刻は寄せ集めない。時刻の付いた quote は時刻の無い曜日を裏付けない（日付と時刻と同じ扱い）
    assert reasons_for("来週金曜17時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("月曜9時") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来週金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_week_and_weekday_are_matched_as_a_pair() -> None:
    """週と曜日の組は 1 つの表現。quote の「今週金曜」と別の「来週」を寄せ集めて deadline の「来週金曜」を裏付けない（段 5）。

    英語も同じ。normalize は空白を落とすので、「next week friday」が「friday」だけに縮んで「this week friday」に通ることもない。
    """
    # Arrange
    sid = "abababab-7777-4000-8000-000000000007"
    quote = "鈴木さんが今週金曜に確認し、来週提出します。佐藤さんはthis week fridayにレビューし、next weekに送ります"
    index = SegmentIndex({sid: quote})
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}

    def reasons_for(deadline: str) -> list[str]:
        item = {"task": "確認して提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: quote にある組は、書き方（「の」・語順）が違っても通る
    assert reasons_for("今週金曜") == []
    assert reasons_for("今週の金曜") == []
    assert reasons_for("this week friday") == []
    assert reasons_for("Friday this week") == []
    assert reasons_for("来週") == []
    assert reasons_for("next week") == []
    # 別の週の曜日は通さない。組の部品だけ（どの週の金曜かを言えない）も通さない
    assert reasons_for("来週金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next week friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("金曜") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_english_week_phrases_are_not_matched_as_fragments() -> None:
    """英語の「next week」「end of」は部品として切り出さない（文字列そのものが quote に現れることを求める）。

    部品にすると「end of month」が「end of the week」の「end of」に、「next weekend」が「next week」に通り、
    別々の句の部品（「end of the month」と「next week」）を寄せ集めて「end of next week」も通る（段 5）。
    """
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "cdcdcdcd-8888-4000-8000-000000000008"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ句なら通る
    assert reasons_for("next week", "Suzuki will submit it next week") == []
    assert reasons_for("end of month", "Suzuki will submit it by the end of month") == []
    # 別の句の部品では通さない
    assert reasons_for("end of month", "Suzuki will submit it by the end of the week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next weekend", "Suzuki will submit it next week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("end of next week", "Suzuki checks at the end of the month, then submits next week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時刻と組にならない週の修飾も落とさない（時刻が合っても週が違えば通さない）
    assert reasons_for("next week 5pm", "Suzuki will submit it next week 5pm") == []
    assert reasons_for("next week 5pm", "Suzuki will submit it this week 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("next week 5pm", "Suzuki will submit it at 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm next week", "Suzuki will submit it 5pm this week") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 月・年の修飾も同じ（表現として切り出されないので、時刻だけで比べると修飾が落ちる）
    assert reasons_for("next month 5pm", "Suzuki will submit it next month 5pm") == []
    assert reasons_for("next month 5pm", "Suzuki will submit it this month 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("this year 5pm", "Suzuki will submit it next year 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 時間帯の修飾（「afternoon」）も表現として切り出さないので、残っていれば deadline 全体を句として求める
    assert reasons_for("friday afternoon", "Suzuki will submit it friday afternoon") == []
    assert reasons_for("friday afternoon", "Suzuki will submit it friday morning") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow evening", "Suzuki will submit it tomorrow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 句全体で比べるので、間に語の入る言い方（「next week at 5pm」）は通さない側に倒す（組の形の「at」の省略はここでは効かない）
    assert reasons_for("next week 5pm", "Suzuki will submit it next week at 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_day_after_tomorrow_is_one_expression() -> None:
    """「day after tomorrow」は 1 つの表現。quote のその中の「tomorrow」は deadline の「tomorrow」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "abababab-7777-4000-8000-000000000007"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("tomorrow", "Suzuki will submit the day after tomorrow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow", "Suzuki will submit it tomorrow") == []
    assert reasons_for("day after tomorrow", "Suzuki will submit the day after tomorrow") == []
    assert reasons_for("the day after tomorrow", "Suzuki will submit it the day after tomorrow") == []


def test_month_after_next_is_not_next_month() -> None:
    """「再来月末」「再来週末」は 1 つの表現。quote のその中の「来月末」「再来週」は deadline の「来月末」「再来週末」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "a1a1a1a1-1010-4000-8000-000000000010"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert
    assert reasons_for("来月末", "鈴木さんが再来月末までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月末", "鈴木さんが再来月末までに提出します") == []
    assert reasons_for("来月", "鈴木さんが再来月に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来月", "鈴木さんが再来月に提出します") == []
    assert reasons_for("再来週末", "鈴木さんが再来週に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("再来週末", "鈴木さんが再来週末に提出します") == []


def test_two_digit_year_slash_date_is_matched_as_a_full_date() -> None:
    """2 桁の年の「26/11/20」も年まで 1 つの表現。quote の「26/11/21」は deadline の「26/11/20」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000012"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 日が違えば通さない。同じ日付なら通る。年の無い月日は年の付いた quote では裏付けない
    assert reasons_for("26/11/20", "鈴木さんが26/11/21までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("26/11/20", "鈴木さんが26/11/20までに提出します") == []
    assert reasons_for("11/20", "鈴木さんが26/11/20までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_slash_date_with_trailing_year_is_matched_as_a_full_date() -> None:
    """年が後ろの「11/20/2026」も年まで 1 つの表現。「11/20/20」で切れて quote の「11/20/2027」が裏付けることはない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000013"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 年が違えば通さない。同じ日付なら通る。年の無い月日も従来どおり通る
    assert reasons_for("11/20/2026", "鈴木さんが11/20/2027までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/20/2026", "鈴木さんが11/20/2026までに提出します") == []
    assert reasons_for("2026/11/20", "鈴木さんが2027/11/20までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/11/20", "鈴木さんが2026/11/20までに提出します") == []
    assert reasons_for("11/20", "鈴木さんが11/20までに提出します") == []
    # 時刻が付いても年で止まる（年と時刻の間の空白は _hint_text が残す）
    assert reasons_for("11/20/2026 5pm", "鈴木さんが11/20/2027 5pmまでに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11/20/2026 17時", "鈴木さんが11/20/2026 17時までに提出します") == []
    assert reasons_for("26/11/20 5pm", "鈴木さんが26/11/20 5pmまでに提出します") == []
    assert reasons_for("26/11/20 17:00", "鈴木さんが26/11/20 17:30までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_slash_date_keeps_the_separator_before_a_time() -> None:
    """日付と時刻の区切りを落とさない。「2026/12/1 7pm」の日と時刻の数字がつながって 17 日にならず、quote の「2026/12/17」は裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000015"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 別の日（17 日）・同じ日の別の時刻は通さない。同じ日付と時刻なら通る
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/17までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1 8pmまでに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1 7pmまでに提出します") == []
    # 年の無い日付と 24 時間制も同じ（「12/1 17:00」が「12/11」と「7:00」にならない）
    assert reasons_for("12/1 17:00", "鈴木さんが12/11 7:00までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("12/1 17:00", "鈴木さんが12/1 17:00までに提出します") == []
    assert reasons_for("1/2 19:00", "鈴木さんが1/21 9:00までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 区切りの書き方（空白・読点・「の」）は問わない
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1、7pmまでに提出します") == []
    assert reasons_for("2026/12/1 7pm", "鈴木さんが2026/12/1の7pmまでに提出します") == []


def test_date_followed_by_weekday_is_one_hint() -> None:
    """日付と曜日（「11月20日金曜」）は 1 つの表現。quote の別の句の日付と曜日を寄せ集めても裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000014"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ日付と曜日なら通る（「の」「曜日」の違いは問わない）。曜日が違う・別の句の寄せ集めは通さない
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日金曜日までに提出します") == []
    assert reasons_for("11月20日の金曜", "鈴木さんが11月20日金曜までに提出します") == []
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日木曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日金曜", "鈴木さんが11月20日に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 曜日の付いた quote は曜日の無い deadline を裏付けない（時刻・年の付いた quote と同じ扱い）
    assert reasons_for("11月20日", "鈴木さんが11月20日金曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_relative_month_day_followed_by_weekday_is_one_hint() -> None:
    """相対の月と日と曜日（「来月20日金曜」）も 1 つの表現。曜日が同じなら通り、違う曜日・別の句の寄せ集めは通さない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "c3c3c3c3-1212-4000-8000-000000000016"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "提出", "assignee": "鈴木", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 同じ曜日なら「の」「曜日」・時刻の有無を問わず通る
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日金曜日までに提出します") == []
    assert reasons_for("来月の20日の金曜", "鈴木さんが来月20日金曜までに提出します") == []
    assert reasons_for("来月20日金曜午後5時", "鈴木さんが来月20日金曜の午後5時までに提出します") == []
    # 曜日が違う・別の句の日と曜日の寄せ集めは通さない
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日木曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("来月20日金曜", "鈴木さんが来月20日に確認し、金曜に提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 曜日の付いた quote は曜日の無い deadline を裏付けない
    assert reasons_for("来月20日", "鈴木さんが来月20日金曜までに提出します") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_next_or_this_weekday_keeps_the_week_qualifier() -> None:
    """「next friday」「this friday」は 1 つの表現。quote の「this friday」は deadline の「next friday」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "d4d4d4d4-1313-4000-8000-000000000013"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 週の修飾が違えば通さない。同じなら区切り・大文字小文字が違っても通る
    assert reasons_for("next friday", "Suzuki will submit it this Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("this friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Next Friday", "Suzuki will submit it next friday.") == []
    # 修飾の無い曜日も、修飾付きの quote では裏付けない（どの週の金曜かを deadline から言えない）
    assert reasons_for("friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


def test_last_weekday_keeps_the_prior_week_qualifier() -> None:
    """「last friday」（前の週の金曜）も 1 つの表現。quote の「friday」「next friday」は裏付けず、同じ「last friday」なら通る（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "d4d4d4d4-1313-4000-8000-000000000015"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 修飾の無い・別の修飾の曜日では通さない。同じ「last friday」（時刻付きも）なら通る
    assert reasons_for("last friday", "Suzuki will submit it on Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("last friday", "Suzuki will submit it next Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Last Friday", "Suzuki submitted it last friday.") == []
    assert reasons_for("last friday 5pm", "Suzuki submitted it last Friday at 5pm") == []
    # 修飾の無い曜日も、「last」の付いた quote では裏付けない
    assert reasons_for("friday", "Suzuki submitted it last Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 組にならない「friday last week」は、曜日だけに縮めず句として求める
    assert reasons_for("friday last week", "Suzuki will submit it on Friday") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("friday last week", "Suzuki submitted it friday last week") == []


def test_english_time_must_match_the_quote() -> None:
    """英語の時刻（「5pm」「9 am」「5:30pm」）も日付・曜日と 1 つの表現。quote の「next Friday 9am」は deadline の「next Friday 5pm」を裏付けない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "e5e5e5e5-1414-4000-8000-000000000014"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 曜日が同じでも時刻が違えば通さない
    assert reasons_for("next Friday 5pm", "Suzuki will submit next Friday 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("tomorrow 5pm", "Suzuki will submit tomorrow 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 別の句の曜日と時刻を寄せ集めて通さない
    assert reasons_for("next Friday 5pm", "Suzuki submits next Friday 9am and reviews Monday 5pm") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日付に付いた英語の時刻も同じ。「5:30」を日本語の時刻として切り出して am / pm を落とさない
    assert reasons_for("11/20 5pm", "鈴木さんが11/20 9amまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("11月20日 5:30pm", "鈴木さんが11月20日5:30amまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm", "Suzuki will submit it at 9am") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 日付・曜日に付いた時刻は、時刻だけの deadline を裏付けない（時刻の無い日付と同じ扱い）
    assert reasons_for("5pm", "鈴木さんが11/20 5pmまでに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("5pm", "鈴木さんが金曜日の 5pm までに提出") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 別の句の時刻だけの表現は、日付に付いた時刻があっても数える
    assert reasons_for("5pm", "鈴木さんが11/20 9am、確認は5pmまで") == []
    # 同じなら、空白・大文字小文字・「at」の有無が違っても通る
    assert reasons_for("next Friday 5pm", "Suzuki will submit it next friday at 5 PM.") == []
    assert reasons_for("11/20 5pm", "鈴木さんが11/20 5pmまでに提出") == []
    assert reasons_for("11月20日 5:30pm", "鈴木さんが11月20日5:30pmまでに提出") == []
    assert reasons_for("5pm", "Suzuki will submit it by 5 pm") == []
    # 24 時間制の時刻も英語の曜日と 1 つの表現。同じ曜日と時刻なら通り、時刻が違えば通らず、別の句の曜日と時刻を寄せ集めても通らない
    assert reasons_for("Friday 17:00", "Suzuki will submit it Friday 17:00") == []
    assert reasons_for("next Friday 17:00", "Suzuki will submit it next friday at 17:00.") == []
    assert reasons_for("Friday 17:00", "Suzuki will submit it Friday 9:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Friday 17:00", "Suzuki submits Friday 9:00 and reviews Monday 17:00") == ["DEADLINE_NOT_IN_TRANSCRIPT"]


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 曜日・時刻が同じでも、月名の日付・序数の日・月が違えば通さない
    ("Friday, November 20", "Suzuki will submit it by Friday, November 27", False),
    ("Monday, Nov 2", "Suzuki will submit it by Monday, Nov 20", False),
    ("November 20 5pm", "Suzuki will submit it on November 21 at 5pm", False),
    ("Friday, 20 November", "Suzuki will submit it by Friday, 27 November", False),
    ("Friday the 20th", "Suzuki will submit it on Friday the 27th", False),
    ("Friday in November", "Suzuki will submit it on a Friday in December", False),
    ("Friday, November 20, 2026", "Suzuki will submit it by Friday, November 20, 2027", False),
    ("来週金曜(20日)", "鈴木さんが来週金曜（27日）までに提出", False),
    # 別の句の曜日と日付を寄せ集めない
    ("Friday, November 20", "Suzuki reviews it Friday, November 27 and submits it Monday, November 20", False),
    # 同じ日付なら、区切り・月名の略記・序数・「at」の違いを問わない
    ("Friday, November 20", "Suzuki will submit it by Friday, November 20.", True),
    ("Friday, November 20", "Suzuki will submit it by Friday, November 20th", True),
    ("Friday, Nov. 20", "Suzuki will submit it by friday november 20, 2026", True),
    ("November 20, 5pm", "Suzuki will submit it on November 20 at 5pm", True),
    ("Friday, 20 November 2026", "Suzuki will submit it by Friday, 20 November 2026", True),
    ("Friday the 20th", "Suzuki will submit it on Friday the 20th", True),
    ("来週金曜(20日)", "鈴木さんが来週金曜（20日）までに提出", True),
])
def test_shared_weekday_does_not_hide_a_different_calendar_date(deadline: str, quote: str, supported: bool) -> None:
    """期限の表現として切り出せない日付（月名・序数・曜日の後の日）が残る deadline は、その日付も quote に求める（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の曜日と日付を寄せ集めない
    ("Friday 11/20", "Suzuki reviews it on Friday, and the draft is due 11/20", False),
    ("Friday, 11/20", "Suzuki reviews it Friday and ships by 11/20", False),
    ("Friday 11/20", "Suzuki ships it Monday 11/20 and reviews it Friday 11/27", False),
    ("Friday 11/20", "Monday 11/20, Friday 11/27", False),
    ("Friday 11/20 5pm", "Suzuki submits it 11/20 5pm and reviews it Friday", False),
    ("Friday 5pm 11/20", "Suzuki reviews it Friday 5pm and ships it 11/20", False),
    ("next Friday 2026-11-20", "Suzuki reviews it next Friday; 2026-11-20 is the deadline", False),
    ("Friday - 11/20", "Suzuki reviews it Friday and ships it 11/20", False),
    ("Friday 11/20", "Suzuki reviews it Friday. 11/20 is the ship date", False),
    ("tomorrow 11/20", "Suzuki reviews it tomorrow and ships it 11/20", False),
    ("11/20 Friday", "11/20に確認し、Fridayに提出", False),
    ("Friday 11月20日", "Fridayに確認し、11月20日に提出", False),
    ("金曜11/20", "金曜に確認し、11/20に提出", False),
    ("明日(11/20)", "明日確認し、11/20に提出", False),
    # 同じ組なら、区切り・括弧・語順・前置詞の違いを問わない
    ("Friday 11/20", "Suzuki will submit it by Friday 11/20", True),
    ("Friday 11/20", "Suzuki will submit it by Friday, 11/20.", True),
    ("by Friday, 11/20", "Suzuki will submit it on Friday (11/20)", True),
    ("Friday 11/20", "Suzuki will submit it by 11/20 Friday", True),
    ("11/20 (Friday)", "Suzuki will submit it by Friday 11/20", True),
    ("Friday 11/20 5pm", "Suzuki will submit it Friday 11/20 at 5pm", True),
    ("next Friday 2026-11-20", "Suzuki will submit it next Friday, 2026-11-20", True),
    ("Friday 11/27", "Monday 11/20, Friday 11/27", True),
    ("Friday 11/20", "The review is 11/19, Friday 11/20 is the deadline", True),
    ("Friday 11/27", "11/20 (Monday), 11/27 (Friday)", True),
    ("Friday 11/20", "Suzuki will submit it by 11/20, Friday", True),
    ("11/19 Friday", "The review is 11/19, Friday 11/20 is the deadline", False),
    ("11/19 (金曜)", "11/19、金曜日11/20に提出", False),
    ("11/20金曜", "鈴木さんが11/20、金曜までに提出", True),
    # 読点の後ろの日付に自分の曜日が付いていれば、前の曜日とは組にしない
    ("11/23 (Monday)", "Suzuki reviews it Friday, 11/23 (Monday) is the deadline", True),
    ("Friday 11/23", "Suzuki reviews it Friday, 11/23 (Monday) is the deadline", False),
    ("11/23月曜", "確認は金曜、11/23月曜が期限", True),
    ("金曜11/23", "確認は金曜、11/23(月曜)が期限", False),
    ("金曜(11/20)", "鈴木さんが金曜日、11/20までに提出", True),
    ("金曜11/20", "鈴木さんが金曜の11/20までに提出", True),
    # 組の片方だけの期限は、組の付いた quote で裏付けられる
    ("Friday", "Suzuki will submit it by Friday 11/20", True),
    ("11/20", "Suzuki will submit it by Friday 11/20", True),
])
def test_weekday_and_numeric_date_must_be_paired_in_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """曜日・相対の日と月日の日付を並べた deadline は、quote でもその 2 つが並んでいることを求める（段 5）。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 時刻・日付が同じでも、略記の曜日が違う・quote に無いなら通さない
    ("Fri. 5pm", "Suzuki will submit it Mon. 5pm", False),
    ("Fri 5pm", "Suzuki will submit it by 5pm", False),
    ("Thurs. 17:00", "Suzuki will submit it Tues. 17:00", False),
    ("Fri. 11/20", "Suzuki will submit it by Mon. 11/20", False),
    ("Weds. 5pm", "Suzuki will submit it Mon. 5pm", False),
    ("next Fri 5pm", "Suzuki will submit it this Fri 5pm", False),
    # 別の句の曜日と時刻を寄せ集めない
    ("Fri. 5pm", "Suzuki reviews it Fri. 9am and submits it Mon. 5pm", False),
    # 同じ書き方なら、「.」の有無・大文字小文字・「at」を問わない
    ("Fri. 5pm", "Suzuki will submit it by Fri. 5pm", True),
    ("Fri. 5pm", "Suzuki will submit it fri at 5 p.m.", True),
    ("Fri. 11/20", "Suzuki will submit it by Fri, 11/20.", True),
    ("Weds. 5pm", "Suzuki will submit it by Weds. 5pm", True),
    # 語の一部の並び（「monthly」の「mon」）は曜日ではない
    ("5pm monthly sync", "Suzuki will submit it at the monthly sync, 5pm", True),
])
def test_abbreviated_weekday_must_match_the_quote(deadline: str, quote: str, supported: bool) -> None:
    """期限の表現として切り出せない略記の曜日（「Fri.」）が残る deadline は、曜日も quote に求める（段 5）。時刻だけで比べると別の曜日が通る。"""
    assert _deadline_supported(deadline, quote) is supported


@pytest.mark.parametrize(("deadline", "quote", "supported"), [
    # 別の句の日付と時刻を寄せ集めない
    ("11/20 at 5pm", "Suzuki reviews it 11/20 and calls at 5pm", False),
    ("11/20 at 17:00", "鈴木さんが11/20に確認し、17:00に提出", False),
    ("11/20 at 5pm", "Suzuki submits it 11/20 at 9am, then calls at 5pm", False),
    ("2026-12-01 at 5pm", "Suzuki submits it 2026-12-01 at 9am, reviews it 5pm", False),
    # 日付に付いた時刻は、時刻だけの期限を裏付けない（「at」の無い形と同じ）
    ("5pm", "Suzuki will submit it by 11/20 at 5pm", False),
    ("17:00", "Suzuki will submit it by 11/20 at 17:00", False),
    # 「at」を落とすとき、日と時刻の数字をつなげない
    ("12/1 at 17:00", "Suzuki will submit it by 12/11 at 7:00", False),
    ("2026/12/1 at 7pm", "Suzuki will submit it by 2026/12/17", False),
    # 長い語の中の時刻は切り出さない
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pmish", False),
    # 日付と時刻の組が揃っていれば、「at」の有無を問わない
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pm.", True),
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 5pm", True),
    ("11/20 5pm", "Suzuki will submit it by 11/20 at 5 p.m.", True),
    ("11/20 at 17:00", "Suzuki will submit it by 11/20 at 17:00", True),
    ("2026-12-01 at 5pm", "Suzuki will submit it by 2026-12-01 at 5pm", True),
    ("11月20日 at 5pm", "鈴木さんが11月20日 5pmに提出", True),
    ("金曜 at 17:00", "鈴木さんが金曜 at 17:00に提出", True),
    ("11/20 at 午後5時", "鈴木さんが11/20 at 午後5時に提出", True),
    # 時刻の後ろに英語の語が続いても、時刻は語の境目で終わる
    ("11/20 at 5pm", "Suzuki will submit it by 11/20 at 5pm sharp", True),
    ("11/20 5pm", "Suzuki will submit it by 11/20 5 p.m. and call", True),
])
def test_numeric_date_and_time_joined_by_at_are_one_expression(deadline: str, quote: str, supported: bool) -> None:
    """「11/20 at 5pm」も「11/20 5pm」と同じ 1 つの表現（段 5）。別々に切り出すと、別の句の日付と時刻で通り、時刻だけの期限も裏付ける。"""
    assert _deadline_supported(deadline, quote) is supported


def test_english_deadline_hints_need_word_boundaries_in_the_quote() -> None:
    """英語の期限の表現は、quote の中で語として現れるときだけ数える。正規化で空白が落ちて別の語にまたがった並びは数えない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "b2b2b2b2-1111-4000-8000-000000000011"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": "Suzuki", "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 語をまたいだ・語の一部の並びは通さない
    assert reasons_for("Monday", "Suzuki will ask Simon day by day") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("EOW", "Suzuki heard the cat meow") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("EOD", "Suzuki will bring the deodorant") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("Friday", "Suzuki works on Fridays") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 語として現れれば、区切り・大文字小文字・日本語に挟まれていても通る
    assert reasons_for("Monday", "Suzuki will submit it on Monday.") == []
    assert reasons_for("EOD", "Suzuki submits by EOD, then reviews") == []
    assert reasons_for("friday next week", "Suzuki submits it Friday, next week") == []
    assert reasons_for("tomorrow", "鈴木さんはtomorrowに提出") == []


@pytest.mark.parametrize(("assignee", "quote", "supported"), [
    # ラテン文字の名前は、別の語の途中・語をまたいだ並びでは通さない
    ("Ken", "We need a new token by Friday", False),
    ("Al", "Submit the final report", False),
    ("Ina", "Put it in a box", False),
    ("Mary Ann", "Rosemary announced the plan", False),
    ("Jos", "José will submit it", False),
    ("Lena", "Élena will submit it", False),
    # 句読点・所有格・大文字・日本語との境目では通る
    ("Ken", "Token rotation: Ken will do it", True),
    ("ken", "Ken's team will submit it", True),
    ("Mary Ann", "Mary Ann, please submit it", True),
    ("Dr. Smith", "Dr. Smith will submit it", True),
    ("Dr. Smith", "Dr Smith will submit it", True),
    ("José", "José will submit it", True),
    ("Suzuki", "Suzukiさんが提出します", True),
    ("鈴木Ken", "鈴木 Kenさんが提出します", True),
    # 日本語は語の境目を決められないので、部分文字列で比べる。姓と名の間の空白・中黒は問わない
    ("田中", "田中さんが提出します", True),
    ("田中 太郎", "担当は田中太郎です", True),
    ("田中太郎", "担当は田中 太郎です", True),
    ("ジョン・スミス", "ジョンスミスさんが提出します", True),
    ("佐藤", "田中さんが提出します", False),
    # 記号だけの担当者は名前ではない
    ("…", "田中さんが提出します", False),
])
def test_assignee_must_appear_as_a_name_in_the_quote(assignee: str, quote: str, supported: bool) -> None:
    """担当者は quote に名前として現れることを求める（段 4）。normalize は空白を落とすので、その形で比べると「Ken」が「token」に当たる。"""
    # Arrange
    sid = "edededed-9999-4000-8000-000000000008"
    evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
    item = {"task": quote, "assignee": assignee, "deadline": None, "sourceSegmentIds": [sid[:8]], **evidence}
    # Act
    accepted, rejected, _ = validate(_draft(actionItems=[item]), SegmentIndex({sid: quote}))
    # Assert
    assert [a.assignee for a in accepted.actionItems] == ([assignee] if supported else [])
    assert [r.reasons for r in rejected] == ([] if supported else [["ASSIGNEE_NOT_IN_TRANSCRIPT"]])


def test_deadline_without_hints_matches_only_a_whole_phrase() -> None:
    """期限の表現を含まない deadline は句全体で比べる。「next week」は「next weekend」の先頭に当たっても通さない（段 5）。"""
    def reasons_for(deadline: str, quote: str) -> list[str]:
        sid = "efefefef-9999-4000-8000-000000000009"
        index = SegmentIndex({sid: quote})
        evidence = {"quote": quote, "evidenceSpan": {"segmentId": sid[:8], "start": 0, "end": len(quote)}}
        item = {"task": "submit", "assignee": None, "deadline": deadline, "sourceSegmentIds": [sid[:8]], **evidence}
        _, rejected, _ = validate(_draft(actionItems=[item]), index)
        return [reason for r in rejected for reason in r.reasons if reason == "DEADLINE_NOT_IN_TRANSCRIPT"]
    # Act / Assert: 長い句の先頭・途中では通さない
    assert reasons_for("next week", "Suzuki will submit it next weekend") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    assert reasons_for("end of month", "Suzuki will submit it by the end of monthly review") == ["DEADLINE_NOT_IN_TRANSCRIPT"]
    # 句読点・文頭・大文字・日本語との境目では通る
    assert reasons_for("next week", "Suzuki will submit it by next week.") == []
    assert reasons_for("next week", "Next week, Suzuki will submit it") == []
    assert reasons_for("next week", "鈴木さんがnext weekにsubmitします") == []
    # 日本語は語の境目を決められないので、これまでどおり部分文字列で比べる
    assert reasons_for("次回の定例まで", "鈴木さんが次回の定例までにsubmitします") == []


def test_accepted_evidence_span_stores_the_full_segment_id() -> None:
    """採用した項目の evidenceSpan.segmentId は、sourceSegmentIds と同じ完全 ID で保存する（位置はそのまま。§11.5）。"""
    # Arrange: LLM は短縮 ID で根拠位置を返す
    index = SegmentIndex(SEGS)
    draft = _draft(
        decisions=[{"text": "予算は据え置き", "sourceSegmentIds": [B[:8]], **EV_B}],
        actionItems=[{"task": "仕様書を更新", "assignee": "田中", "deadline": "来週", "sourceSegmentIds": [A[:8]], **EV_A}],
    )
    # Act
    accepted, rejected, _ = validate(draft, index)
    # Assert
    assert rejected == []
    assert [(d.sourceSegmentIds, d.evidenceSpan.segmentId, d.evidenceSpan.start, d.evidenceSpan.end)
            for d in accepted.decisions] == [([B], B, 0, len(QB))]
    assert [(a.sourceSegmentIds, a.evidenceSpan.segmentId, a.evidenceSpan.start, a.evidenceSpan.end)
            for a in accepted.actionItems] == [([A], A, 0, len(QA))]


def test_claim_contradicting_its_quote_passes_as_known_limitation() -> None:
    """段 3a (4) は語彙の重なりで、含意は見ない。quote を否定した claim も通る（既知の制限。基本設計 §12.5）。"""
    # Arrange: QB は「予算は据え置きで決定しました」
    index = SegmentIndex(SEGS)
    draft = _draft(decisions=[{"text": "予算は据え置きで決定しなかった", "sourceSegmentIds": [B[:8]], **EV_B}])
    # Act
    accepted, rejected, _ = validate(draft, index)
    # Assert
    assert [d.text for d in accepted.decisions] == ["予算は据え置きで決定しなかった"] and rejected == []


def test_split_windows_respects_line_boundaries() -> None:
    lines = [f"[00:{i:02d}] [mic] [seg:{i:08x}] 発言{i}" for i in range(20)]
    w = split_windows(lines, max_tokens=120)
    assert len(w) > 1 and sum(len(x) for x in w) == 20
    assert all(estimate_tokens("\n".join(x)) <= 120 or len(x) == 1 for x in w)


@pytest.mark.parametrize(("text", "measured"), [
    ("[12:34] [mic] [seg:3fa9c01b] 予算については前年度比で一割削減という方針が経営会議で承認されました。", 48),
    ("[12:34] [system] [seg:a17be2d4] あ、はい。", 26),
    ("[12:34] [mic] [seg:09bc77fe] The migration is mostly done, but we still need to test the rollback path before Friday.", 38),
], ids=["ja", "ja-short", "en"])
def test_token_estimate_is_not_below_real_tokenizers(text: str, measured: int) -> None:
    """見積もりは、実際のトークン数（Qwen2.5・Qwen3・Llama 3.1・Gemma 2 で数えた最大）を下回らない。下回ると、窓が num_ctx を超える。
    大きく外れてもいけない（窓が増え、要約が遅くなる）。"""
    assert measured <= estimate_tokens(text) <= measured * 2


async def test_japanese_windows_leave_room_for_the_output() -> None:
    """日本語の長い会議でも、どの要求も num_ctx から出力の分を除いた残りに収まる。日本語は 1 文字がおよそ 0.6〜1 トークンなので、
    「3 文字で 1 トークン」と数えると超え、Ollama が入力を黙って切る（切られた発言の決定事項が、エラーにならずに消える）。"""
    # Arrange
    text, _ = _long_transcript(150)
    fake = FakeSummaryProvider([valid_summary_response] * 100)
    # Act
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    # Assert: 日本語 1 文字を 1 トークンと数えても収まる
    assert r.map_windows > 1
    assert max(sum(not c.isascii() for c in q.system + q.user) for q in fake.requests) <= 8192 - 2048


async def test_synthesize_single_window_retries_schema_once() -> None:
    fake = FakeSummaryProvider(["{broken", valid_summary_response])
    text = "[00:00] [mic] [seg:aaaaaaaa] こんにちは"
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    assert r.map_windows == 1 and r.schema_retries == 1
    assert fake.requests[0].temperature == 0.2 and fake.requests[1].temperature == 0.0


async def test_synthesize_schema_failure_twice_raises() -> None:
    fake = FakeSummaryProvider(["{broken", "{still broken"])
    with pytest.raises(SchemaValidationError):
        await synthesize(fake, "fake", "ja", "[00:00] [mic] [seg:aaaaaaaa] x", 8192, 0.6)


async def test_synthesize_map_reduce_for_long_transcript() -> None:
    fake = FakeSummaryProvider([valid_summary_response] * 40)
    lines = [f"[00:{i:02d}] [mic] [seg:{i:08x}] " + "長い発言" * 40 for i in range(30)]
    # 予算 = (8192 − 2048) × 0.6 ≈ 3,686 トークン → 1 行約 180 トークンなので 2 窓以上に分かれる
    r = await synthesize(fake, "fake", "ja", "\n".join(lines), model_ctx_tokens=8192, fill_ratio=0.6)
    assert 1 < r.map_windows < 10
    assert len(fake.requests) == r.map_windows + 1                        # Map × n + Reduce
    assert "区間 1" in fake.requests[-1].user


def _long_transcript(n: int) -> tuple[str, dict[str, str]]:
    segs = {f"{i:08x}-1111-4000-8000-000000000001": f"議題{i}は" + "長い発言" * 40 for i in range(n)}
    return format_for_llm([TranscriptLine(sid, "mic", i * 1000, i * 1000 + 500, body) for i, (sid, body) in enumerate(segs.items())], []), segs


@pytest.mark.parametrize(("summary_chars", "reduces"), [(200, True), (3000, False)], ids=["staged", "pair-does-not-fit"])
async def test_reduce_requests_stay_within_the_context_budget(summary_chars: int, reduces: bool) -> None:
    """区間の要約をまとめる要求も、指示文を含めて予算に収める。超えると Ollama が入力を黙って切り、前の区間の決定事項が消える。
    収まる組ごとに段階を分けてまとめ、どの 2 つも 1 回に入らなければ LLM を通さずにつなぐ。どちらでも根拠は元のまま残る。"""
    # Arrange: 1 回の Reduce に全区間が入らない長さ。2 つ目の組は、区間の要約が 1 つで予算の半分を超える
    text, segs = _long_transcript(150)
    budget = int((8192 - 2048) * 0.6)

    def respond(req: LLMRequest) -> str:
        body = json.loads(valid_summary_response(req))
        return json.dumps({**body, "summary": "要" * summary_chars}, ensure_ascii=False)
    fake = FakeSummaryProvider([respond] * 100)
    # Act
    r = await synthesize(fake, "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    accepted, rejected, unresolved = validate(r.draft, SegmentIndex(segs))
    # Assert
    reduce_requests = fake.requests[r.map_windows:]
    assert (len(reduce_requests) > 1) is reduces
    assert all(estimate_tokens(q.system + q.user) <= budget for q in reduce_requests)
    assert len(accepted.decisions) == len(accepted.actionItems) == r.map_windows and unresolved == []
    assert {x.kind for x in rejected} <= {"topic"}                          # 同じ題の話題の重複だけ（根拠で落ちたものは無い）


def test_reduce_prompt_asks_to_keep_every_piece_of_evidence() -> None:
    prompt = reduce_prompt(["{}"])
    assert all(field in prompt for field in ("sourceSegmentIds", "quote", "evidenceSpan"))


async def test_reduce_response_of_the_helper_keeps_evidence_and_passes_validation() -> None:
    """長い会議のテストが使う Reduce の応答は、区間の要約の根拠を引き継いで検証を通る。空の根拠だと全項目が落ち、長い会議の検証が素通りする。"""
    # Arrange: 本番と同じ行形式で、複数の窓に分かれる長さにする
    segs = {f"{i:08x}-1111-4000-8000-000000000001": f"議題{i}は" + "長い発言" * 40 for i in range(30)}
    text = format_for_llm([TranscriptLine(sid, "mic", i * 1000, i * 1000 + 500, body) for i, (sid, body) in enumerate(segs.items())], [])
    # Act
    r = await synthesize(FakeSummaryProvider([valid_summary_response] * 40), "fake", "ja", text, model_ctx_tokens=8192, fill_ratio=0.6)
    accepted, rejected, unresolved = validate(r.draft, SegmentIndex(segs))
    # Assert: 決定事項と ActionItem は区間ごとに 1 件。同じ題の話題は 1 件に統合する
    assert r.map_windows > 1 and rejected == [] and unresolved == []
    assert len(accepted.decisions) == len(accepted.actionItems) == r.map_windows and len(accepted.topics) == 1
```

## 23.8 SSE と Ollama 停止

```python
# tests/test_sse_and_outage.py
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from minutes_local.api.sse import format_event
from minutes_local.db import repo
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.events import EventBroker
from minutes_local.jobs.retry import InvalidAudioError, ProviderUnreachableError
from minutes_local.jobs.runner import JobRunner
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.stt.fake_provider import FakeSTTProvider
from tests.conftest import create_meeting, finalize, put_chunk, silence_pcm, sine_pcm, valid_summary_response


async def _rest(stream: AsyncIterator[Any]) -> list[Any]:
    """終わるまでの残り。終わらない不具合でテストが止まらないよう、呼び出し側で wait_for を付ける。"""
    return [item async for item in stream]


async def test_event_broker_ends_the_subscription_when_the_queue_overflows() -> None:
    """あふれた購読は終わらせる。古いイベントだけを落として続けると、受け手は欠けたことに気づかない。上限は超えない。"""
    # Arrange: 遅い購読者（slow）と、同じ会議を見ている普通の購読者（other）
    broker = EventBroker(max_queue=2)
    slow, other = broker.attach("m"), broker.attach("m")
    # Act
    for n in (1, 2, 3, 4):
        broker.publish("m", {"type": "job", "n": n})
        assert other.get_nowait() == {"type": "job", "n": n}              # ほかの購読には影響しない
    # Assert: 入っていた分の後に終わりの印が来て、以後のイベントは入らない
    assert slow.qsize() == 2
    assert slow.get_nowait() == {"type": "job", "n": 2} and slow.get_nowait() is None
    assert broker.subscriber_count("m") == 1
    broker.detach("m", slow)                                              # SSE の後始末。2 回目でも構わない
    assert broker.subscriber_count("m") == 1


async def test_event_broker_subscribe_delivers_and_stops_after_overflow() -> None:
    broker = EventBroker(max_queue=2)
    gen = broker.subscribe("m")
    task = asyncio.create_task(gen.__anext__())
    await asyncio.sleep(0)
    broker.publish("m", {"type": "job", "n": 1})
    assert (await asyncio.wait_for(task, 1))["n"] == 1
    for n in (2, 3, 4):
        broker.publish("m", {"type": "job", "n": n})
    assert [ev["n"] for ev in await asyncio.wait_for(_rest(gen), 1)] == [3]   # あふれたら終わる（待ち続けない）
    assert broker.subscriber_count("m") == 0


async def test_sse_stream_closes_when_the_subscriber_falls_behind(ctx: AppContext) -> None:
    """購読があふれたら接続を閉じる。開いたままだと、画面はつなぎ直さず（open が来ず）、落ちたイベントを補完で取り戻せない。"""
    # Arrange: 読み取りの遅い画面
    from types import SimpleNamespace

    from minutes_local.api import sse

    async def is_disconnected() -> bool:
        return False

    ctx.events = EventBroker(max_queue=2)
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=ctx)), is_disconnected=is_disconnected)
    body = (await sse.events("m-1", request)).body_iterator  # type: ignore[arg-type]
    first = asyncio.create_task(body.__anext__())
    await asyncio.sleep(0)
    ctx.events.publish("m-1", {"type": "job", "n": 0})
    await asyncio.wait_for(first, 1)
    # Act: 読まれないうちに上限を超える
    for n in (1, 2, 3):
        ctx.events.publish("m-1", {"type": "job", "n": n})
    rest = await asyncio.wait_for(_rest(body), 1)
    # Assert: ストリームが終わり、購読も残らない
    assert rest == [format_event({"type": "job", "n": 2}).encode()]
    assert ctx.events.subscriber_count("m-1") == 0


async def test_sse_stream_survives_keepalive(ctx: AppContext, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """無通信の keepalive を挟んでも購読が続く。

    wait_for で非同期ジェネレータの __anext__() を待つと、タイムアウトのキャンセルでジェネレータごと終わり、
    最初の keepalive の次の周回で接続が落ちた（15 秒静かな会議は必ず切れた）。
    """
    from types import SimpleNamespace

    from minutes_local.api import sse

    monkeypatch.setattr(sse, "KEEPALIVE_S", 0.02)
    disconnected = False

    async def is_disconnected() -> bool:
        return disconnected

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(ctx=ctx)), is_disconnected=is_disconnected)
    response = await sse.events("m-1", request)  # type: ignore[arg-type]
    body = response.body_iterator
    assert await asyncio.wait_for(body.__anext__(), 1) == b": keepalive\n\n"
    assert await asyncio.wait_for(body.__anext__(), 1) == b": keepalive\n\n"      # 2 回目の周回でも落ちない
    assert ctx.events.subscriber_count("m-1") == 1                                 # 購読は外れていない
    ctx.events.publish("m-1", {"type": "meeting_status", "status": "transcribing"})
    async with asyncio.timeout(5):                                                 # 1 回ごとの上限だけだと、keepalive が続く限り終わらない
        chunk = await asyncio.wait_for(body.__anext__(), 1)
        while chunk == b": keepalive\n\n":
            chunk = await asyncio.wait_for(body.__anext__(), 1)
    assert chunk.startswith(b"event: meeting_status\n")
    disconnected = True
    await asyncio.wait_for(_rest(body), 5)                                         # 切断を見て抜け、購読を外す
    assert ctx.events.subscriber_count("m-1") == 0


def test_format_event() -> None:
    assert format_event({"type": "meeting_status", "status": "completed"}) == 'event: meeting_status\ndata: {"type": "meeting_status", "status": "completed"}\n\n'


async def test_runner_publishes_job_events(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    received: list[dict] = []

    async def collect() -> None:
        async for ev in ctx.events.subscribe("m-1"):
            received.append(ev)
            if ev.get("type") == "summary_version":
                break

    t = asyncio.create_task(collect())
    await asyncio.sleep(0)
    await runner.run_until_idle()
    await asyncio.wait_for(t, 5)
    types = [e["type"] for e in received]
    assert "job" in types and "transcript_version" in types and types[-1] == "summary_version"


@pytest.mark.parametrize("silent", [False, True])
async def test_created_merge_job_is_published_while_pending(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            monkeypatch: pytest.MonkeyPatch, silent: bool) -> None:
    """transcribe の完了（silent=False）・vad の完了（silent=True）で作った merge は、lease される前（pending）にも流す（§13）。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, silence_pcm(30) if silent else sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    published: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    await runner.run_until_idle()
    # Assert: 作った時点の pending から流れる（流さないと、lease されるまで UI は待ちの merge を知らない）
    merges = [e["job"]["status"] for e in published if e.get("type") == "job" and e["job"]["job_type"] == "merge_transcript"]
    assert merges[0] == "pending" and "completed" in merges


async def test_created_summary_job_is_published_while_pending(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """merge が作った要約ジョブも、lease される前（pending）に流す。流すのは merge のコミットの後（§13）。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    published: list[tuple[str, str]] = []

    def record(_meeting_id: str, event: dict) -> None:  # type: ignore[type-arg]
        if event["type"] == "transcript_version":
            published.append(("transcript_version", ""))
        elif event["type"] == "job" and event["job"]["job_type"] == "synthesize_minutes":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]) is not None      # コミットした内容だけが見える接続
            published.append(("job", event["job"]["status"]))
    monkeypatch.setattr(ctx.events, "publish", record)
    # Act
    await runner.run_until_idle()
    # Assert
    assert published[:2] == [("transcript_version", ""), ("job", "pending")] and published[-1] == ("job", "completed")


async def _meeting_with_a_failed_chunk(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                       monkeypatch: pytest.MonkeyPatch) -> tuple[str, list[dict]]:  # type: ignore[type-arg]
    """transcribe が 1 件 failed の会議を作り、以後に流れた job を記録する（流した時点でコミット済みの状態と一致すること）。"""
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    stt_provider.fail_first = InvalidAudioError("corrupt")
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        [failed] = [j.id for j in repo.list_jobs(conn, "m-1") if j.status == "failed"]
        conn.execute("UPDATE processing_jobs SET updated_at = 1 WHERE id = ?", (failed,))
    published: list[dict] = []  # type: ignore[type-arg]

    def record(_meeting_id: str, event: dict) -> None:  # type: ignore[type-arg]
        if event["type"] == "job":
            with ctx.db.read() as conn:
                assert repo.get_job(conn, event["job"]["id"]).status == event["job"]["status"]
            published.append(event["job"])
    monkeypatch.setattr(ctx.events, "publish", record)
    return failed, published


async def test_retry_publishes_the_pending_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, stt_provider: FakeSTTProvider,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    """再試行は、ワーカーが拾うのを待たずに pending を流す。流さないと、別の画面は（ほかのジョブが走っている間）failed のまま。"""
    # Arrange
    failed, published = await _meeting_with_a_failed_chunk(client, ctx, runner, stt_provider, monkeypatch)
    # Act
    assert (await client.post(f"/v1/jobs/{failed}/retry")).status_code == 200
    refused = await client.post(f"/v1/jobs/{failed}/retry")
    # Assert: 断った再試行では流さない
    assert refused.status_code == 422
    assert [(j["id"], j["status"]) for j in published] == [(failed, "pending")]


async def test_exclude_failed_publishes_every_changed_job(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                         stt_provider: FakeSTTProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """除外は、cancelled にしたジョブと、それで作った merge を流す。cancelled の updated_at も進める（画面は古い行を捨てる）。"""
    # Arrange
    failed, published = await _meeting_with_a_failed_chunk(client, ctx, runner, stt_provider, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    # Assert
    assert r.json() == {"meetingId": "m-1", "excluded": 1}
    assert [(j["job_type"], j["status"]) for j in published] == [("transcribe_chunk", "cancelled"), ("merge_transcript", "pending")]
    assert published[0]["id"] == failed and published[0]["updated_at"] > 1


async def test_ollama_outage_leaves_transcribed_then_completes(client: httpx.AsyncClient, ctx: AppContext,
                                                             runner: JobRunner, llm_provider: FakeSummaryProvider) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    llm_provider._responses = [ProviderUnreachableError("connection refused")]
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        m = repo.get_meeting(conn, "m-1")
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]
        segs = repo.list_segments(conn, "m-1", merged_version=1)
    assert m.status == "transcribed" and len(segs) == 6                     # transcript は残る（Invariant 2）
    assert job.status == "retrying" and job.error_class == "PROVIDER_UNREACHABLE" and job.attempts == 0
    # Ollama 復帰
    llm_provider._responses = [valid_summary_response]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
```

### 23.8.1 同期誤差サンプルの保存と集計

```python
# tests/test_sync_samples.py
from __future__ import annotations

import base64
import json

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.jobs.context import AppContext
from tests.conftest import create_meeting, put_chunk, sine_pcm


def _meta(seq: int, source: str, drift: float | None, **overrides: object) -> str:
    m: dict[str, object] = {
        "meetingId": "m-1", "source": source, "sequenceNo": seq, "sampleCount": 480000,
        "startOffsetMs": seq * 30000, "endOffsetMs": (seq + 1) * 30000, "durationMs": 30000,
        "wallClockStartEpochMs": 1_700_000_000_000 + seq * 30000, "vadScore": 0.5, "hasVoice": True,
    }
    if drift is not None:
        m["frameClockDriftMs"] = drift
    m.update(overrides)
    return base64.urlsafe_b64encode(json.dumps(m).encode()).decode().rstrip("=")


async def test_drift_samples_are_stored_and_aggregated(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for seq in range(4):
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="mic", meta=_meta(seq, "mic", 0.0))
        await put_chunk(client, "m-1", seq, sine_pcm(30), source="system", meta=_meta(seq, "system", -float(seq)))

    detail = (await client.get("/v1/meetings/m-1")).json()
    # mic と system の差の絶対値は 0・1・2・3。nearest-rank なので、4 件の p95・p99 はどちらも最大の値
    assert detail["syncDriftMs"] == {"p95": 3.0, "p99": 3.0}

    # サーバー再起動後も SQLite から同じ値が出る（メモリ上のキャッシュを持たない）
    with ctx.db.read() as conn:
        again = repo.sync_drift_percentiles(conn, "m-1")
    assert again == detail["syncDriftMs"]


async def test_drift_difference_beyond_float_does_not_break_the_meeting(client: httpx.AsyncClient) -> None:
    """どちらも有限の値でも、差は無限大になりうる。JSON にできず会議の詳細が 500 になるので、集計から除く。"""
    # Arrange: 0 番の組だけ、差が float の範囲を超える
    await create_meeting(client)
    for seq, mic, system in ((0, 1e308, -1e308), (1, 5.0, 3.0)):
        for source, drift in (("mic", mic), ("system", system)):
            assert (await put_chunk(client, "m-1", seq, sine_pcm(30), source=source, meta=_meta(seq, source, drift))).status_code == 201
    # Act
    detail = await client.get("/v1/meetings/m-1")
    # Assert
    assert detail.status_code == 200 and detail.json()["syncDriftMs"] == {"p95": 2.0, "p99": 2.0}


async def test_missing_drift_field_is_ignored_not_rejected(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """Phase 1 クライアントは frameClockDriftMs を送らない。422 にせず行も作らない（§2 の後方互換）。"""
    await create_meeting(client)
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", None))
    assert r.status_code == 201
    r = await put_chunk(client, "m-1", 1, sine_pcm(30), source="mic", meta=_meta(1, "mic", float("nan")))
    assert r.status_code == 201
    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sync_samples WHERE meeting_id='m-1'").fetchone()["n"] == 0
        assert repo.sync_drift_percentiles(conn, "m-1") is None


@pytest.mark.parametrize(("overrides", "samples"), [
    ({"wallClockStartEpochMs": 2**63}, 1),
    ({"wallClockStartEpochMs": 2**63 - 1}, 1),            # 値は収まるが、Chunk の長さを足すと超える
    ({"wallClockStartEpochMs": -(2**64)}, 1),
    ({"frameClockDriftMs": 10**400}, 0),                  # float にできない整数
])
async def test_out_of_range_telemetry_does_not_reject_the_audio(client: httpx.AsyncClient, ctx: AppContext,
                                                                overrides: dict[str, object], samples: int) -> None:
    """計測値が SQLite の INTEGER・float に収まらなくても、録音の保存は止めない（500 で巻き戻すと、同じ Chunk を送り直しても通らない）。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0, **overrides))
    # Assert: 時刻が使えなければ、時刻が無いときと同じく受け取った時刻で記録する
    assert r.status_code == 201
    with ctx.db.read() as conn:
        rows = conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples WHERE meeting_id = 'm-1'").fetchall()
    assert len(rows) == samples and all(abs(row["t"] - now_ms()) < 300_000 for row in rows)


@pytest.mark.parametrize("wall_start", [None, "later", True, 2**63], ids=["null", "text", "bool", "out-of-range"])
async def test_sample_without_a_usable_wall_clock_is_stored_at_the_receipt_time(client: httpx.AsyncClient, ctx: AppContext,
                                                                                wall_start: object) -> None:
    """録音の開始時刻が使えなければ、受け取った時刻をそのまま記録する。Chunk の長さを足すと、受け取った時より後（未来）の時刻になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0, wallClockStartEpochMs=wall_start))
    # Assert: Chunk の登録時刻と同じ値
    assert r.status_code == 201
    with ctx.db.read() as conn:
        sampled_at = conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples WHERE meeting_id = 'm-1'").fetchone()["t"]
        assert sampled_at == repo.get_chunk_by_key(conn, "m-1", "mic", 0).created_at


async def test_valid_wall_clock_is_stored_as_the_end_of_the_chunk(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0))
    with ctx.db.read() as conn:
        assert conn.execute("SELECT sampled_at_epoch_ms AS t FROM sync_samples").fetchone()["t"] == 1_700_000_030_000


async def test_mic_only_meeting_has_no_drift(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.5))
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["syncDriftMs"] is None      # system のサンプルがなければ組を作れない


async def test_resend_does_not_duplicate_samples(client: httpx.AsyncClient, ctx: AppContext) -> None:
    await create_meeting(client)
    for _ in range(2):        # 冪等再送
        await put_chunk(client, "m-1", 0, sine_pcm(30), source="mic", meta=_meta(0, "mic", 1.0))
    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS n FROM sync_samples WHERE meeting_id='m-1'").fetchone()["n"] == 1
```

### 23.8.2 実モデルの経路（デバイス・プールの作り直し・モデルの選び直し・取得）

Fake Provider のテストは、実行デバイスの選定、faster-whisper の呼び出し、プロセスプール、起動後のモデルの選び直し、モデルの取得、Silero の集計、Ollama の HTTP を通らない。ここは実モデルなしで確かめられる範囲を固定する（`faster_whisper` はスタブに差し替え、プールは実プロセスを起こし、Ollama は `127.0.0.1` の実サーバーで応答を返す）。

```python
# tests/test_stt_runtime.py
"""Fake Provider のテストが通らない経路：デバイスの選定、faster-whisper・Silero・Ollama の呼び出し、プールの作り直し、モデルの選び直し、取得。"""
from __future__ import annotations

import asyncio
import json
import os
import stat
import sys
import threading
import types
from collections.abc import AsyncIterator
from contextlib import AbstractContextManager, asynccontextmanager
from pathlib import Path

import httpx
import pytest

from minutes_local.bootstrap import build_context
from minutes_local.config import Settings
from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.hw import detect, tiers
from minutes_local.hw.detect import GpuInfo, Hardware
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.handlers import HANDLERS
from minutes_local.jobs.retry import (InvalidAudioError, JobTimeoutError, ModelMissingError, OOMError, ProviderUnreachableError,
                                      is_oom_message, normalize_exception)
from minutes_local.jobs.runner import LEASE_MS, JobRunner
from minutes_local.jobs.selection import may_overlap, refresh_llm, refresh_stt, select_models
from minutes_local.jobs.sweeper import sweep_once
from minutes_local.llm import ollama_provider
from minutes_local.llm.caveats import caveats_for
from minutes_local.llm.fake_provider import FakeSummaryProvider
from minutes_local.llm.ollama_provider import OllamaProvider
from minutes_local.llm.provider import LLMRequest, LLMResponse
from minutes_local.storage import models_dir
from minutes_local.storage.model_lock import model_files_lock
from minutes_local.stt.executor import PoolExecutor
from minutes_local.stt.fake_provider import FakeSTTProvider, probe_in_worker
from minutes_local.stt.faster_whisper_provider import FasterWhisperProvider
from minutes_local.stt.provider import STTRequest, STTResult
from minutes_local.vad import silero_provider
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import CPU_HW, create_meeting, delete_meeting, finalize, put_chunk, sine_pcm

GIB = 1024 ** 3


# ---- デバイスの選定（基本設計 §7.2） ----

def test_apple_silicon_runs_whisper_on_cpu_int8() -> None:
    # Apple Silicon は区分こそ gpu_large だが、faster-whisper は Metal を使わない。float16 / cuda を渡すとロードで失敗する
    c = tiers.select_stt("gpu_large", {"large-v3"}, 16 * GIB, None, "apple")
    assert c is not None and (c.name, c.device, c.compute_type) == ("large-v3", "cpu", "int8")


def test_cuda_keeps_tier_compute_type_and_small_gpu_uses_the_gpu() -> None:
    large = tiers.select_stt("gpu_large", {"large-v3"}, 16 * GIB, None, "cuda")
    small = tiers.select_stt("gpu_small", {"small"}, 4 * GIB, None, "cuda")
    assert large is not None and (large.device, large.compute_type) == ("cuda", "float16")
    assert small is not None and (small.device, small.compute_type) == ("cuda", "int8")   # int8 でも GPU で動かす


def test_cpu_only_and_forced_model_follow_the_backend() -> None:
    cpu = tiers.select_stt("cpu_only", {"base"}, 8 * GIB, None, None)
    forced = tiers.select_stt("gpu_medium", {"large-v3"}, 8 * GIB, "large-v3", "apple")   # 区分外の強制指定
    assert cpu is not None and (cpu.device, cpu.compute_type) == ("cpu", "int8")
    assert forced is not None and (forced.name, forced.device, forced.compute_type) == ("large-v3", "cpu", "int8")


# ---- LLM の選定と VRAM の予算（基本設計 §5.2・§7.2） ----

@pytest.mark.parametrize(("tier", "available", "expected"), [
    ("cpu_only", ["llama2:13b", "qwen2.5:3b"], "qwen2.5:3b"),                 # 「13b」の中の「3b」に当てない
    ("cpu_only", ["model:11.5b", "qwen2.5:1.5b"], "qwen2.5:1.5b"),
    ("gpu_medium", ["phi3:3.8b", "llama3.1:8b"], "llama3.1:8b"),               # 「3.8b」の中の「8b」
    ("gpu_small", ["gemma2:27b", "mixtral:8x7b", "hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M"], "hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M"),
    ("gpu_small", ["qwen3:30b-a3b", "llama3.2:3b-instruct-q4_K_M"], "llama3.2:3b-instruct-q4_K_M"),
])
def test_llm_size_is_matched_as_a_whole_token(tier: tiers.Tier, available: list[str], expected: str) -> None:
    """区分の候補は、モデル名の大きさの表記の全体で比べる。部分文字列で比べると、大きいモデルを小さい区分に選ぶ。"""
    assert tiers.select_llm(tier, available, None, None) == expected
    assert tiers.select_llm(tier, available, 0, available[0]) == available[0]     # 利用者の指定は大きさ・予算を問わない


@pytest.mark.parametrize(("tier", "available", "budget_gib", "expected"), [
    ("gpu_small", ["qwen2.5:7b", "llama3.2:3b"], 4, "llama3.2:3b"),            # 7B 級の目安は 4.5 GiB。4 GiB の GPU に載らない
    ("gpu_small", ["qwen2.5:7b", "llama3.2:3b"], 5, "qwen2.5:7b"),
    ("gpu_small", ["qwen2.5:7b"], 4, None),                                    # 載らないものしか無ければ選ばない（select_stt と同じ）
    ("cpu_only", ["llama2:13b", "gemma2:2b"], 4, "gemma2:2b"),                 # 区分の候補に無い大きさでも、載らないものを先頭だからと選ばない
    ("cpu_only", ["llama3.1:70b", "gemma2:2b"], 8, "gemma2:2b"),               # 表の最大（13B 級の 8 GiB）を超える大きさ
    ("cpu_only", ["mistral:latest"], 1, "mistral:latest"),                     # 大きさを読めなければ除かない（載らないとは言えない）
    ("gpu_medium", ["llama3.1:8b-instruct-fp16"], 6, None),                    # 目安の表は q4 の値。fp16 は 4 倍で、6 GiB には載らない
    ("gpu_medium", ["llama3.1:8b-instruct-fp16", "llama3.1:8b-instruct-q4_K_M"], 6, "llama3.1:8b-instruct-q4_K_M"),
    ("gpu_medium", ["llama3.1:8b-instruct-q8_0", "llama3.2:3b"], 8, "llama3.2:3b"),   # q8 は 2 倍（10 GiB）
    ("gpu_large", ["llama3.1:8b-instruct-q8_0"], 12, "llama3.1:8b-instruct-q8_0"),
    ("gpu_large", ["llama3.1:70b-instruct-q2_K"], 24, "llama3.1:70b-instruct-q2_K"),  # 表の最大を超える大きさは、従来どおり表の最大とだけ比べる
    ("gpu_large", ["llama3.1:70b-instruct-fp16"], 24, None),
])
def test_automatic_llm_selection_stays_within_the_memory_budget(tier: tiers.Tier, available: list[str], budget_gib: int,
                                                                expected: str | None) -> None:
    """自動選定は、目安が予算（VRAM か、GPU が無ければ物理メモリの半分）を超える LLM を選ばない。"""
    assert tiers.select_llm(tier, available, budget_gib * GIB, None) == expected


@pytest.mark.parametrize(("name", "gib"), [
    ("llama3.1:8b", 5), ("llama3.1:8b-instruct-q4_K_M", 5), ("hf.co/x/Llama-3.1-8B-GGUF:IQ4_XS", 5), ("gemma3:8b-it-qat", 5),
    ("llama3.1:8b-instruct-q2_K", 5),              # q4 より小さくても減らさない（少なく見積もらない）
    ("llama3.1:8b-instruct-q5_K_M", 6.25), ("llama3.1:8b-instruct-q6_K", 7.5), ("hf.co/x/Llama-3.1-8B-GGUF:Q8_0", 10), ("qwen3:8b-int8", 10),
    ("llama3.1:8b-instruct-fp16", 20), ("hf.co/x/Llama-3.1-8B-GGUF:BF16", 20), ("hf.co/x/Llama-3.1-8B-GGUF:F32", 40),
    ("mistral:fp16", None), (None, None),
])
def test_llm_estimate_follows_the_quantization(name: str | None, gib: float | None) -> None:
    """目安メモリの表は q4 の値。名前に量子化の表記があれば、ビット数に合わせて増やす。"""
    assert tiers.estimate_llm_bytes(name) == (None if gib is None else gib * GIB)


_GPUS = ("0, GPU-aaaa1111-0000, NVIDIA GeForce GTX 1050, 2048\n"
         "1, GPU-bbbb2222-0000, NVIDIA GeForce RTX 4090, 24564\n")


@pytest.mark.parametrize(("env", "listed", "expected"), [
    ({"CUDA_VISIBLE_DEVICES": "GPU-bbbb2222-0000"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),
    ({"CUDA_VISIBLE_DEVICES": "GPU-bbbb,GPU-aaaa"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),            # 先頭が論理デバイス 0。前方一致でよい
    ({"CUDA_VISIBLE_DEVICES": "1", "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}, _GPUS, ("NVIDIA GeForce RTX 4090", 24564)),
    ({"CUDA_DEVICE_ORDER": "PCI_BUS_ID"}, _GPUS, ("NVIDIA GeForce GTX 1050", 2048)),
    ({"CUDA_VISIBLE_DEVICES": "1"}, _GPUS, (None, None)),            # 既定の番号は速い順で、nvidia-smi の並び（PCI の順）と対応しない
    ({}, _GPUS, (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "GPU-cccc"}, _GPUS, (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "MIG-aaaa1111-0000"}, _GPUS, (None, None)),          # 分割した一部。1 枚の容量ではない
    ({"CUDA_VISIBLE_DEVICES": "MIG-aaaa1111-0000"}, "0, GPU-aaaa1111-0000, NVIDIA A100, 40960\n", (None, None)),
    ({"CUDA_VISIBLE_DEVICES": "0"}, "0, GPU-aaaa1111-0000, NVIDIA GeForce RTX 3060, 12288\n", ("NVIDIA GeForce RTX 3060", 12288)),   # 1 枚なら迷わない
    ({"CUDA_VISIBLE_DEVICES": "1"}, "0, GPU-a, NVIDIA L4, 23034\n1, GPU-b, NVIDIA L4, 23034\n", ("NVIDIA L4", 23034)),    # どれでも同じ
    ({}, "0, GPU-a, NVIDIA GH200, [N/A]\n", (None, None)),
    ({}, "", (None, None)),
], ids=["uuid", "uuid-prefix", "pci-index", "pci-first", "fastest-first-index", "fastest-first", "unknown-uuid", "mig", "mig-single", "single", "identical",
        "no-memory", "no-rows"])
def test_detected_gpu_is_the_one_cuda_runs_on(monkeypatch: pytest.MonkeyPatch, env: dict[str, str], listed: str, expected: tuple[str | None, int | None]) -> None:
    """VRAM は、推論に使う GPU（CUDA の論理デバイス 0）のもの。nvidia-smi は CUDA_VISIBLE_DEVICES を見ずに全部の GPU を並べるので、先頭の行とは限らない。
    どれか分からなければ、別の GPU の容量を使わずに不明にする。"""
    # Arrange
    for name in ("CUDA_VISIBLE_DEVICES", "CUDA_DEVICE_ORDER"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setitem(sys.modules, "ctranslate2", types.SimpleNamespace(get_cuda_device_count=lambda: 1))
    monkeypatch.setattr(detect.shutil, "which", lambda _name: "/usr/bin/nvidia-smi")

    def smi(args: list[str], **_kwargs: object) -> types.SimpleNamespace:
        fields = args[1].removeprefix("--query-gpu=").split(",")
        all_fields = ["index", "uuid", "name", "memory.total"]
        rows = [dict(zip(all_fields, line.split(", "), strict=True)) for line in listed.splitlines()]
        return types.SimpleNamespace(stdout="".join(", ".join(row[f] for f in fields) + "\n" for row in rows))
    monkeypatch.setattr(detect.subprocess, "run", smi)
    # Act
    gpu = detect._detect_cuda()
    # Assert
    name, mib = expected
    assert gpu is not None and (gpu.name, gpu.vram_bytes) == (name, None if mib is None else mib * 1024 * 1024)


def _cuda(vram_gib: int) -> Hardware:
    return Hardware(gpu=GpuInfo(True, "test-gpu", vram_gib * GIB, "cuda"), cpu_cores=8, total_memory_bytes=32 * GIB, free_disk_bytes=GIB)


async def test_startup_and_refresh_select_the_llm_with_the_same_budget(ctx: AppContext, llm_provider: FakeSummaryProvider) -> None:
    """起動時も起動後の選び直しも、同じ予算で LLM を選ぶ。利用者の指定は予算を問わない。"""
    # Arrange: 4 GiB の GPU（gpu_small の候補は 7B 級・3B 級の順）
    ctx.hardware = _cuda(4)
    available = ["qwen2.5:7b", "llama3.2:3b"]
    llm_provider.models = available
    # Act / Assert
    ctx.models = select_models(ctx.settings, ctx.hardware, available, True)
    assert ctx.models.llm == "llama3.2:3b"
    ctx.models.llm = None
    await refresh_llm(ctx)
    assert ctx.models.llm == "llama3.2:3b"
    ctx.settings = ctx.settings.with_overrides({"llm_model": "qwen2.5:7b"})
    await refresh_llm(ctx)
    assert ctx.models.llm == "qwen2.5:7b"
    assert select_models(ctx.settings, ctx.hardware, available, True).llm == "qwen2.5:7b"


@pytest.mark.parametrize(("vram_gib", "llm", "allowed"), [
    (8, "llama3.1:8b", True),              # 8 - 1（medium）= 7 GiB に 5 GiB
    (8, "llama2:13b", False),              # 8 GiB は載らない
    (8, "gemma2:9b", False),               # 表に無い大きさは、それ以上で最小の表の値（13b の 8 GiB）で見積もる
    (20, "llama3.1:8b-instruct-fp16", False),    # 目安は 20 GiB。q4 の値（5 GiB）で決めると重ねてしまう
    (12, "llama3.1:8b-instruct-q8_0", False),    # 10 GiB。12 - 1.5 × 2 本 = 9 GiB
    (24, "llama3.1:8b-instruct-q8_0", True),
    (24, "gemma2:27b", False),             # 表の最大を超える・大きさを読めないものは見積もれないので重ねない
    (24, "mistral:latest", False),
])
async def test_concurrency_follows_the_selected_llm(ctx: AppContext, llm_provider: FakeSummaryProvider,
                                                    vram_gib: int, llm: str, allowed: bool) -> None:
    """STT と LLM を重ねてよいかは、選んだ LLM の目安で決める。起動時・STT の選び直し・LLM の選び直しのどれでも同じ。"""
    # Arrange: medium（目安 1 GiB）だけを配置した GPU
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "medium")
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    ctx.settings = ctx.settings.with_overrides({"stt_model": "medium"})
    ctx.hardware = _cuda(vram_gib)
    # Act
    ctx.models = select_models(ctx.settings, ctx.hardware, [llm], True)
    at_startup = ctx.models.allow_concurrent_stt_and_llm
    ctx.models.allow_concurrent_stt_and_llm = not allowed
    refresh_stt(ctx)
    after_stt = ctx.models.allow_concurrent_stt_and_llm
    ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = None, not allowed
    llm_provider.models = [llm]
    await refresh_llm(ctx)
    # Assert
    assert ctx.models.stt is not None and ctx.models.stt.name == "medium" and ctx.models.llm == llm
    assert (at_startup, after_stt, ctx.models.allow_concurrent_stt_and_llm) == (allowed, allowed, allowed)


@pytest.mark.parametrize(("vram_gib", "workers", "llm", "allowed"), [
    (12, None, "llama2:13b", False),       # 12 - 3 × 2 本 = 6 GiB に 8 GiB は載らない（1 本分だけ引くと 9 GiB で載ってしまう）
    (12, None, "llama3.1:8b", True),       # 6 GiB に 5 GiB
    (16, None, "llama2:13b", True),
    (12, 1, "llama2:13b", True),           # 1 本なら 9 GiB 残る
    (16, 4, "llama3.1:8b", False),         # 設定で 4 本にした
])
async def test_overlap_counts_every_resident_stt_worker(ctx: AppContext, vram_gib: int, workers: int | None, llm: str, allowed: bool) -> None:
    """ワーカーは 1 本ずつモデルを抱え、ジョブが終わっても手放さない。重ねてよいかは、全部の本数分を引いた残りで決める。"""
    # Arrange: large-v3（目安 3 GiB）を配置した GPU（gpu_large。既定の本数は 2）
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "large-v3")
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"x")
    if workers is not None:
        ctx.settings = ctx.settings.with_overrides({"max_concurrent_stt": workers})
    # Act
    selected = select_models(ctx.settings, _cuda(vram_gib), [llm], True)
    # Assert
    assert selected.stt is not None and (selected.stt.name, selected.max_concurrent_stt) == ("large-v3", workers or 2)
    assert selected.allow_concurrent_stt_and_llm is allowed


@pytest.mark.parametrize(("hardware", "expected_s"), [
    (CPU_HW, 1800.0),
    (_cuda(4), 600.0),
    (Hardware(gpu=GpuInfo(True, "apple-silicon", 8 * GIB, "apple"), cpu_cores=8, total_memory_bytes=16 * GIB, free_disk_bytes=GIB), 600.0),
], ids=["cpu_only", "gpu_small", "apple"])
async def test_llm_read_timeout_follows_the_tier(settings: Settings, monkeypatch: pytest.MonkeyPatch, hardware: Hardware, expected_s: float) -> None:
    """LLM の応答の上限は、GPU の無い区分だけ 1,800 秒（基本設計 §12.2）。600 秒で切ると、CPU で正常に進んでいる要約が時間切れを繰り返す。"""
    # Arrange: 実際の Ollama には問い合わせない
    async def no_models(_self: OllamaProvider) -> list[str]:
        return []
    monkeypatch.setattr(OllamaProvider, "list_models", no_models)
    # Act
    ctx = await build_context(settings, stt_provider=FakeSTTProvider(), vad_provider=FakeVADProvider(), hardware=hardware)
    # Assert: 接続の上限は区分で変えない
    try:
        assert isinstance(ctx.llm, OllamaProvider)
        assert (ctx.llm._timeout.read, ctx.llm._timeout.connect) == (expected_s, 10.0)
    finally:
        ctx.stt.shutdown()
        ctx.db.close()


@pytest.mark.parametrize("forced", models_dir.WHISPER_MODELS)
def test_forced_stt_outside_the_tier_keeps_a_memory_estimate(forced: str) -> None:
    """区分の候補に無いモデルを指定しても、目安を 0 にしない。0 だと、大きい STT を「場所を取らない」とみなして LLM と重ねる。"""
    for tier in ("gpu_large", "gpu_medium", "gpu_small", "cpu_only"):
        chosen = tiers.select_stt(tier, {forced}, 0, forced, "cuda")
        assert chosen is not None and chosen.name == forced and chosen.estimated_memory_bytes > 0


def test_forced_large_stt_is_not_overlapped_beyond_the_vram_budget() -> None:
    # Arrange: 7 GiB（gpu_medium）に large-v3（3 GiB）を指定すると、8B 級（5 GiB）は載らない
    hw = _cuda(7)
    stt = tiers.select_stt("gpu_medium", {"large-v3"}, None, "large-v3", "cuda")
    # Act / Assert: 8 GiB なら載る
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", hw, stt, 5 * GIB, 1) is False
    assert tiers.allow_concurrent_stt_and_llm("gpu_medium", _cuda(8), stt, 5 * GIB, 1) is True


@pytest.mark.parametrize(("llm", "small", "medium"), [
    ("qwen2.5:3b", True, False), ("qwen2.5:1.5b-instruct-q4_K_M", True, False),
    ("llama3.1:8b-instruct-q4_0", False, True), ("hf.co/x/Qwen2.5-7B-Instruct-GGUF:Q4_K_M", False, True),
    ("llama2:13b", False, False), ("gemma2:27b", False, False), ("model:11.5b", False, False),   # 「13b」の中の「3b」、「27b」の中の「7b」
    ("phi3:3.8b", False, False), ("mixtral:8x7b", False, False), ("qwen3:30b-a3b", False, False),
])
def test_llm_caveats_match_the_size_as_a_whole_token(llm: str, small: bool, medium: bool) -> None:
    """注意書きも、モデル名の大きさの表記の全体で選ぶ（選定の llm_size_b と同じ）。"""
    text = "\n".join(caveats_for(None, llm))
    assert ("除外率が高く" in text, "区間をまたぐ" in text) == (small, medium)


# ---- Silero VAD の集計（基本設計 §13.1） ----

@pytest.mark.parametrize(("runs", "voiced"), [
    ([7], 0),             # 224ms。min_speech_ms（250ms）に届かない
    ([8], 8),             # 256ms。届いた区間は、届くまでの窓も数える
    ([16], 16),           # 512ms。min_voiced_ms（500ms）以上の発話を無音にしない
    ([7, 9, 3], 9),       # 区間ごとに判定する
])
def test_voiced_windows_count_whole_runs(runs: list[int], voiced: int) -> None:
    # Arrange: しきい値以上の窓の並び（runs の長さ）を、しきい値未満の窓で区切る
    probs = [0.1]
    for n in runs:
        probs += [0.9] * n + [0.1]
    # Act / Assert: 512 サンプル = 32ms の窓
    assert silero_provider.voiced_windows(probs, 0.5, 250) == voiced


@pytest.mark.parametrize(("full", "last_samples", "voiced_ms"), [
    (15, 320, 500.0),     # ちょうど 500ms の発話。最後の 20ms を捨てると 480ms になり、min_voiced_ms（500ms）に届かない
    (7, 416, 250.0),      # 224 + 26ms = 250ms。min_speech_ms に届く
    (7, 256, 0.0),        # 224 + 16ms = 240ms。窓の数（8）では 256ms とみなしてしまう
    (0, 100, 0.0),
])
def test_last_partial_window_counts_only_its_audio(full: int, last_samples: int, voiced_ms: float) -> None:
    """最後の短い窓は、0 で埋めた分を除いた音声の長さだけ数える（基本設計 §13.1）。"""
    # Arrange
    probs = [0.9] * (full + 1)
    # Act
    voiced = silero_provider.voiced_windows(probs, 0.5, 250, last=last_samples / silero_provider.WINDOW)
    # Assert
    assert voiced * silero_provider.WINDOW_MS == voiced_ms


@pytest.mark.parametrize(("samples", "frames", "has_voice", "ratio"), [
    (8000, 16, True, 1.0),                  # 500ms の発話。15.625 窓
    (7999, 16, False, 1.0),                 # 500ms に 1 サンプル足りない。埋めた分を数えると 512ms になる
    (8192, 16, True, 1.0),                  # 割り切れる長さでは、空の窓を足さない
    (100, 1, False, 0.0),
    (0, 0, False, 0.0),
])
def test_silero_reads_the_last_partial_window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, samples: int, frames: int,
                                              has_voice: bool, ratio: float) -> None:
    """窓に満たない最後の音声も、0 で埋めてモデルに渡す（捨てない）。長さの判定には埋めた分を含めない。"""
    np = pytest.importorskip("numpy")   # numpy は extras（stt / cuda）。無い環境では上の集計のテストだけを走らせる
    # Arrange: どの窓も音声と答えるモデル
    seen: list[object] = []

    class Session:
        def __init__(self, *_args: object, **_kwargs: object) -> None: ...

        def run(self, _outputs: object, inputs: dict[str, object]) -> tuple[object, object]:
            seen.append(inputs["input"])
            return np.array([[0.9]], dtype=np.float32), inputs["state"]
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(SessionOptions=types.SimpleNamespace, InferenceSession=Session))
    provider = silero_provider.SileroVADProvider(tmp_path / "silero_vad.onnx")
    # Act
    result = provider.detect(b"\x00\x40" * samples)
    # Assert: モデルが受け取る形は、どの窓でも（文脈 + 窓）の固定長
    assert (len(seen), result.has_voice, result.voiced_ratio) == (frames, has_voice, ratio)
    assert all(x.shape == (1, silero_provider.CONTEXT + silero_provider.WINDOW) for x in seen)  # type: ignore[attr-defined]


# ---- Ollama の呼び出し（127.0.0.1 の実サーバー） ----

@asynccontextmanager
async def _http_server(status: str, body: bytes) -> AsyncIterator[tuple[str, list[bytes]]]:
    """決まった応答を返す HTTP サーバー。(URL, 受けた要求の一覧) を渡す。"""
    received: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        length = next((int(line.split(b":")[1]) for line in head.split(b"\r\n") if line.lower().startswith(b"content-length:")), 0)
        received.append(head + await reader.readexactly(length))
        writer.write(f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    async with server:
        yield f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}", received


_LLM_REQUEST = LLMRequest(model="m", system="s", user="[00:00] [mic] [seg:aaaaaaaa] 会議の発言", json_schema={}, temperature=0.2, num_ctx=1024)


async def test_ollama_requests_do_not_go_through_a_configured_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    """プロキシの環境変数があっても、Ollama へは直接つなぐ。httpx の既定（trust_env）では、transcript を載せた要求がプロキシへ届く。"""
    # Arrange: プロキシの除外（NO_PROXY）は設定していない
    chat = json.dumps({"message": {"content": "{}"}, "models": [{"name": "llama3.1:8b"}]}).encode()
    async with _http_server("200 OK", chat) as (ollama, to_ollama), _http_server("502 Bad Gateway", b"") as (proxy, to_proxy):
        for name in ("http_proxy", "https_proxy", "all_proxy"):
            monkeypatch.setenv(name, proxy)
            monkeypatch.setenv(name.upper(), proxy)
        for name in ("no_proxy", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
        provider = OllamaProvider(ollama, 2.0, 2.0)
        # Act
        models = await provider.list_models()
        response = await provider.generate(_LLM_REQUEST)
    # Assert
    assert to_proxy == []
    assert models == ["llama3.1:8b"] and response.content == "{}" and len(to_ollama) == 2


@pytest.mark.parametrize(("body", "expected"), [
    (b'{"models": []}', []),                                                # 届くがモデルが無い
    (b'{"models": [{"name": "llama3.1:8b"}, {"size": 1}]}', ["llama3.1:8b"]),
    (b'{"models": {"name": "llama3.1:8b"}}', None),                         # 一覧の形でない。[] にすると「モデルが無い」になる
    (b'{"models": "llama3.1:8b"}', None), (b'{"models": null}', None), (b"{}", None), (b"[]", None), (b"not json", None),
])
async def test_ollama_malformed_inventory_is_not_an_empty_one(body: bytes, expected: list[str] | None) -> None:
    """一覧の形が違う応答は「届かない」（None）にする。空の一覧として扱うと、モデルが無い（MODEL_MISSING）と案内し、利用者は入れ直しても直らない。"""
    async with _http_server("200 OK", body) as (url, _received):
        assert await OllamaProvider(url, 2.0, 2.0).list_models() == expected


@pytest.mark.parametrize("body", [b'{"message": null}', b'{"message": "text"}', b"null", b"[]", b"{}", b"not json"])
async def test_ollama_malformed_response_is_unreachable(body: bytes) -> None:
    """形の違う応答は、欠けた項目と同じく「届かない」として待つ（回数を使わない）。TypeError のまま上げると INTERNAL として回数切れになる。"""
    async with _http_server("200 OK", body) as (url, _received):
        with pytest.raises(ProviderUnreachableError, match="malformed response"):
            await OllamaProvider(url, 2.0, 2.0).generate(_LLM_REQUEST)


@pytest.mark.parametrize("body", [b"[" * 200_000 + b"]" * 200_000, b'{"models": ' + b"[" * 200_000 + b"]" * 200_000 + b"}"], ids=["array", "models"])
async def test_ollama_response_nested_beyond_the_decoder_limit_is_a_failed_response(body: bytes) -> None:
    """入れ子が JSON の読み取りの上限を超えた応答（RecursionError）も、壊れた応答と同じに扱う。ValueError ではないので、捕まえないと要約が INTERNAL になる。"""
    async with _http_server("200 OK", body) as (url, _):
        provider = OllamaProvider(url, 2.0, 5.0)
        assert await provider.list_models() is None
        with pytest.raises(ProviderUnreachableError):
            await provider.generate(_LLM_REQUEST)


async def test_ollama_inventory_has_a_total_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """モデルの一覧の期限は、応答の全体に掛ける。httpx の期限は 1 回の読み取りごとなので、少しずつ届く応答では、要約の開始と設定画面がいつまでも待つ。"""
    # Arrange: 期限より短い間隔で 1 バイトずつ、期限を過ぎても送り続ける
    monkeypatch.setattr(ollama_provider, "INVENTORY_TIMEOUT_S", 0.3)
    sent = 0

    async def trickle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal sent
        await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
        try:
            while not writer.is_closing() and sent < 100:
                writer.write(b" ")
                await writer.drain()
                sent += 1
                await asyncio.sleep(0.05)
        except ConnectionError:
            pass            # 期限で切られた
        finally:
            writer.close()
    server = await asyncio.start_server(trickle, "127.0.0.1", 0)
    async with server:
        provider = OllamaProvider(f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}", 2.0, 2.0)
        # Act
        models = await asyncio.wait_for(provider.list_models(), 3)
    # Assert: 送り終わり（5 秒）を待っていない
    assert models is None and 0 < sent < 50


# ---- faster-whisper の呼び出し（スタブ） ----

class _StubWhisperModel:
    created: list[tuple[str, str, str]] = []
    fail: Exception | None = None

    def __init__(self, path: str, device: str, compute_type: str) -> None:
        if _StubWhisperModel.fail is not None:
            raise _StubWhisperModel.fail
        _StubWhisperModel.created.append((Path(path).name, device, compute_type))


@pytest.fixture
def whisper_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _StubWhisperModel.created, _StubWhisperModel.fail = [], None
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=_StubWhisperModel))
    for name in ("large-v3", "medium"):
        (tmp_path / "whisper" / name).mkdir(parents=True)
        (tmp_path / "whisper" / name / "model.bin").write_bytes(b"x")
    return tmp_path


def _req(models: Path, name: str, device: str = "cuda", compute_type: str = "float16") -> STTRequest:
    return STTRequest(pcm=b"", model_name=name, compute_type=compute_type, models_dir=str(models), language="ja", device=device)


def test_provider_loads_on_the_requested_device_and_keeps_one_model(whisper_dir: Path) -> None:
    p = FasterWhisperProvider()
    p._load(_req(whisper_dir, "large-v3", "cpu", "int8"))
    p._load(_req(whisper_dir, "large-v3", "cpu", "int8"))             # 2 回目はキャッシュ
    assert _StubWhisperModel.created == [("large-v3", "cpu", "int8")]  # compute_type から cuda を推測しない
    p._load(_req(whisper_dir, "medium", "cpu", "int8"))               # OOM で 1 段落とした後
    assert list(p._models) == [("medium", "int8", "cpu")]             # 大きい方を手放す（握ったままだと落としても空かない）


def test_provider_classifies_load_errors(whisper_dir: Path) -> None:
    p = FasterWhisperProvider()
    _StubWhisperModel.fail = RuntimeError("CUDA failed with error out of memory")
    with pytest.raises(OOMError):
        p._load(_req(whisper_dir, "large-v3"))
    # CUDA という語だけでは OOM にしない。非対応ビルド・ドライバ未導入はモデルを落としても直らない
    _StubWhisperModel.fail = RuntimeError("This CTranslate2 package was not compiled with CUDA support")
    with pytest.raises(RuntimeError) as e:
        p._load(_req(whisper_dir, "large-v3"))
    assert not isinstance(e.value, OOMError) and not is_oom_message(str(e.value))
    _StubWhisperModel.fail = None
    with pytest.raises(ModelMissingError):
        p._load(_req(whisper_dir, "small"))                           # model.bin がない


@pytest.mark.parametrize(("message", "oom"), [
    ("CUDA failed with error out of memory", True),
    ("cuBLAS failed with status CUBLAS_STATUS_ALLOC_FAILED", True),
    ("CUDA_ERROR_OUT_OF_MEMORY", True),
    ("std::bad_alloc", True),                                                       # CPU の確保の失敗（CTranslate2 の CPU の allocator）
    # ライブラリが無い・GPU の異常などは、モデルを小さくしても直らない
    ("Library libcublas.so.12 is not found or cannot be loaded", False),
    ("cuBLAS failed with status CUBLAS_STATUS_NOT_INITIALIZED", False),
    ("cuBLAS failed with status CUBLAS_STATUS_EXECUTION_FAILED", False),
    ("CUDA error: device-side assert triggered", False),
])
async def test_only_memory_errors_lower_the_model(whisper_dir: Path, message: str, oom: bool) -> None:
    """メモリ不足とみなすのは、メモリ不足・確保の失敗を名指しする文言だけ。cuBLAS のほかの失敗まで含めると、会議のモデルを tiny まで落として失敗する。"""
    # Arrange
    _StubWhisperModel.fail = RuntimeError(message)
    # Act
    with pytest.raises(Exception) as raised:
        FasterWhisperProvider()._load(_req(whisper_dir, "large-v3"))
    # Assert: Provider と Runner（normalize_exception）が同じ規則で判定する
    assert isinstance(raised.value, OOMError) is oom
    assert (normalize_exception(RuntimeError(message)).error_class == "OOM") is oom


@pytest.mark.parametrize("message", ["", "Unable to allocate 1.8 MiB for an array"])
def test_python_memory_error_is_oom_whatever_it_says(message: str) -> None:
    """MemoryError は文言が空のことが多い（PCM の変換の確保の失敗など）。文言ではなく型で OOM にする。ほかの例外は従来どおり。"""
    err = normalize_exception(MemoryError(message))
    assert err.error_class == "OOM" and err.message                    # 空の last_error を残さない
    assert normalize_exception(ValueError("")).error_class == "INTERNAL"


# ---- プロセスプール（実プロセス。基本設計 §5.1「プールの再生成が必要」） ----

def _probe(mode: str) -> STTRequest:
    return STTRequest(pcm=b"", model_name=mode, compute_type="int8", models_dir="", language=None)


async def test_pool_is_rebuilt_after_a_timeout() -> None:
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        with pytest.raises(asyncio.TimeoutError):
            await ex.transcribe(_probe("hang"), 1.0)                  # ワーカーは 60 秒眠る
        # 固まったワーカーを止めて作り直す。直さないと 1 本しかないワーカーが塞がり、次のジョブも待ち時間で落ちる
        result = await ex.transcribe(_probe("ok"), 30.0)
        assert result.model_name == "ok" and ex.recycle_count == 1
    finally:
        ex.shutdown()


async def test_pool_is_rebuilt_after_a_worker_crash() -> None:
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        with pytest.raises(OOMError):                                 # OS に殺された・ネイティブ層で落ちた
            await ex.transcribe(_probe("die"), 30.0)
        # 作り直さないと BrokenProcessPool のまま、以後の STT が再起動まで全部失敗する
        result = await ex.transcribe(_probe("ok"), 30.0)
        assert result.model_name == "ok" and ex.recycle_count == 1
    finally:
        ex.shutdown()


@pytest.mark.parametrize("failure", ["die", "hang"])
@pytest.mark.parametrize("healthy_first", [True, False])
async def test_only_the_request_whose_worker_failed_is_blamed(failure: str, healthy_first: bool) -> None:
    """並行した 2 件のうち、失敗にするのは自分のワーカーが落ちた・固まった方だけ。1 つのプールを共有すると、落ちたときにどちらの要求も同じ例外を受け、
    先に気づいた方（先に始めた方）が原因にされる。無事な会議のモデルを落とし、落ちたモデルはそのまま再試行する。"""
    # Arrange
    ex = PoolExecutor(2, fn=probe_in_worker)
    order = ["slow", failure] if healthy_first else [failure, "slow"]
    try:
        # Act
        results = await asyncio.gather(*(ex.transcribe(_probe(mode), 1.0 if mode == "hang" else 30.0) for mode in order), return_exceptions=True)
        outcome = dict(zip(order, results, strict=True))
        # Assert: 無事な方は最後まで走る。落ちた方のワーカーだけを作り直し、次の要求はそのまま走る
        assert isinstance(outcome["slow"], STTResult)
        assert isinstance(outcome[failure], OOMError if failure == "die" else asyncio.TimeoutError)
        assert ex.recycle_count == 1
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_worker_that_died_while_idle_is_not_blamed_on_the_next_request() -> None:
    """待機中に落ちたワーカー（OS のメモリ不足による kill など）は、次の要求のせいにしない。作り直して、その要求を走らせる。"""
    # Arrange
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        await ex.transcribe(_probe("ok"), 30.0)
        pool = ex._workers[0].pool
        for process in list(pool._processes.values()):
            process.kill()
            process.join(10)
        async with asyncio.timeout(10):
            while not pool._broken:                                   # プールの管理スレッドが気づくまで
                await asyncio.sleep(0.01)
        # Act / Assert
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok" and ex.recycle_count == 1
    finally:
        ex.shutdown()


async def test_cancelled_request_keeps_its_worker_busy_until_it_ends() -> None:
    """待つ側が取り消されても、推論のワーカーは止まらない。空いたとみなして次の要求を渡すと、終わるまで順番待ちになる。"""
    # Arrange: 1 件目を取り消す。推論は走り続ける
    ex = PoolExecutor(2, fn=probe_in_worker)
    try:
        cancelled = asyncio.create_task(ex.transcribe(_probe("hang"), 30.0))
        async with asyncio.timeout(10):
            while not any(w.busy for w in ex._workers):
                await asyncio.sleep(0.01)
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
        # Act / Assert: 空いている方のワーカーで走る（固まった方に渡すと、60 秒待つ）
        assert (await ex.transcribe(_probe("ok"), 15.0)).model_name == "ok" and ex.recycle_count == 0
        assert [w.busy for w in ex._workers].count(True) == 1
    finally:
        ex.shutdown()


async def test_pool_reports_and_releases_the_models_its_workers_hold() -> None:
    """ワーカーはジョブが終わってもモデルを抱えたまま。どのモデルを読んだかを答え、手放した後は空になり、次の STT はそのまま走る。"""
    ex = PoolExecutor(1, fn=probe_in_worker)
    try:
        ex.release_models()                                           # まだ何も読んでいなければ作り直さない
        assert (set(ex.resident_models()), ex.recycle_count) == (set(), 0)
        await ex.transcribe(_probe("ok"), 30.0)
        assert set(ex.resident_models()) == {"ok"}
        ex.release_models()
        assert (set(ex.resident_models()), ex.recycle_count) == (set(), 1)
        assert (await ex.transcribe(_probe("ok"), 30.0)).model_name == "ok"
    finally:
        ex.shutdown()


async def test_overlap_counts_a_model_left_in_an_idle_worker(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """実行中・待機中の STT が無くても、前のジョブで読んだ大きいモデルを抱えたワーカーがあれば、その分を引いて決める。"""
    # Arrange: 選定は small（0.5 GiB）で 8B 級（5 GiB）と重ねられる 6 GiB の GPU
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = tiers.classify(ctx.hardware), "llama3.1:8b", True
    # Act / Assert: large-v3（3 GiB）の再実行が終わった後は、残り 3 GiB で載らない
    monkeypatch.setattr(ctx.stt, "resident_models", lambda: frozenset({"small"}), raising=False)
    assert may_overlap(ctx, [])
    monkeypatch.setattr(ctx.stt, "resident_models", lambda: frozenset({"small", "large-v3"}), raising=False)
    assert not may_overlap(ctx, [])


@pytest.mark.parametrize(("overlap", "stt_status", "released"), [
    (False, None, True), (True, None, False),
    (False, "processing", False),          # 判定の間に状態が変わっても、走っている STT のワーカーは止めない
    (False, "handler", False),             # 行が消えた試行（STT の再実行・会議の削除）の推論も止めない
])
async def test_summary_that_cannot_overlap_starts_after_idle_workers_release(ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                            overlap: bool, stt_status: str | None, released: bool) -> None:
    """重ねない設定では、STT が終わっていてもワーカーがモデルを抱えている。手放してから要約を始める（始めないと LLM の分が空かない）。"""
    # Arrange
    ctx.models.allow_concurrent_stt_and_llm = overlap
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m','synthesize_minutes','pending',1,1)")
        if stt_status == "handler":
            ctx.stt_in_flight = 1
        elif stt_status is not None:
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('stt','m','transcribe_chunk',?,1,1)",
                         (stt_status,))
    events: list[str] = []
    monkeypatch.setattr(ctx.stt, "release_models", lambda: events.append("release"), raising=False)

    async def summarize(_ctx: AppContext, _job: Job) -> str | None:
        events.append("summary")
        return None
    runner = JobRunner(ctx, {"synthesize_minutes": summarize})
    monkeypatch.setattr(runner, "allowed_types", lambda: ["synthesize_minutes"])
    # Act
    assert await runner.run_once()
    # Assert
    assert events == (["release", "summary"] if released else ["summary"])


@pytest.mark.parametrize("pinned_by", ["job", "meeting"])
@pytest.mark.parametrize("stt_status", ["pending", "processing"])
async def test_overlap_follows_the_model_the_job_will_load(ctx: AppContext, pinned_by: str, stt_status: str) -> None:
    """STT と要約を重ねてよいかは、選定中のモデルではなく、ジョブが実際に読むモデルの目安で決める。再実行の sttModel と、前のモデルのままの会議は
    選定と違うモデルで走る。large-v3（3 GiB）と 8B 級（5 GiB）は 6 GiB に載らない。"""
    # Arrange: 選定は small（0.5 GiB）なので、選定だけを見れば重ねられる
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm = tiers.classify(ctx.hardware), "llama3.1:8b"
    ctx.models.stt = tiers.select_stt(ctx.models.tier, {"small"}, None, "small", "cuda")
    ctx.models.allow_concurrent_stt_and_llm = tiers.allow_concurrent_stt_and_llm(ctx.models.tier, ctx.hardware, ctx.models.stt, 5 * GIB, 1)
    assert ctx.models.allow_concurrent_stt_and_llm
    runner = JobRunner(ctx, {})

    async def seed(model: str) -> None:
        by_job, by_meeting = (model, None) if pinned_by == "job" else (None, model)
        async with ctx.db.write() as conn:
            conn.execute("DELETE FROM meetings")
            for mid, used in (("m-stt", by_meeting), ("m-llm", None)):
                conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,stt_model_used,created_at,updated_at) "
                             "VALUES (?,'t','transcribing',0,16000,1,?,1,1)", (mid, used))
            conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,model_name,created_at,updated_at) VALUES ('stt','m-stt','transcribe_chunk',?,?,1,1)",
                         (stt_status, by_job))
            if stt_status == "pending":       # 要約の途中で STT を始めてよいか。processing は、STT の途中で要約を始めてよいか
                conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m-llm','synthesize_minutes','processing',1,1)")
    blocked = "transcribe_chunk" if stt_status == "pending" else "synthesize_minutes"
    # Act / Assert: 選定と同じ small なら従来どおり重ねる
    await seed("small")
    assert blocked in runner.allowed_types()
    await seed("large-v3")
    assert blocked not in runner.allowed_types()


async def test_waiting_job_does_not_block_overlap_before_it_can_run(ctx: AppContext) -> None:
    """まだ実行時刻の来ていない再試行待ち（モデル未配置の待機など）は、いま重ねてよいかに関わらない。"""
    # Arrange
    ctx.hardware = _cuda(6)
    ctx.models.tier, ctx.models.llm, ctx.models.allow_concurrent_stt_and_llm = tiers.classify(ctx.hardware), "llama3.1:8b", True
    async with ctx.db.write() as conn:
        for mid in ("m-wait", "m-llm"):
            conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                         "VALUES (?,'t','transcribing',0,16000,1,1,1)", (mid,))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,model_name,next_run_at,created_at,updated_at) "
                     "VALUES ('stt','m-wait','transcribe_chunk','retrying','large-v3',?,1,1)", (now_ms() + 300_000,))
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('llm','m-llm','synthesize_minutes','processing',1,1)")
    # Act / Assert
    assert "transcribe_chunk" in JobRunner(ctx, {}).allowed_types()


async def _budget(ctx: AppContext, llm_provider: FakeSummaryProvider, *, vram_gib: int, stt: str, llm: str, workers: int = 1) -> None:
    """vram_gib の CUDA で、stt（配置済み）と llm を選んだ状態にする。"""
    _install(ctx, stt, b"x")
    ctx.hardware = _cuda(vram_gib)
    ctx.settings = ctx.settings.with_overrides({"stt_model": stt, "llm_model": llm, "max_concurrent_stt": workers})
    llm_provider.models = ["llama3.2:3b", "llama3.1:8b", "llama2:13b"]
    ctx.models = select_models(ctx.settings, ctx.hardware, llm_provider.models, True)


async def _summarized_meeting(client: httpx.AsyncClient, runner: JobRunner) -> None:
    """要約まで終えた会議 m-1。"""
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()


async def _running_elsewhere(ctx: AppContext, job_type: str) -> None:
    """別の会議のジョブが、別のワーカーで実行中。"""
    async with ctx.db.write() as conn:
        conn.execute("INSERT INTO meetings (id,title,status,session_start_epoch_ms,native_sample_rate,consent_confirmed_at,created_at,updated_at) "
                     "VALUES ('m-other','t','transcribed',0,16000,1,1,1)")
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,lease_owner,lease_until,created_at,updated_at) "
                     "VALUES ('other','m-other',?,'processing','w-other',?,1,1)", (job_type, now_ms() + LEASE_MS))


async def test_summary_waits_when_the_llm_chosen_at_its_start_does_not_fit_beside_running_stt(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                             llm_provider: FakeSummaryProvider) -> None:
    """要約は始めるときに LLM を選び直す。lease のときより大きい LLM になり、実行中の STT と一緒に載らなければ、推論を始めずに待機へ戻す。"""
    # Arrange: 6 GiB。small（0.5 GiB）と 8B 級（5 GiB）は重ねられるが、13B 級（8 GiB）は載らない。STT は別の会議で実行中
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=6, stt="small", llm="llama3.1:8b")
    await _running_elsewhere(ctx, "transcribe_chunk")
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    llm_provider.requests.clear()
    ctx.settings = ctx.settings.with_overrides({"llm_model": "llama2:13b"})         # lease の判定は、まだ 8B 級で行う
    # Act
    assert await runner.run_once()
    # Assert: LLM を呼ばず、試行回数も使わない。会議は transcript を読める状態に戻る
    job = await _summary_job(ctx)
    assert llm_provider.requests == [] and (job.status, job.attempts) == ("pending", 0)
    assert (await client.get("/v1/meetings/m-1")).json()["status"] == "transcribed"
    # Assert: STT が走っている間は、取り直しを繰り返さない。終われば要約する
    assert await runner.run_once() is False
    async with ctx.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-other'")
    await runner.run_until_idle()
    assert (await client.get("/v1/meetings/m-1")).json()["latestSummaryVersion"] == 2


async def test_summary_releases_idle_stt_models_for_the_llm_chosen_at_its_start(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                llm_provider: FakeSummaryProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    """選び直した LLM が待機中の STT のワーカーと一緒に載らなければ、モデルを手放してから推論を始める（lease のときの判定では手放していない）。"""
    # Arrange
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=6, stt="small", llm="llama3.1:8b")
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    ctx.settings = ctx.settings.with_overrides({"llm_model": "llama2:13b"})
    llm_provider.requests.clear()
    calls_at_release: list[int] = []
    monkeypatch.setattr(ctx.stt, "release_models", lambda: calls_at_release.append(len(llm_provider.requests)))
    # Act
    assert await runner.run_once()
    # Assert
    assert calls_at_release == [0] and len(llm_provider.requests) == 1


async def test_summary_that_lost_its_job_while_choosing_the_llm_does_not_send_a_transcript(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                          llm_provider: FakeSummaryProvider,
                                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM の選び直しを待つ間に会議が削除され、同じ ID で作り直されても、前のジョブが新しい会議の transcript を LLM に送らない。"""
    # Arrange: 選び直しの間に、作り直した会議の transcript までできる
    await _summarized_meeting(client, runner)
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    llm_provider.requests.clear()
    real_list = llm_provider.list_models

    async def recreated_meanwhile() -> list[str] | None:
        monkeypatch.setattr(llm_provider, "list_models", real_list)
        assert (await delete_meeting(client, "m-1")).status_code == 204
        await create_meeting(client)
        await put_chunk(client, "m-1", 0, sine_pcm(1))
        await finalize(client, "m-1", mic=1)
        other = JobRunner(ctx, HANDLERS, 1)
        while (await client.get("/v1/meetings/m-1")).json()["transcriptVersion"] == 0:
            assert await other.run_once()
        return await real_list()
    monkeypatch.setattr(llm_provider, "list_models", recreated_meanwhile)
    ctx.models.allow_concurrent_stt_and_llm = True
    # Act
    assert await runner.run_once()
    # Assert
    assert llm_provider.requests == [] and ctx.llm_in_flight == []


@pytest.mark.parametrize("changed_by", ["settings", "models-screen"])
async def test_overlap_counts_the_llm_that_is_still_running(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner, llm_provider: FakeSummaryProvider,
                                                            monkeypatch: pytest.MonkeyPatch, changed_by: str) -> None:
    """要約の推論中に LLM の指定を変えても、走っているのは前の LLM。重ねてよいかを変えた後の LLM だけで決めると、予算を超えて STT を始める。"""
    # Arrange: 12 GiB・large-v3（3 GiB）が 2 本。13B 級（8 GiB）は載らず、3B 級（2 GiB）なら載る
    await _summarized_meeting(client, runner)
    await _budget(ctx, llm_provider, vram_gib=12, stt="large-v3", llm="llama2:13b", workers=2)
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    started, release = asyncio.Event(), asyncio.Event()
    real_generate = llm_provider.generate

    async def slow(req: LLMRequest) -> LLMResponse:
        started.set()
        await release.wait()
        return await real_generate(req)
    monkeypatch.setattr(llm_provider, "generate", slow)
    task = asyncio.create_task(runner.run_once())
    other = JobRunner(ctx, HANDLERS, 1)
    try:
        await asyncio.wait_for(started.wait(), 10)
        # Act
        if changed_by == "settings":
            assert (await client.put("/v1/settings", json={"llmModel": "llama3.2:3b"})).status_code == 200
        else:
            ctx.settings = ctx.settings.with_overrides({"llm_model": "llama3.2:3b"})
            assert (await client.get("/v1/models")).status_code == 200
        # Assert
        assert ctx.models.llm == "llama3.2:3b" and ctx.models.allow_concurrent_stt_and_llm
        assert "transcribe_chunk" not in other.allowed_types()
    finally:
        release.set()
        await asyncio.wait_for(task, 10)
    assert "transcribe_chunk" in other.allowed_types()


async def test_stt_waits_when_the_model_chosen_at_its_start_does_not_fit_beside_a_running_summary(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                                  llm_provider: FakeSummaryProvider,
                                                                                                  stt_provider: FakeSTTProvider) -> None:
    """モデルが未配置のまま lease した STT は、始めるときにモデルを選ぶ。実行中の要約と一緒に載らなければ、推論を始めずに待機へ戻す。"""
    # Arrange: 6 GiB で 8B 級（5 GiB）の要約が実行中。STT のモデルは無く（目安 0）、始める直前に large-v3（3 GiB）が置かれる
    await _budget(ctx, llm_provider, vram_gib=6, stt="large-v3", llm="llama3.1:8b")
    model = models_dir.whisper_model_dir(ctx.settings.models_dir, "large-v3")
    model.rename(model.with_name("elsewhere"))
    refresh_stt(ctx)
    assert ctx.models.stt is None and ctx.models.allow_concurrent_stt_and_llm
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once()                                    # vad
    await _running_elsewhere(ctx, "synthesize_minutes")
    model.with_name("elsewhere").rename(model)
    # Act
    assert await runner.run_once()
    # Assert: 要約が走っている間は取り直しを繰り返さない。終われば large-v3 で走る
    with ctx.db.read() as conn:
        [job] = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"]
    assert stt_provider.calls == [] and (job.status, job.attempts) == ("pending", 0)
    assert await runner.run_once() is False
    async with ctx.db.write() as conn:
        conn.execute("DELETE FROM meetings WHERE id = 'm-other'")
    assert await runner.run_once()
    assert [c.model_name for c in stt_provider.calls] == ["large-v3"]


# ---- ダウングレード（基本設計 §7.3） ----

async def _two_leased_transcribe_jobs(client: httpx.AsyncClient, ctx: AppContext) -> tuple[JobRunner, JobRunner, list]:  # type: ignore[type-arg]
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    r1, r2 = JobRunner(ctx, HANDLERS, 0), JobRunner(ctx, HANDLERS, 1)
    assert await r1.run_once() and await r1.run_once()                # vad 2 件 → transcribe 2 件（model_name は small）
    jobs = []
    async with ctx.db.write() as conn:
        for r in (r1, r2):
            jobs.append(repo.lease_job(conn, r.owner, ["transcribe_chunk"], now_ms(), LEASE_MS))
    assert all(j is not None and j.model_name == "small" for j in jobs)
    return r1, r2, jobs


async def test_two_jobs_failing_with_oom_on_the_same_model_downgrade_once(client: httpx.AsyncClient, ctx: AppContext) -> None:
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    await r2._on_failure(j2, OOMError("out of memory"), 0)            # small で走っていた。base の失敗ではない
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"  # tiny まで 2 段落とさない
        # 2 件目の再試行も落とした後のモデルで走る。small のままだと OOM を繰り返し、回数切れで merge を止める
        assert [(j.status, j.model_name) for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"] == [("retrying", "base")] * 2


async def test_oom_on_a_smaller_model_does_not_move_the_retry_to_a_larger_one(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """会議のモデルがジョブのモデルより大きい（落とした後ではない）なら、OOM したジョブを大きいモデルに替えない。"""
    # Arrange: ジョブは small で作られ、会議のモデルは medium
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="medium")
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j1.id).model_name == "small" and repo.get_meeting(conn, "m-1").stt_model_used == "medium"


@pytest.mark.parametrize("returned_by", ["sweeper", "timeout", "user-retry"])
async def test_job_running_during_a_downgrade_uses_the_smaller_model_next_time(client: httpx.AsyncClient, ctx: AppContext,
                                                                               stt_provider: FakeSTTProvider, returned_by: str) -> None:
    """1 件目の OOM で会議のモデルを落としたとき実行中だったジョブも、次の実行は落とした後のモデルで走る。戻り方（lease 切れの回収・OOM 以外の失敗・
    回数切れの後の利用者の再試行）は問わない。前のモデルのままだと試行をもう 1 回失い、回数切れなら Chunk が failed になって merge を止める。"""
    # Arrange: 2 件目が small で実行中に、1 件目の OOM で会議を base に落とす
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    if returned_by == "sweeper":
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (j2.id,))
        assert await sweep_once(ctx.db, ctx.events) == 1
    elif returned_by == "timeout":
        await r2._on_failure(j2, JobTimeoutError("stt timeout"), 0)
    else:
        await r2._on_failure(j2, InvalidAudioError("unreadable"), 0)
        assert (await client.post(f"/v1/jobs/{j2.id}/retry")).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = CASE id WHEN ? THEN 0 ELSE next_run_at END", (j2.id,))
    # Act
    assert await r2.run_once()
    # Assert: 使ったモデル・行の記録ともに base
    assert [c.model_name for c in stt_provider.calls] == ["base"]
    with ctx.db.read() as conn:
        done = repo.get_job(conn, j2.id)
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
    assert (done.status, done.model_name) == ("completed", "base")


async def test_leasing_does_not_move_a_job_to_a_larger_model(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    """会議のモデルの方が大きければ（落とした後ではない）、ジョブのモデルのまま走る。"""
    # Arrange: ジョブは small で作られ、会議のモデルは medium
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    assert await runner.run_once()                                    # vad → transcribe（small）
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="medium")
    # Act
    assert await runner.run_once()
    # Assert
    assert [c.model_name for c in stt_provider.calls] == ["small"]


async def test_two_manual_jobs_failing_with_oom_on_the_same_model_downgrade_once(client: httpx.AsyncClient, ctx: AppContext,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """手動 STT のジョブは作った時点でモデルが決まっていない（model_name が NULL）。それでも、落とすのはモデル 1 つにつき 1 段。"""
    # Arrange: 無音とみなされた 2 つの Chunk の手動 STT を、同じモデルで並行して走らせる
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await JobRunner(ctx, HANDLERS).run_until_idle()
    for seq in range(2):
        assert (await client.post(f"/v1/meetings/m-1/chunks/mic/{seq}/transcribe")).status_code == 202
    used: list[str] = []
    both = asyncio.Event()

    async def out_of_memory(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        if len(used) == 2:
            both.set()
        await asyncio.wait_for(both.wait(), timeout=5)
        raise OOMError("out of memory")
    monkeypatch.setattr(ctx.stt, "transcribe", out_of_memory)
    # Act
    await asyncio.gather(*(JobRunner(ctx, HANDLERS, i).run_once() for i in range(2)))
    # Assert: small → base（tiny まで落とさない）
    assert used == ["small", "small"]
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"


@pytest.mark.parametrize("selected", ["medium", "tiny"])
async def test_downgrade_starts_from_the_model_that_ran_out_of_memory(client: httpx.AsyncClient, ctx: AppContext, selected: str) -> None:
    """会議のモデルが未記録なら、落とす前のモデルは OOM になったジョブが使ったモデル。今の設定で選んだモデルで決めると、ジョブを作った後に設定を
    変えた会議で落とす段を誤る（大きいモデルに変えていれば 1 段も落とさず、同じモデルで OOM を繰り返す）。"""
    # Arrange: small で走っている間に、利用者が設定のモデルを変えた
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    ctx.models.installed_stt = {"medium", "small", "base", "tiny"}
    ctx.models.stt = tiers.stt_candidate(ctx.models.tier, selected, None)
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert: small の 1 段下
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert (repo.get_job(conn, j1.id).status, repo.get_job(conn, j1.id).model_name) == ("retrying", "base")


async def test_downgrade_does_not_move_waiting_jobs_to_a_larger_model(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """落とした後のモデルより小さいモデルで待っているジョブ（設定を変えた後に作ったもの）は、そのままのモデルで走らせる。"""
    # Arrange: 2 件目は tiny で待っている
    r1, _, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'pending', model_name = 'tiny', lease_owner = NULL, lease_until = NULL WHERE id = ?", (j2.id,))
    # Act
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base" and repo.get_job(conn, j2.id).model_name == "tiny"


async def _on_last_attempt(ctx: AppContext, job: Job) -> Job:
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = attempts WHERE id = ?", (job.id,))
        last = repo.get_job(conn, job.id)
    assert last is not None
    return last


@pytest.mark.parametrize("ended_by", ["oom", "timeout", "lease-expired"])
async def test_last_attempt_still_tries_the_smaller_model_a_peer_selected(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider,
                                                                          monkeypatch: pytest.MonkeyPatch, ended_by: str) -> None:
    """最後の試行の間に、並行したジョブの OOM で会議のモデルが落とされていれば、回数切れでも落とした後のモデルで続ける。failed にすると、
    会議が選んだモデルを一度も試さないまま、その Chunk が merge を止める。"""
    # Arrange: 2 件目は small の最後の試行。その間に 1 件目の OOM で会議を base に落とす
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    j2 = await _on_last_attempt(ctx, j2)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    published: list[dict] = []  # type: ignore[type-arg]
    monkeypatch.setattr(ctx.events, "publish", lambda _meeting_id, event: published.append(event))
    # Act
    if ended_by == "lease-expired":
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE id = ?", (j2.id,))
        assert await sweep_once(ctx.db, ctx.events) == 1
    else:
        await r2._on_failure(j2, OOMError("out of memory") if ended_by == "oom" else JobTimeoutError("stt timeout"), 0)
    # Assert: 待機に戻り、Chunk は failed にならない。戻した行を流す
    with ctx.db.read() as conn:
        waiting = repo.get_job(conn, j2.id)
        assert (waiting.status, waiting.model_name, waiting.lease_owner) == ("retrying", "base", None)
        assert repo.get_chunk(conn, j2.chunk_id).stt_status != "failed"
    assert [(e["job"]["id"], e["job"]["status"], e["job"]["model_name"]) for e in published if e["type"] == "job"] == [(j2.id, "retrying", "base")]
    # Act / Assert: 次の実行は base で、会議は最後まで進む。試行回数（fencing token）は戻さない
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await r2.run_until_idle()
    assert {c.model_name for c in stt_provider.calls} == {"base"}
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).attempts == j2.attempts + 1
        assert repo.get_meeting(conn, "m-1").status == "completed"


async def test_manual_job_timing_out_on_its_last_attempt_tries_the_smaller_model(client: httpx.AsyncClient, ctx: AppContext,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """手動 STT のジョブは行に model_name が無い。推論が時間切れになったときも、使ったモデルを失敗に付けて、小さいモデルがあるかを決められるようにする。"""
    # Arrange: 最後の試行（small）の間に、会議のモデルが base に落とされる
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    await runner.run_until_idle()
    job_id = (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).json()["jobId"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE id = ?", (job_id,))

    async def timed_out(req: STTRequest, timeout_s: float) -> STTResult:
        assert req.model_name == "small"
        async with ctx.db.write() as conn:
            repo.update_meeting(conn, "m-1", stt_model_used="base")
        raise asyncio.TimeoutError
    monkeypatch.setattr(ctx.stt, "transcribe", timed_out)
    # Act
    assert await runner.run_once()
    # Assert
    with ctx.db.read() as conn:
        job = repo.get_job(conn, job_id)
    assert (job.status, job.error_class, job.model_name) == ("retrying", "TIMEOUT", "base")


async def _manual_job(client: httpx.AsyncClient, ctx: AppContext, max_attempts: int) -> str:
    """無音とみなされた 1 Chunk の会議の、手動 STT のジョブ（行に model_name が無く、会議のモデルも未記録）。"""
    ctx.vad = FakeVADProvider(rms_threshold=0.9)
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    await JobRunner(ctx, HANDLERS).run_until_idle()
    job_id = (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).json()["jobId"]
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = ? WHERE id = ?", (max_attempts, job_id))
        assert repo.get_job(conn, job_id).model_name is None and repo.get_meeting(conn, "m-1").stt_model_used is None
    return str(job_id)


async def _lose_worker(ctx: AppContext, handlers: dict) -> None:  # type: ignore[type-arg]
    """ワーカーごと落ちた試行を作る。取り消しは Runner も記録しない（行は processing のまま残る）ので、落ちたときと同じく lease 切れで回収する。"""
    with pytest.raises(asyncio.CancelledError):
        await JobRunner(ctx, handlers).run_once()
    async with ctx.db.write() as conn:
        assert conn.execute("UPDATE processing_jobs SET lease_until = 0 WHERE status = 'processing'").rowcount == 1


async def _lose_worker_during_inference(ctx: AppContext) -> list[str]:
    """推論の途中で落ちた試行を作る。戻り値は使っていたモデル。"""
    used: list[str] = []

    async def lost(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        raise asyncio.CancelledError
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ctx.stt, "transcribe", lost)
        await _lose_worker(ctx, HANDLERS)
    return used


async def test_manual_job_lost_with_its_worker_tries_the_smaller_model(client: httpx.AsyncClient, ctx: AppContext, stt_provider: FakeSTTProvider) -> None:
    """手動 STT の最後の試行がワーカーごと落ちたときも、その間に会議のモデルが落とされていれば、落とした後のモデルで続ける。失敗は報告されないので、
    使ったモデルを試行が控えておかないと、Sweeper は小さいモデルがあるかを決められず、Chunk を failed にして transcript の更新を止める。"""
    # Arrange: small の最後の試行の間に、並行したジョブの OOM で会議のモデルが base に落とされ、ワーカーが落ちる
    job_id = await _manual_job(client, ctx, max_attempts=1)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="base")
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        waiting = repo.get_job(conn, job_id)
        assert (waiting.status, waiting.model_name) == ("retrying", "base")
        assert repo.get_chunk(conn, waiting.chunk_id).stt_status != "failed"
    # Act / Assert: base で終わり、transcript の版が上がる
    await JobRunner(ctx, HANDLERS).run_until_idle()
    assert [c.model_name for c in stt_provider.calls] == ["base"]
    with ctx.db.read() as conn:
        assert repo.get_job(conn, job_id).status == "completed" and repo.get_meeting(conn, "m-1").transcript_version == 2


async def test_manual_job_lost_before_choosing_a_model_is_not_judged_by_the_previous_attempt(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """控えたモデルは、その試行だけのもの。モデルを決める前に落ちた試行を前の試行のモデルで比べると、試していない段を試したことにする。"""
    # Arrange: 1 回目は small の推論中に落ちる。2 回目（最後）は lease した直後に落ちる
    job_id = await _manual_job(client, ctx, max_attempts=2)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    assert await sweep_once(ctx.db, ctx.events) == 1
    async with ctx.db.write() as conn:
        repo.update_meeting(conn, "m-1", stt_model_used="base")

    async def lost_at_once(_ctx: AppContext, _job: Job) -> str | None:
        raise asyncio.CancelledError
    await _lose_worker(ctx, {"transcribe_chunk": lost_at_once})
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, job_id).status == "failed"


async def test_manual_job_uses_the_newly_selected_model_after_its_worker_was_lost(client: httpx.AsyncClient, ctx: AppContext,
                                                                                  stt_provider: FakeSTTProvider) -> None:
    """試行が控えたモデルは、次の試行の指定にはならない。落ちた後に利用者が設定のモデルを変えれば、手動 STT は変えた後のモデルで走る。"""
    # Arrange
    await _manual_job(client, ctx, max_attempts=5)
    assert await _lose_worker_during_inference(ctx) == ["small"]
    assert await sweep_once(ctx.db, ctx.events) == 1
    ctx.models.stt = tiers.stt_candidate(ctx.models.tier, "tiny", None)
    # Act
    assert await JobRunner(ctx, HANDLERS).run_once()
    # Assert
    assert [c.model_name for c in stt_provider.calls] == ["tiny"]


async def test_exhausted_job_fails_once_there_is_no_smaller_model_left(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """回数切れの後に続けるのは、使ったモデルより小さいモデルがある間だけ。どのモデルでも OOM になるジョブを、いつまでも実行しない。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    runner = JobRunner(ctx, HANDLERS)
    assert await runner.run_once()                                    # vad → transcribe（small）
    used: list[str] = []

    async def out_of_memory(req: STTRequest, timeout_s: float) -> STTResult:
        used.append(req.model_name)
        raise OOMError("out of memory")
    monkeypatch.setattr(ctx.stt, "transcribe", out_of_memory)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET max_attempts = 1 WHERE job_type = 'transcribe_chunk'")
    # Act
    for _ in range(6):
        async with ctx.db.write() as conn:
            conn.execute("UPDATE processing_jobs SET next_run_at = 0")
        await runner.run_until_idle()
    # Assert
    assert used == ["small", "base", "tiny"]
    with ctx.db.read() as conn:
        assert [j.status for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"] == ["failed"]
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "failed"


async def test_lease_expiry_on_the_smaller_model_fails_the_exhausted_job(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """落とした後のモデルでもワーカーごと落ちるジョブは、もう一度は戻さない。"""
    # Arrange: 会議は base に落ちていて、2 件目は base で最後の試行をしている
    r1, _, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await _on_last_attempt(ctx, j2)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET model_name = 'base', lease_until = 0 WHERE id = ?", (j2.id,))
    # Act
    assert await sweep_once(ctx.db, ctx.events) == 1
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).status == "failed" and repo.get_chunk(conn, j2.chunk_id).stt_status == "failed"


async def test_unreadable_audio_is_not_retried_on_a_smaller_model(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """再試行しない失敗（音声が読めない）は、会議のモデルが落ちていても failed のまま。モデルを替えても直らない。"""
    r1, r2, (j1, j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    await r2._on_failure(j2, InvalidAudioError("unreadable"), 0)
    with ctx.db.read() as conn:
        assert repo.get_job(conn, j2.id).status == "failed" and repo.get_chunk(conn, j2.chunk_id).stt_status == "failed"


async def test_downgrade_skips_models_that_are_not_installed(client: httpx.AsyncClient, ctx: AppContext) -> None:
    ctx.models.installed_stt = {"small", "tiny"}                     # base は未配置
    r1, _, (j1, _j2) = await _two_leased_transcribe_jobs(client, ctx)
    await r1._on_failure(j1, OOMError("out of memory"), 0)
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "tiny"  # 未配置の base を選ぶと MODEL_MISSING で止まる


async def test_finished_job_does_not_undo_a_downgrade_made_while_it_ran(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の実行中に、同じ会議の別のジョブの OOM でモデルが落とされても、先に始めたジョブの完了が元のモデルに戻さない（§7.3）。"""
    # Arrange: 会議のモデルが未記録のまま small で走り始め、その間に base へ落とされる
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    await finalize(client, "m-1", mic=1)
    assert await runner.run_once()                                    # vad
    real_transcribe = ctx.stt.transcribe

    async def downgraded_meanwhile(req: STTRequest, timeout_s: float) -> STTResult:
        async with ctx.db.write() as conn:
            repo.update_meeting(conn, "m-1", stt_model_used="base")
        return await real_transcribe(req, timeout_s)
    monkeypatch.setattr(ctx.stt, "transcribe", downgraded_meanwhile)
    # Act
    assert await runner.run_once()                                    # transcribe
    # Assert
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert repo.get_chunk_by_key(conn, "m-1", "mic", 0).stt_status == "completed"


# ---- モデルの選び直し（起動後に状況が変わる） ----

async def _summary_job(ctx: AppContext):  # type: ignore[no-untyped-def]
    with ctx.db.read() as conn:
        return [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "synthesize_minutes"][0]


async def test_summary_runs_once_ollama_is_started_after_the_server(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  llm_provider: FakeSummaryProvider) -> None:
    llm_provider.models = None                                       # 起動時は Ollama が動いていない
    await refresh_llm(ctx)
    assert ctx.models.llm is None and ctx.models.ollama_reachable is False
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    job = await _summary_job(ctx)
    assert job.status == "retrying" and job.error_class == "PROVIDER_UNREACHABLE"
    llm_provider.models = ["fake-llm"]                               # 利用者が後から Ollama を起動した
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()                                    # サーバーを再起動しなくても拾う
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").status == "completed"
    assert ctx.models.llm == "fake-llm" and ctx.models.ollama_reachable is True


async def test_ollama_without_models_is_model_missing(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                     llm_provider: FakeSummaryProvider) -> None:
    llm_provider.models = []                                         # 届くがモデルが 1 つもない（ollama pull 前）
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    job = await _summary_job(ctx)
    assert job.error_class == "MODEL_MISSING" and ctx.models.ollama_reachable is True   # 「未起動」と表示しない


async def test_summary_waiting_for_a_model_that_fits_says_so(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                            llm_provider: FakeSummaryProvider) -> None:
    """配置済みのモデルがどれも予算を超えて待つときは、「モデルが無い」と区別できる理由を残す。利用者が設定で指定すれば、予算を問わずに要約する。"""
    # Arrange: 予算（物理メモリ 16 GiB の半分）を超えるモデルだけがある
    llm_provider.models = ["llama3.1:70b"]
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    # Act
    await runner.run_until_idle()
    # Assert
    job = await _summary_job(ctx)
    assert (job.status, job.error_class) == ("retrying", "MODEL_MISSING") and "memory budget" in job.last_error
    # Act / Assert: 利用者の指定
    assert (await client.put("/v1/settings", json={"llmModel": "llama3.1:70b"})).status_code == 200
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0")
    await runner.run_until_idle()
    done = await _summary_job(ctx)
    assert (done.status, done.model_name) == ("completed", "llama3.1:70b")


async def test_transcribe_runs_once_a_model_is_placed_after_the_server(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    ctx.models.stt, ctx.models.installed_stt = None, set()           # 起動時はモデル未配置
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        job = [j for j in repo.list_jobs(conn, "m-1") if j.job_type == "transcribe_chunk"][0]
    assert job.status == "retrying" and job.error_class == "MODEL_MISSING"
    d = models_dir.whisper_model_dir(ctx.settings.models_dir, "base")
    d.mkdir(parents=True)
    (d / "model.bin").write_bytes(b"x")                              # 利用者が後から配置した
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET next_run_at = 0 WHERE id = ?", (job.id,))
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        assert repo.get_meeting(conn, "m-1").stt_model_used == "base"
        assert repo.get_meeting(conn, "m-1").status == "completed"


# ---- モデルの取得（基本設計 §7.4：外向き通信の唯一の例外） ----

def test_whisper_files_per_model() -> None:
    small, large = models_dir.whisper_files("small"), models_dir.whisper_files("large-v3")
    assert small == ("config.json", "tokenizer.json", "vocabulary.txt", "model.bin")
    # large-v3 は語彙が JSON で、メル 128 本の設定（preprocessor_config.json）がないと特徴量が合わない
    assert large == ("config.json", "tokenizer.json", "vocabulary.json", "preprocessor_config.json", "model.bin")
    assert small[-1] == large[-1] == "model.bin"                      # 配置済みの目印は最後に置く（途中で止まっても配置済みに見えない）


def _mock_client(routes: dict[str, httpx.Response], seen: list[str]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        return routes[str(request.url)]
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_checks_the_redirect_target_before_requesting_it(tmp_path: Path) -> None:
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    seen: list[str] = []
    evil = _mock_client({src: httpx.Response(302, headers={"Location": "https://evil.example/model.bin"})}, seen)
    with pytest.raises(models_dir.DisallowedHostError):
        models_dir.download_file(src, tmp_path / "model.bin", client=evil)
    assert seen == ["huggingface.co"] and not (tmp_path / "model.bin").exists()   # 許可外のホストへは要求自体を出さない
    with pytest.raises(models_dir.DisallowedHostError):
        models_dir.download_file("http://huggingface.co/x", tmp_path / "x", client=evil)   # https 以外も拒否


def test_download_follows_the_hf_cdn_redirect(tmp_path: Path) -> None:
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    cdn = "https://us.aws.cdn.hf.co/xet-bridge-us/abc"
    seen: list[str] = []
    client = _mock_client({src: httpx.Response(302, headers={"Location": cdn}), cdn: httpx.Response(200, content=b"weights")}, seen)
    dest = models_dir.download_file(src, tmp_path / "model.bin", client=client)
    assert dest.read_bytes() == b"weights" and seen == ["huggingface.co", "us.aws.cdn.hf.co"]
    assert not (tmp_path / "model.bin.part").exists()


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
def test_download_is_synced_before_and_after_it_is_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """取得したファイルは、内容を同期してから置き換え、置き換えの後にディレクトリを root まで同期する。配置済みの判定は model.bin の有無だけなので、
    先に取ったファイルが電源断で欠けたまま model.bin だけが残ると、壊れたモデルを配置済みとみなす。"""
    # Arrange: 内容の同期・置き換え・ディレクトリの同期の順序を記録する
    root = tmp_path / "data"
    root.mkdir()
    dest = root / "models/whisper/tiny/config.json"
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/config.json"
    client = _mock_client({src: httpx.Response(200, content=b"weights")}, [])
    events: list[str] = []
    real_fsync, real_replace = os.fsync, Path.replace

    def recording_fsync(fd: int) -> None:
        st = os.fstat(fd)
        events.append(f"file:{st.st_size}" if stat.S_ISREG(st.st_mode) else "dir")
        real_fsync(fd)

    def recording_replace(self: Path, target: Path) -> Path:
        events.append("replace")
        return real_replace(self, target)
    monkeypatch.setattr(os, "fsync", recording_fsync)
    monkeypatch.setattr(Path, "replace", recording_replace)
    # Act
    models_dir.download_file(src, dest, client=client, root=root)
    # Assert: tiny・whisper・models・data の 4 段
    assert events == ["file:7", "replace", "dir", "dir", "dir", "dir"]


def test_failed_download_sync_leaves_nothing_published_and_can_be_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """内容を同期できなければ置き換えず、.part も残さない。もう一度取得すれば配置できる。"""
    # Arrange
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    dest = tmp_path / "model.bin"

    def failing(_fd: int) -> None:
        raise OSError(5, "Input/output error")
    # Act
    with monkeypatch.context() as m:
        m.setattr(os, "fsync", failing)
        with pytest.raises(OSError):
            models_dir.download_file(src, dest, client=_mock_client({src: httpx.Response(200, content=b"weights")}, []))
    # Assert
    assert list(tmp_path.iterdir()) == []
    models_dir.download_file(src, dest, client=_mock_client({src: httpx.Response(200, content=b"weights")}, []))
    assert dest.read_bytes() == b"weights"


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("already_installed", [False, True], ids=["first-download", "download-again"])
def test_download_whose_directory_sync_fails_is_not_shown_as_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                       already_installed: bool) -> None:
    """置き換えの後のディレクトリの同期に失敗したら、初めての取得では model.bin を残さない。残すと、失敗と知らせたモデルが配置済みに見える。
    取り直しでは消さない（配置済みだったモデルまで使えなくなる）。"""
    # Arrange
    src = "https://huggingface.co/Systran/faster-whisper-tiny/resolve/main/model.bin"
    dest = models_dir.whisper_model_dir(tmp_path, "tiny") / "model.bin"
    if already_installed:
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b"previous")
    real_fsync = os.fsync

    def failing_for_directories(fd: int) -> None:
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(5, "Input/output error")
        real_fsync(fd)

    def download() -> Path:
        client = _mock_client({src: httpx.Response(200, content=b"weights")}, [])
        return models_dir.download_file(src, dest, client=client, root=tmp_path)
    # Act
    with monkeypatch.context() as m:
        m.setattr(os, "fsync", failing_for_directories)
        with pytest.raises(OSError):
            download()
    # Assert
    assert models_dir.installed_whisper_models(tmp_path) == ({"tiny"} if already_installed else set())
    assert not dest.with_suffix(".bin.part").exists()
    # Act / Assert: もう一度取得すれば配置できる
    assert download().read_bytes() == b"weights" and models_dir.installed_whisper_models(tmp_path) == {"tiny"}


async def test_download_result_is_visible_and_reselects_the_model(client: httpx.AsyncClient, ctx: AppContext,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    ctx.models.stt, ctx.models.installed_stt = None, set()
    fetched: list[str] = []

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        fetched.append(url.rsplit("/", 1)[-1])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"x")
        return dest

    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "base"})).status_code == 202
    await ctx.downloads.wait()
    assert fetched == list(models_dir.whisper_files("base"))
    body = (await client.get("/v1/models")).json()
    assert body["downloads"] == [{"name": "base", "status": "completed", "error": None}]
    assert [m["name"] for m in body["stt"] if m["installed"] and m["selected"]] == ["base"]   # 再起動なしで使える
    assert ctx.models.stt is not None and ctx.models.stt.name == "base"


async def test_download_finishes_even_if_the_reselection_fails(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                               caplog: pytest.LogCaptureFixture) -> None:
    """モデルを置いた後の選び直し（refresh_stt）が失敗しても、取得は終わったと記録し、置いたモデルを残す。記録しないと、画面はいつまでも取得中のまま。"""
    # Arrange
    ctx.models.stt, ctx.models.installed_stt = None, set()

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest

    def failing_refresh(_ctx: AppContext) -> None:
        raise PermissionError("models directory is not readable")
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    with monkeypatch.context() as m:
        m.setattr("minutes_local.api.routes_models.refresh_stt", failing_refresh)
        assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "base"})).status_code == 202
        await ctx.downloads.wait()
    # Assert: 失敗は隠さずログに残す
    assert ctx.downloads.view() == [{"name": "base", "status": "completed", "error": None}]
    assert set(_contents(models_dir.whisper_model_dir(ctx.settings.models_dir, "base")).values()) == {b"new"}
    assert "models directory is not readable" in caplog.text
    # Assert: 次に設定画面を開けば選ばれる
    body = (await client.get("/v1/models")).json()
    assert [m["name"] for m in body["stt"] if m["installed"] and m["selected"]] == ["base"]


async def test_download_failure_is_reported_not_lost(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(url: str, dest: Path, **_: object) -> Path:
        raise models_dir.DisallowedHostError("download host not allowed: evil.example")

    monkeypatch.setattr("minutes_local.api.routes_models.download_file", refused)
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": "tiny"})).status_code == 202
    await ctx.downloads.wait()                                       # バックグラウンドのタスクの例外として消えない
    downloads = (await client.get("/v1/models")).json()["downloads"]
    assert downloads == [{"name": "tiny", "status": "failed", "error": "download host not allowed: evil.example"}]


def _install(ctx: AppContext, name: str, content: bytes) -> Path:
    """配置済みのモデルを作る（全ファイルが同じ内容）。"""
    directory = models_dir.whisper_model_dir(ctx.settings.models_dir, name)
    directory.mkdir(parents=True)
    for fname in models_dir.whisper_files(name):
        (directory / fname).write_bytes(content)
    return directory


def _contents(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in directory.iterdir()}


async def _download(client: httpx.AsyncClient, ctx: AppContext, name: str) -> dict[str, str | None]:
    assert (await client.post("/v1/models/download", json={"kind": "stt", "name": name})).status_code == 202
    await ctx.downloads.wait()
    return (await client.get("/v1/models")).json()["downloads"][0]


@pytest.mark.parametrize("failing_file", ["tokenizer.json", "model.bin"])
async def test_failed_download_keeps_the_installed_model_unchanged(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                   failing_file: str) -> None:
    """取り直しが途中で失敗したら、配置済みのモデルを元のまま残す。1 ファイルずつ置き換えると、新しい設定と古い重みが混ざったモデルが配置済みに見える。"""
    # Arrange
    installed = _install(ctx, "base", b"old")
    before = _contents(installed)

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        if url.endswith(failing_file):
            raise httpx.ConnectError("connection lost")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    result = await _download(client, ctx, "base")
    # Assert
    assert result["status"] == "failed"
    assert _contents(installed) == before and models_dir.installed_whisper_models(ctx.settings.models_dir) == {"base"}


async def test_completed_download_replaces_the_whole_model(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> None:
    """全ファイルがそろってから、モデルのディレクトリごと置き換える。前のモデルだけにあったファイルも、取得の作業場所も残さない。"""
    # Arrange: 前のモデルには、いまの一覧に無いファイルもある
    installed = _install(ctx, "base", b"old")
    (installed / "vocabulary.json").write_bytes(b"old")
    seen: list[dict[str, bytes]] = []

    def fake_download(url: str, dest: Path, **_: object) -> Path:
        seen.append(_contents(installed))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"new")
        return dest
    monkeypatch.setattr("minutes_local.api.routes_models.download_file", fake_download)
    # Act
    result = await _download(client, ctx, "base")
    # Assert: 取得の間、配置済みのモデルは前のまま
    assert result["status"] == "completed"
    assert all(set(snapshot.values()) == {b"old"} for snapshot in seen)
    assert _contents(installed) == dict.fromkeys(models_dir.whisper_files("base"), b"new")
    assert [p.name for p in installed.parent.iterdir()] == ["base"]


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windows はディレクトリを開いて同期できない")
@pytest.mark.parametrize("already_installed", [False, True], ids=["first-download", "download-again"])
def test_model_whose_publication_cannot_be_synced_is_rolled_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, already_installed: bool) -> None:
    """置き換えた後の同期に失敗したら、置き換えを戻す。初めての取得なら配置済みにせず、取り直しなら前のモデルを残す。"""
    # Arrange: 取得を終えた作業場所
    final = models_dir.whisper_model_dir(tmp_path, "tiny")
    if already_installed:
        final.mkdir(parents=True)
        (final / "model.bin").write_bytes(b"old")
    staging = models_dir.prepare_whisper_download(tmp_path, "tiny")
    staging.mkdir(parents=True)
    (staging / "model.bin").write_bytes(b"new")

    def failing(*_args: object) -> None:
        raise OSError(5, "Input/output error")
    # Act
    with monkeypatch.context() as m:
        m.setattr(models_dir, "sync_directories", failing)
        with pytest.raises(OSError):
            models_dir.publish_whisper_model(tmp_path, "tiny", tmp_path)
    # Assert
    assert models_dir.installed_whisper_models(tmp_path) == ({"tiny"} if already_installed else set())
    if already_installed:
        assert (final / "model.bin").read_bytes() == b"old"


@pytest.mark.parametrize("published", [False, True], ids=["before-the-new-model", "after-the-new-model"])
def test_interrupted_publication_is_settled(tmp_path: Path, published: bool) -> None:
    """置き換えの途中（前のモデルを退けた後）で落ちても、前のモデルか新しいモデルのどちらか 1 つがそろって残る。"""
    # Arrange: 前のモデルは退けてある。新しいモデルは置いた後か、置く前
    final = models_dir.whisper_model_dir(tmp_path, "tiny")
    previous = final.with_name(".tiny.previous")
    previous.mkdir(parents=True)
    (previous / "model.bin").write_bytes(b"old")
    if published:
        final.mkdir()
        (final / "model.bin").write_bytes(b"new")
    # Act
    models_dir.settle_whisper_downloads(tmp_path)
    # Assert
    assert (final / "model.bin").read_bytes() == (b"new" if published else b"old")
    assert [p.name for p in final.parent.iterdir()] == ["tiny"]


def _staged_replacement(models: Path) -> None:
    """配置済みの tiny（全ファイルが old）と、取得を終えた新しい tiny（全ファイルが new）を作る。"""
    final = models_dir.whisper_model_dir(models, "tiny")
    final.mkdir(parents=True)
    staging = models_dir.prepare_whisper_download(models, "tiny")
    staging.mkdir()
    for fname in models_dir.whisper_files("tiny"):
        (final / fname).write_bytes(b"old")
        (staging / fname).write_bytes(b"new")


def _lock_attempt(monkeypatch: pytest.MonkeyPatch, module: str, name: str) -> threading.Event:
    """module がモデル name のファイルのロックを取りに行く直前に立つ Event。待たせたい相手がロックまで来たことを確かめてから、待っているかを見る
    （来ていないだけのスレッドを、待たされていると取り違えない）。"""
    reached = threading.Event()

    def announced(models: Path, requested: str, *, exclusive: bool) -> AbstractContextManager[None]:
        if requested == name:
            reached.set()
        return model_files_lock(models, requested, exclusive=exclusive)
    monkeypatch.setattr(f"{module}.model_files_lock", announced)
    return reached


def test_model_is_not_replaced_while_it_is_being_loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """読み込みの途中では置き換えない。置き換えると、設定は前のモデル・重みは新しいモデル（か、ファイルが無い）で読み込みが続く。"""
    # Arrange: 読み込みは、設定を読んだ後に置き換えが始まり、それから重みを読む
    _staged_replacement(tmp_path)
    publisher = threading.Thread(target=models_dir.publish_whisper_model, args=(tmp_path, "tiny", tmp_path), daemon=True)
    at_lock = _lock_attempt(monkeypatch, "minutes_local.storage.models_dir", "tiny")
    read: list[bytes] = []
    waiting: list[bool] = []

    def slow_model(path: str, **_: object) -> object:
        read.append((Path(path) / "config.json").read_bytes())
        publisher.start()
        assert at_lock.wait(5)
        publisher.join(timeout=0.5)      # 置き換えが読み込みを待たなければ、ここで終わる
        waiting.append(publisher.is_alive())
        read.append((Path(path) / "model.bin").read_bytes())
        return object()
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=slow_model))
    # Act
    FasterWhisperProvider()._load(_req(tmp_path, "tiny"))
    publisher.join(timeout=5)
    # Assert: 置き換えはロックで待ち、読み込みは前のモデルでそろう。置き換えはその後に終わる
    assert waiting == [True] and read == [b"old", b"old"]
    assert set(_contents(models_dir.whisper_model_dir(tmp_path, "tiny")).values()) == {b"new"}


def test_model_load_started_during_the_replacement_waits_for_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """置き換えの途中に始まった読み込みは、終わるまで待つ。待たないと、モデルが無い・取り消されうるモデルを読む。ほかのモデルは待たせない。"""
    # Arrange: 置き換えは、新しいモデルを置いた後の同期で止まっている
    _staged_replacement(tmp_path)
    other = models_dir.whisper_model_dir(tmp_path, "base")
    other.mkdir()
    (other / "model.bin").write_bytes(b"other")
    placed, resume = threading.Event(), threading.Event()

    def stalled_sync(*_args: object) -> None:
        placed.set()
        assert resume.wait(5)
    monkeypatch.setattr(models_dir, "sync_directories", stalled_sync)
    loaded: list[bytes] = []
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(
        WhisperModel=lambda path, **_: loaded.append((Path(path) / "model.bin").read_bytes())))
    publisher = threading.Thread(target=models_dir.publish_whisper_model, args=(tmp_path, "tiny", tmp_path), daemon=True)
    loader = threading.Thread(target=lambda: FasterWhisperProvider()._load(_req(tmp_path, "tiny")), daemon=True)
    at_lock = _lock_attempt(monkeypatch, "minutes_local.stt.faster_whisper_provider", "tiny")
    # Act
    publisher.start()
    assert placed.wait(5)
    loader.start()
    assert at_lock.wait(5)
    FasterWhisperProvider()._load(_req(tmp_path, "base"))
    loader.join(timeout=0.3)
    waiting, during = loader.is_alive(), list(loaded)
    resume.set()
    publisher.join(timeout=5)
    loader.join(timeout=5)
    # Assert
    assert waiting and during == [b"other"] and loaded == [b"other", b"new"]
```

### 23.8.3 操作系エンドポイントの前提条件

STT の再実行・無音 Chunk の手動 STT・設定の変更・失敗の除外は、会議の状態を直接書き換える。前提を満たさない呼び出しを通すと、録音の保存（Recording-First）やジョブの進行を壊す。

```python
# tests/test_route_guards.py
"""状態を書き換えるエンドポイントが、前提を満たさない呼び出しを 4xx で断り、何も変えないこと。"""
from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest

from minutes_local.db import repo
from minutes_local.db.connection import now_ms
from minutes_local.db.models import Job
from minutes_local.jobs import handlers
from minutes_local.jobs.context import AppContext
from minutes_local.jobs.runner import JobRunner
from minutes_local.storage import deletion
from minutes_local.vad.fake_provider import FakeVADProvider
from tests.conftest import create_meeting, delete_meeting, finalize, put_chunk, recording_dir, sine_pcm


def _link_directory(link: Path, target: Path) -> None:
    """ディレクトリへのシンボリックリンクを作る。作る権限の無い Windows（開発者モードでも管理者でもない。エラー 1314）でだけ skip し、ほかの失敗は隠さない。"""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:      # ERROR_PRIVILEGE_NOT_HELD
            pytest.skip("creating symbolic links needs a privilege on this Windows account")
        raise


@pytest.mark.parametrize(("winerror", "skipped"), [(1314, True), (5, False), (None, False)], ids=["privilege", "access-denied", "posix"])
def test_link_helper_skips_only_without_the_windows_privilege(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, winerror: int | None, skipped: bool) -> None:
    # Arrange
    error = OSError(22, "cannot create a link")
    if winerror is not None:
        error.winerror = winerror  # type: ignore[attr-defined]

    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise error
    monkeypatch.setattr(Path, "symlink_to", refuse)
    # Act / Assert
    with pytest.raises(pytest.skip.Exception if skipped else OSError):
        _link_directory(tmp_path / "link", tmp_path)


async def _detail(client: httpx.AsyncClient) -> dict:  # type: ignore[type-arg]
    return (await client.get("/v1/meetings/m-1")).json()


async def test_rerun_is_refused_while_recording_and_upload_continues(client: httpx.AsyncClient) -> None:
    await create_meeting(client)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(30))).status_code in (200, 201)
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    # 通すと会議が transcribing に進み、以後の Chunk の PUT が「確定済み」の 409 になる（録音の保存が止まる）
    assert (await _detail(client))["status"] not in ("transcribing", "transcribed")
    assert (await put_chunk(client, "m-1", 1, sine_pcm(30))).status_code in (200, 201)


async def test_rerun_rejects_a_model_that_is_not_installed(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "large-v3"})   # 配置済みは small / base / tiny
    assert r.status_code == 422 and (await _detail(client))["status"] == "completed"           # 何も消していない
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": "base"})
    assert r.status_code == 202 and r.json()["jobsCreated"] == 1
    await runner.run_until_idle()
    assert (await _detail(client))["sttModelUsed"] == "base"


def _record_events(ctx: AppContext, monkeypatch: pytest.MonkeyPatch) -> list[tuple[dict[str, Any], dict[str, str]]]:
    """流したイベントと、流した時点でコミット済みのジョブの id と状態（読み取りの接続にはコミットした内容だけが見える）を控える。"""
    published: list[tuple[dict[str, Any], dict[str, str]]] = []

    def record(meeting_id: str, event: dict[str, Any]) -> None:
        assert meeting_id == "m-1"
        with ctx.db.read() as conn:
            published.append((event, {j.id: j.status for j in repo.list_jobs(conn, "m-1")}))
    monkeypatch.setattr(ctx.events, "publish", record)
    return published


async def test_rerun_publishes_the_replaced_jobs_and_the_new_status_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """STT の再実行はジョブを作り直して会議を transcribing に戻す。前のジョブが無くなったことを流さないと、開いている画面に前の id の行が残り、
    件数が合わない。1 件ずつの job イベントでは、消えた id を伝えられない。"""
    # Arrange
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    with ctx.db.read() as conn:
        before = {j.id for j in repo.list_jobs(conn, "m-1")}
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/transcript/rerun", json={"sttModel": None})
    # Assert: 今のジョブの全件を 1 つのイベントで流し（購読のキューの上限に収まる）、その後に会議の状態を流す
    assert r.status_code == 202
    (jobs, committed), (status, _) = published
    assert jobs["type"] == "jobs" and [j["id"] for j in jobs["jobs"]] == list(committed)
    assert [(j["job_type"], j["status"]) for j in jobs["jobs"]] == [("vad_chunk", "pending")] * 2
    assert before.isdisjoint(committed)
    assert status == {"type": "meeting_status", "status": "transcribing"}


async def test_regenerate_publishes_the_queued_summary_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """要約の再生成は、待機に戻したジョブを流す。流さないと、ほかのジョブが走っている間、開いている画面は completed のまま。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/summary/regenerate")
    # Assert
    assert r.status_code == 202
    [(event, committed)] = published
    assert event["type"] == "job" and event["job"]["id"] == r.json()["jobId"]
    # 再生成は同じ行を待機に戻すので、id は前からある。コミットの前に流したことは、状態でしか分からない
    assert committed[r.json()["jobId"]] == "pending"
    assert (event["job"]["job_type"], event["job"]["status"]) == ("synthesize_minutes", "pending")


@pytest.mark.parametrize("status", ["leased", "processing"])
async def test_regenerate_is_refused_while_the_summary_is_running(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                  monkeypatch: pytest.MonkeyPatch, status: str) -> None:
    """実行中の要約を待機に戻すと、LLM は動いたままなのに STT の排他（Runner.allowed_types）が外れ、同じ会議の要約も二重に走る。"""
    # Arrange: STT と要約を重ねない設定で、要約が動いている
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202
    ctx.models.allow_concurrent_stt_and_llm = False
    async with ctx.db.write() as conn:
        job = repo.lease_job(conn, "w-active", ["synthesize_minutes"], now_ms())
        assert job is not None and (status == "leased" or repo.mark_processing(conn, job.id, "w-active", None))
    # Act
    with monkeypatch.context() as m:
        published = _record_events(ctx, m)
        r = await client.post("/v1/meetings/m-1/summary/regenerate")
    # Assert: 断り、何も変えない
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION" and published == []
    with ctx.db.read() as conn:
        assert repo.lease_is_current(conn, job.id, "w-active", job.attempts)
    assert "transcribe_chunk" not in runner.allowed_types()
    # 動いていた要約は保存でき、終わればまた受け付ける
    await handlers.handle_summary(ctx, job)
    async with ctx.db.write() as conn:
        assert repo.finish_job(conn, job.id, "w-active", job.attempts, "completed")
    assert (await _detail(client))["latestSummaryVersion"] == 2
    assert (await client.post("/v1/meetings/m-1/summary/regenerate")).status_code == 202


async def test_regenerate_restarts_a_summary_that_waits_for_its_retry(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    """失敗して次の試行を待っている要約（Ollama の未起動など）は動いていないので、再生成ですぐに始める。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    await finalize(client, "m-1", mic=1)
    await runner.run_until_idle()
    async with ctx.db.write() as conn:
        conn.execute("UPDATE processing_jobs SET status = 'retrying', next_run_at = ? WHERE job_type = 'synthesize_minutes'", (now_ms() + 3_600_000,))
    # Act
    r = await client.post("/v1/meetings/m-1/summary/regenerate")
    await runner.run_until_idle()
    # Assert
    assert r.status_code == 202 and (await _detail(client))["latestSummaryVersion"] == 2


async def test_manual_transcribe_publishes_the_replaced_jobs_after_commit(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """無音 Chunk の手動 STT は、作ったジョブを lease を待たずに流し、消した merge が無くなったことも伝える。作ったジョブだけを流すと、
    この STT が失敗して merge を作り直せない間、もう無い merge の行が開いている画面に残る。"""
    # Arrange
    await _all_skipped_meeting(client, ctx, runner)
    with ctx.db.read() as conn:
        merge = next(j.id for j in repo.list_jobs(conn, "m-1") if j.job_type == "merge_transcript")
    published = _record_events(ctx, monkeypatch)
    # Act
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    # Assert: 今のジョブの全件。作った transcribe を含み、消した merge を含まない
    assert r.status_code == 202
    [(event, committed)] = published
    assert event["type"] == "jobs" and [j["id"] for j in event["jobs"]] == list(committed)
    assert merge not in committed
    created = next(j for j in event["jobs"] if j["id"] == r.json()["jobId"])
    assert (created["job_type"], created["status"]) == ("transcribe_chunk", "pending")


async def _all_skipped_meeting(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    ctx.vad = FakeVADProvider(rms_threshold=0.9)          # サーバー VAD がすべて無音と判定する（false negative の再現）
    await create_meeting(client)
    for seq in range(2):
        await put_chunk(client, "m-1", seq, sine_pcm(30))
    await finalize(client, "m-1", mic=2)
    await runner.run_until_idle()
    d = await _detail(client)
    assert d["sttStatusCounts"]["skipped"] == 2 and d["transcriptVersion"] == 1


async def test_manual_transcribe_of_skipped_chunk_reaches_the_transcript(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.get("/v1/meetings/m-1/transcript")).json()["segments"] == []
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    assert r.status_code == 202 and isinstance(r.json()["jobId"], str)
    await runner.run_until_idle()
    d = await _detail(client)
    assert d["sttStatusCounts"] == {"pending": 0, "queued": 0, "processing": 0, "completed": 1, "skipped": 1, "failed": 0}
    # merge をやり直して版が上がる（完了済みの merge ジョブが残ったままだと、STT の結果が transcript に入らない）
    assert d["transcriptVersion"] == 2
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert t["segments"] and {s["chunkSequenceNo"] for s in t["segments"]} == {1}
    # 要約は自動では作り直さない（transcribed に戻る。利用者が再生成を押す）
    assert d["status"] == "transcribed" and d["latestSummaryVersion"] == 1


async def test_manual_stt_committed_during_merge_schedules_followup_merge(client: httpx.AsyncClient, ctx: AppContext,
                                                                         runner: JobRunner, monkeypatch: pytest.MonkeyPatch) -> None:
    """merge の書き込みの後・完了の記録の前に、手動 STT の Chunk が初めて完了しても、その merge の後に作り直す merge が入れる（§12）。"""
    # Arrange: 1 つ目の Chunk の手動 STT で merge を作り直させ、その merge の実行中に 2 つ目の Chunk の手動 STT を完了させる
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 202
    real_merge = runner.handlers["merge_transcript"]
    done_during_merge = False

    async def merge_then_transcribe(c: AppContext, merge_job: Job) -> str | None:
        nonlocal done_during_merge
        result = await real_merge(c, merge_job)
        if not done_during_merge:
            done_during_merge = True
            assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
            async with c.db.write() as conn:
                job = repo.lease_job(conn, "w-manual", ["transcribe_chunk"], now_ms())
                assert job is not None
            await handlers.handle_transcribe(c, job)
            async with c.db.write() as conn:
                assert repo.finish_job(conn, job.id, "w-manual", job.attempts, "completed")
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_transcribe)   # HANDLERS は共有なのでテスト後に戻す
    # Act
    await runner.run_until_idle()
    # Assert: 作り直した merge（版 3）に両方の Chunk が入る
    d = await _detail(client)
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert done_during_merge and d["transcriptVersion"] == 3
    assert {s["chunkSequenceNo"] for s in t["segments"]} == {0, 1}


async def test_manual_stt_finishing_after_running_merge_remerges(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """受け付けた時点で実行中だった merge（消せない）が先に終わっても、その Chunk の STT の完了で merge を作り直す（§12）。"""
    # Arrange: 1 つ目の Chunk の手動 STT で作り直した merge の実行中に、2 つ目の Chunk の手動 STT を受け付ける
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 202
    real_merge = runner.handlers["merge_transcript"]
    requested = False

    async def merge_then_request(c: AppContext, merge_job: Job) -> str | None:
        nonlocal requested
        result = await real_merge(c, merge_job)
        if not requested:
            requested = True
            assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
        return result

    monkeypatch.setitem(runner.handlers, "merge_transcript", merge_then_request)
    # Act
    await runner.run_until_idle()
    # Assert: 完了済みの merge が残ったままだと、2 つ目の Chunk は版 2 の後の transcript に入らない
    d = await _detail(client)
    t = (await client.get("/v1/meetings/m-1/transcript")).json()
    assert requested and d["transcriptVersion"] == 3
    assert {s["chunkSequenceNo"] for s in t["segments"]} == {0, 1}


async def test_manual_transcribe_is_refused_unless_the_chunk_is_skipped(client: httpx.AsyncClient, ctx: AppContext, runner: JobRunner) -> None:
    await _all_skipped_meeting(client, ctx, runner)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 202
    # 2 回目：もう skipped ではない。通すと、ジョブを作れない（一意制約）まま Chunk だけ queued になり、merge が永久に止まる
    r = await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    await runner.run_until_idle()
    assert (await _detail(client))["sttStatusCounts"]["queued"] == 0
    assert (await client.post("/v1/meetings/m-1/chunks/mic/1/transcribe")).status_code == 422   # completed の Chunk も同じ
    assert (await client.post("/v1/meetings/m-1/chunks/mic/9/transcribe")).status_code == 404


async def test_manual_transcribe_is_refused_before_the_transcript_exists(client: httpx.AsyncClient) -> None:
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(30))
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 422   # 録音中
    await finalize(client, "m-1", mic=1)
    assert (await client.post("/v1/meetings/m-1/chunks/mic/0/transcribe")).status_code == 422   # transcribing（merge 前）


async def test_settings_are_validated_and_model_can_be_reset_to_auto(client: httpx.AsyncClient, ctx: AppContext) -> None:
    for bad in ({"language": "xx"}, {"sttModel": "bogus"}, {"vadSamplingRatio": 7}, {"vadSamplingRatio": -0.1}, {"llmModel": "  "}):
        r = await client.put("/v1/settings", json=bad)
        assert r.status_code == 422 and r.json()["code"] == "VALIDATION", bad
    with ctx.db.read() as conn:
        assert repo.get_settings(conn) == {}                          # 1 つも保存していない
    assert ctx.settings.language == "ja" and ctx.settings.stt_model is None
    r = await client.put("/v1/settings", json={"language": "auto", "sttModel": "tiny", "vadSamplingRatio": 0.1})
    assert r.status_code == 200 and r.json()["updated"] == ["language", "stt_model", "vad_sampling_ratio"]
    assert ctx.settings.stt_model == "tiny"
    r = await client.put("/v1/settings", json={"sttModel": ""})       # 空文字 = 指定を外して自動選定に戻す
    assert r.status_code == 200 and ctx.settings.stt_model is None
    with ctx.db.read() as conn:
        assert repo.get_settings(conn)["stt_model"] is None


async def test_exclude_failed_on_unknown_meeting_is_404(client: httpx.AsyncClient) -> None:
    r = await client.post("/v1/meetings/nope/jobs/exclude-failed")
    assert r.status_code == 404 and r.json()["code"] == "NOT_FOUND"     # 外部キー違反の 500 にしない


async def test_exclude_failed_is_refused_while_recording_and_upload_continues(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """Chunk がまだ 1 件も無い録音中の会議で通すと、merge が作られて会議が transcribed に進み、以後の Chunk の PUT が 409 になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    r = await client.post("/v1/meetings/m-1/jobs/exclude-failed")
    # Assert: 断り、ジョブを作らない。録音の保存は続けられる
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    with ctx.db.read() as conn:
        assert repo.list_jobs(conn, "m-1") == []
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 201


# ---- 会議の削除（確認項目書 DL-01） ----

def _stored_audio(ctx: AppContext) -> list[str]:
    """データディレクトリに残っている録音（退けた場所を含む）のファイル名。"""
    return sorted(p.name for p in ctx.settings.recordings_dir.rglob("*.wav"))


async def _two_chunk_meeting(client: httpx.AsyncClient) -> str:
    """録音が 2 件ある会議を作り、世代を返す。"""
    await create_meeting(client)
    for seq in range(2):
        assert (await put_chunk(client, "m-1", seq, sine_pcm(1))).status_code == 201
    return str((await client.get("/v1/meetings/m-1")).json()["generation"])


def _half_removed(path: Path) -> None:
    """途中で失敗する録音の削除（開いているファイル・権限など）。"""
    sorted(Path(path).rglob("*.wav"))[0].unlink()
    raise PermissionError(13, "in use", str(path))


@pytest.mark.parametrize("failing", ["rename", "sync", "row", "commit"])
async def test_failed_delete_keeps_every_recording_of_the_remaining_meeting(client: httpx.AsyncClient, ctx: AppContext,
                                                                            monkeypatch: pytest.MonkeyPatch, failing: str) -> None:
    """削除が失敗して会議が残るなら、録音は 1 つも欠けない。ブラウザを経ずに届いた録音（IndexedDB に保存できなかった Chunk）は手元に控えが無く、
    一部でも先に消すと、残った会議の録音を二度と直せない。もう一度の削除でやり直せる。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    rec, real_rename, real_delete = recording_dir(ctx, "m-1"), os.rename, repo.delete_meeting

    def in_use(src: Any, dst: Any) -> None:
        if Path(src) == rec:
            raise PermissionError(13, "in use", str(src))
        real_rename(src, dst)

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")

    def delete_then_break_the_commit(conn: Any, meeting_id: str) -> None:
        real_delete(conn, meeting_id)
        conn.execute("PRAGMA defer_foreign_keys = ON")              # 外部キーの検査を COMMIT まで遅らせる
        conn.execute("INSERT INTO processing_jobs (id,meeting_id,job_type,status,created_at,updated_at) VALUES ('x','gone','merge_transcript','pending',1,1)")
    # Act
    with monkeypatch.context() as m:
        if failing == "rename":
            m.setattr(os, "rename", in_use)
        elif failing == "sync":
            m.setattr(deletion, "sync_directories", broken)
        else:
            m.setattr(repo, "delete_meeting", broken if failing == "row" else delete_then_break_the_commit)
        failed = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 会議も録音も元のまま（一覧でも登録済みのまま）
    assert failed.status_code == 500 and failed.json()["code"] == "INTERNAL"
    assert (await client.get("/v1/meetings/m-1")).status_code == 200
    assert [(rec / f"mic/{seq:06d}.wav").is_file() for seq in range(2)] == [True, True]
    assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]
    # Act / Assert: やり直せば、どこにも残らない
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404 and _stored_audio(ctx) == [] and not rec.exists()


@pytest.mark.parametrize("recreated", [False, True])
async def test_delete_whose_audio_could_not_be_removed_is_finished_by_resending_it(client: httpx.AsyncClient, ctx: AppContext,
                                                                                   monkeypatch: pytest.MonkeyPatch, recreated: bool) -> None:
    """会議の行を消した後で録音を消せなければ、消せたとは返さない（500）。会議は残らず、同じ要求を送り直せば続きを消す（確認項目書 DL-01）。
    その間に同じ ID で作り直した会議の録音は消さない。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    # Act
    with monkeypatch.context() as m:
        m.setattr(shutil, "rmtree", _half_removed)
        failed = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 欠けた録音の会議を残さない
    assert failed.status_code == 500 and _stored_audio(ctx) != []
    assert (await client.get("/v1/meetings/m-1")).status_code == 404 and (await client.get("/v1/meetings")).json()["meetings"] == []
    if recreated:
        await create_meeting(client)
        assert (await put_chunk(client, "m-1", 7, sine_pcm(1))).status_code == 201
    # Act
    resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 消し終えた後の送り直しは、従来どおり 404
    assert resent.status_code == 204 and _stored_audio(ctx) == (["000007.wav"] if recreated else [])
    assert (await client.get("/v1/meetings/m-1")).status_code == (200 if recreated else 404)
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 404


def _meetings_after_power_loss(ctx: AppContext, copy_path: Path) -> int:
    """DB の本体だけ（電源断で WAL を失った状態）に残る会議の数。"""
    copy = sqlite3.connect(shutil.copyfile(ctx.settings.db_path, copy_path))
    try:
        return int(copy.execute("SELECT COUNT(*) FROM meetings").fetchone()[0])
    finally:
        copy.close()


async def test_recordings_are_removed_only_after_the_row_deletion_is_on_disk(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """録音は、会議の行の削除がディスクに残ってから消す。コミットしただけ（WAL。synchronous = NORMAL）だと、電源断で行だけが戻り、録音の無い会議が残る。"""
    # Arrange: 録音を消し始めた時点の DB の本体（電源断で WAL を失った状態）を控える。会議は、もう本体に書かれている
    generation = await _two_chunk_meeting(client)
    await ctx.db.flush()
    real_rmtree = shutil.rmtree
    assert _meetings_after_power_loss(ctx, tmp_path / "copy.sqlite") == 1
    seen: list[int] = []

    def snapshot_then_remove(path: Path) -> None:
        seen.append(_meetings_after_power_loss(ctx, tmp_path / "copy.sqlite"))
        real_rmtree(path)
    # Act
    with monkeypatch.context() as m:
        m.setattr(shutil, "rmtree", snapshot_then_remove)
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    # Assert
    assert seen == [0]


@pytest.mark.parametrize("generation", ["", ".", "..", "../recordings", "../m-1", "../../recordings/m-1"])
async def test_delete_never_uses_the_generation_header_as_a_path(client: httpx.AsyncClient, ctx: AppContext, generation: str) -> None:
    """If-Match は外部入力。退けた録音を探すときにパスへつなぐと、ほかの会議の録音やデータディレクトリを消せてしまう。"""
    # Arrange: 退けたままの録音がある
    await _two_chunk_meeting(client)
    leftover = ctx.settings.recordings_dir / deletion.DELETED_DIR / "someone-else" / "mic" / "000009.wav"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"x")
    # Act
    responses = [await client.delete(f"/v1/meetings/{meeting}", headers={"If-Match": generation}) for meeting in ("m-1", "unknown")]
    # Assert
    assert [r.status_code for r in responses] == [404, 404]
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav", "000009.wav"]


@pytest.mark.parametrize("committed", [False, True])
async def test_interrupted_delete_is_settled_at_startup(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                        committed: bool) -> None:
    """削除の途中で落ちたら、次の起動で決着させる。会議の行が残っていれば（コミットの前に落ちた）録音を戻し、消えていれば録音を消す。"""
    # Arrange: 録音を退けた後に落ちた。もう 1 つ、前から消せずに残っている録音がある
    generation = await _two_chunk_meeting(client)
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        if committed:
            repo.delete_meeting(conn, "m-1")
    stuck = ctx.settings.recordings_dir / deletion.DELETED_DIR / "00-stuck"
    (stuck / "mic").mkdir(parents=True)
    real_rmtree = shutil.rmtree

    def remove(path: Path) -> None:
        if Path(path) == stuck:
            raise PermissionError(13, "in use", str(path))
        real_rmtree(path)
    monkeypatch.setattr(shutil, "rmtree", remove)
    # Act: 1 つを消せなくても、残りを片付ける（起動を止めない）
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert
    assert _stored_audio(ctx) == ([] if committed else ["000000.wav", "000001.wav"]) and stuck.exists()
    assert (recording_dir(ctx, "m-1") / "mic/000001.wav").exists() is not committed
    if not committed:
        assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]


async def _crashed_after_committing_the_delete(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """会議の削除をコミットした後、ディスクに残す（Database.flush）前にプロセスが落ちた状態。行の削除は WAL にだけある。"""
    generation = await _two_chunk_meeting(client)
    await ctx.db.flush()
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        repo.delete_meeting(conn, "m-1")


async def test_startup_removes_recordings_only_after_the_row_deletion_is_on_disk(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path,
                                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    """起動時の後始末も、会議の行の削除がディスクに残ってから録音を消す。前のプロセスのコミットは、見えていてもディスクに残っているとは限らない。"""
    # Arrange
    await _crashed_after_committing_the_delete(client, ctx)
    assert _meetings_after_power_loss(ctx, tmp_path / "copy.sqlite") == 1
    real_rmtree = shutil.rmtree
    seen: list[int] = []

    def snapshot_then_remove(path: Path) -> None:
        seen.append(_meetings_after_power_loss(ctx, tmp_path / "copy.sqlite"))
        real_rmtree(path)
    monkeypatch.setattr(shutil, "rmtree", snapshot_then_remove)
    # Act
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert
    assert seen == [0] and _stored_audio(ctx) == []


async def test_startup_keeps_recordings_while_the_row_deletion_cannot_be_flushed(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """行の削除をディスクに残せなければ、録音を消さずに残す（起動は止めない）。次の起動で消す。"""
    # Arrange: 別の接続が前の状態を読んだままで、チェックポイントが終わらない
    await _two_chunk_meeting(client)
    reader = sqlite3.connect(ctx.settings.db_path, isolation_level=None)
    reader.execute("BEGIN")
    assert reader.execute("SELECT COUNT(*) FROM meetings").fetchone()[0] == 1
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), repo.get_meeting(conn, "m-1").generation)
        repo.delete_meeting(conn, "m-1")

    def settle() -> None:
        with ctx.db.read() as conn:
            conn.execute("PRAGMA busy_timeout = 0")
            deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Act / Assert
    try:
        settle()
        assert _stored_audio(ctx) == ["000000.wav", "000001.wav"]
    finally:
        reader.close()
    settle()
    assert _stored_audio(ctx) == []


async def _delete_that_cannot_be_put_back(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch, generation: str) -> None:
    """録音を退けた後の同期に失敗し、元へ戻す rename にも失敗した削除。会議は残り、録音は .deleted に退けたまま。"""
    rec, real_rename = recording_dir(ctx, "m-1"), os.rename

    def only_away(src: Any, dst: Any) -> None:
        if Path(dst) == rec:
            raise PermissionError(13, "in use", str(dst))
        real_rename(src, dst)

    def broken(*_args: Any) -> None:
        raise OSError(5, "Input/output error")
    with monkeypatch.context() as m:
        m.setattr(os, "rename", only_away)
        m.setattr(deletion, "sync_directories", broken)
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 500
    assert not rec.exists() and len(_stored_audio(ctx)) == 2


@pytest.mark.parametrize("then", ["restart", "delete"])
async def test_recordings_left_aside_are_recovered_after_the_directory_was_recreated(client: httpx.AsyncClient, ctx: AppContext,
                                                                                    monkeypatch: pytest.MonkeyPatch, then: str) -> None:
    """退けたまま戻せなかった録音は、その間に再送が同じ場所を作り直していても、残りを戻せる。ディレクトリごとの rename は、中身のある場所へは
    必ず失敗するので、残りの録音がいつまでも読めない。書き直された録音は、退けた方で上書きしない。"""
    # Arrange: 2 件とも退けたまま。1 件目だけを再送で書き戻す
    generation = await _two_chunk_meeting(client)
    rec = recording_dir(ctx, "m-1")
    await _delete_that_cannot_be_put_back(client, ctx, monkeypatch, generation)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 200
    repaired = (rec / "mic/000000.wav").stat().st_ino
    if then == "delete":
        # Act / Assert: 起動し直さなくても、もう一度の削除で消し終える
        assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
        assert _stored_audio(ctx) == [] and not rec.exists()
        return
    # Act: 次の起動
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Assert: 2 件とも元の場所にあり、.deleted には残らない
    assert [c["registered"] for c in (await client.get("/v1/meetings/m-1/chunks")).json()["chunks"]] == [True, True]
    assert (rec / "mic/000000.wav").stat().st_ino == repaired and (rec / "meeting.json").is_file()
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"] and not deletion.is_set_aside(ctx.settings.recordings_dir, generation)
    assert (await finalize(client, "m-1", mic=2)).status_code == 200


async def test_recordings_are_put_back_under_a_parent_that_does_not_exist_yet(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """戻す先の親ディレクトリが無ければ作る。Phase 3 は録音を利用者ごとの場所（recordings/local/…）へ移すので、移行の前に落ちた削除を戻す時点では、まだ無い。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
    moved = ctx.settings.recordings_dir / "local" / "m-1"
    # Act
    with ctx.db.read() as conn:
        deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda _m: moved)
    # Assert
    assert (moved / "mic/000001.wav").is_file() and not deletion.is_set_aside(ctx.settings.recordings_dir, generation)


async def test_startup_continues_when_set_aside_recordings_cannot_be_listed(client: httpx.AsyncClient, ctx: AppContext, monkeypatch: pytest.MonkeyPatch,
                                                                            caplog: pytest.LogCaptureFixture) -> None:
    """退けた録音の一覧を読めなくても（権限など）、起動を止めず、消さずに記録して次の起動に回す。削除の要求では、読めないことを「無い」とみなさない。"""
    # Arrange: 会議の行は消えていて、録音だけが退けたまま
    generation = await _two_chunk_meeting(client)
    async with ctx.db.write() as conn:
        deletion.set_aside(ctx.settings.recordings_dir, recording_dir(ctx, "m-1"), generation)
        repo.delete_meeting(conn, "m-1")
    real_iterdir = Path.iterdir

    def unreadable(path: Path) -> Any:
        if path.name == deletion.DELETED_DIR:
            raise PermissionError(13, "Permission denied", str(path))
        return real_iterdir(path)

    def settle() -> None:
        with ctx.db.read() as conn:
            deletion.settle_deletions(conn, ctx.settings.recordings_dir, lambda m: recording_dir(ctx, m.id))
    # Act
    with monkeypatch.context() as m:
        m.setattr(Path, "iterdir", unreadable)
        settle()
        resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert _stored_audio(ctx) == ["000000.wav", "000001.wav"] and any(r.exc_info for r in caplog.records)
    assert resent.status_code == 500
    settle()
    assert _stored_audio(ctx) == []


async def test_delete_refuses_a_linked_recordings_directory(client: httpx.AsyncClient, ctx: AppContext, tmp_path: Path) -> None:
    """会議の録音のディレクトリがリンクなら、会議を残して断る。rmtree はリンクを消さないので、行だけを消すと録音が残り続ける。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    rec, elsewhere = recording_dir(ctx, "m-1"), tmp_path / "elsewhere"
    rec.rename(elsewhere)
    _link_directory(rec, elsewhere)
    # Act
    r = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert
    assert r.status_code == 500 and (await client.get("/v1/meetings/m-1")).status_code == 200
    assert len(list(elsewhere.rglob("*.wav"))) == 2 and rec.is_symlink()


async def test_delete_of_a_meeting_without_recordings_succeeds(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """録音のディレクトリが既に無ければ、消せたものとして扱う。"""
    # Arrange
    generation = await _two_chunk_meeting(client)
    shutil.rmtree(recording_dir(ctx, "m-1"))
    # Act / Assert
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    assert (await client.get("/v1/meetings/m-1")).status_code == 404


async def test_delete_resent_after_recreation_keeps_the_new_recording(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """削除の応答が失われて送り直した DELETE は、その間に同じ ID で作り直した会議を消さない。会議 ID だけでは、消してよい会議かを見分けられない。"""
    # Arrange: 前の会議を削除し（応答は失われた）、同じ ID で録音をやり直す
    await create_meeting(client)
    generation = (await client.get("/v1/meetings/m-1")).json()["generation"]
    assert (await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})).status_code == 204
    await create_meeting(client)
    assert (await put_chunk(client, "m-1", 0, sine_pcm(1))).status_code == 201
    # Act
    resent = await client.delete("/v1/meetings/m-1", headers={"If-Match": generation})
    # Assert: 前の会議は既に無い（404）。作り直した会議と録音は残る
    assert resent.status_code == 404 and resent.json()["code"] == "NOT_FOUND"
    detail = (await client.get("/v1/meetings/m-1")).json()
    assert detail["generation"] != generation and (recording_dir(ctx, "m-1") / "mic/000000.wav").exists()
    listed = (await client.get("/v1/meetings")).json()["meetings"]
    assert [m["generation"] for m in listed] == [detail["generation"]]


async def test_delete_requires_the_generation(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """世代の無い削除は断る（無条件の削除にしない）。通すと、送り直した削除が作り直した会議を消す。"""
    # Arrange
    await create_meeting(client)
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    # Act
    missing = await client.delete("/v1/meetings/m-1")
    empty = await client.delete("/v1/meetings/m-1", headers={"If-Match": ""})
    # Assert
    assert missing.status_code == 428 and missing.json()["code"] == "VALIDATION"
    assert empty.status_code == 404
    assert (recording_dir(ctx, "m-1") / "mic/000000.wav").exists()
    assert (await client.get("/v1/meetings/m-1")).status_code == 200


# ---- 大文字小文字だけが違う会議 ID（録音のディレクトリを共有しうる） ----

@pytest.mark.parametrize("directory", ["present", "missing"])
async def test_create_rejects_an_id_that_differs_only_in_case(client: httpx.AsyncClient, ctx: AppContext, directory: str) -> None:
    """大文字小文字を区別しないファイルシステム（macOS・Windows の既定）では、同じ録音のディレクトリになる。既にある会議のディレクトリがまだ無くても断る。"""
    # Arrange: 区別するファイルシステムでは、2 つの ID が同じディレクトリを指す形をシンボリックリンクで再現する
    await create_meeting(client, "m-1")
    rec, shared = recording_dir(ctx, "m-1"), recording_dir(ctx, "M-1")
    if not shared.exists():
        _link_directory(shared, rec)
    if directory == "missing":
        shutil.rmtree(rec)
    body = {"title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 48000, "consentConfirmedAt": 1}
    # Act
    other = await client.post("/v1/meetings", json={"meetingId": "M-1", **body})
    same = await client.post("/v1/meetings", json={"meetingId": "m-1", **body})
    # Assert: 同じ ID の再送は従来どおり冪等
    assert other.status_code == 422 and other.json()["code"] == "VALIDATION"
    assert same.status_code == 200
    assert [m["meetingId"] for m in (await client.get("/v1/meetings")).json()["meetings"]] == ["m-1"]


async def test_create_accepts_a_case_variant_that_has_its_own_directory(client: httpx.AsyncClient, ctx: AppContext,
                                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    """大文字小文字を区別するファイルシステムでは、録音のディレクトリが別になるので断らない（Phase 1 と同じく 2 つの会議になる）。"""
    # Arrange: 区別しないファイルシステムで走らせても、2 つのパスを別の実体として扱わせる
    await create_meeting(client, "m-1")
    monkeypatch.setattr(os.path, "samefile", lambda _a, _b: False)
    body = {"title": "t", "sessionStartEpochMs": 0, "nativeSampleRate": 48000, "consentConfirmedAt": 1}
    # Act
    other = await client.post("/v1/meetings", json={"meetingId": "M-1", **body})
    # Assert
    assert other.status_code == 201
    assert {m["meetingId"] for m in (await client.get("/v1/meetings")).json()["meetings"]} == {"m-1", "M-1"}


async def test_delete_does_not_remove_recordings_shared_with_another_meeting(client: httpx.AsyncClient, ctx: AppContext) -> None:
    """作成の検査より前からある組（Phase 1 の DB の行など）でも、片方の削除がもう片方の録音を消さない。"""
    # Arrange: 2 つの ID が同じディレクトリを指す。大文字小文字を区別するファイルシステムではシンボリックリンクで再現する
    await create_meeting(client, "m-1")
    await put_chunk(client, "m-1", 0, sine_pcm(1))
    async with ctx.db.write() as conn:
        assert repo.insert_meeting(conn, repo.get_meeting(conn, "m-1").model_copy(update={"id": "M-1"}))
    rec, shared = recording_dir(ctx, "m-1"), recording_dir(ctx, "M-1")
    if not shared.exists():
        _link_directory(shared, rec)
    # Act
    r = await delete_meeting(client, "M-1")
    # Assert: 断り、どちらの会議も録音も残す
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION"
    assert (rec / "mic/000000.wav").exists()
    assert (await client.get("/v1/meetings/M-1")).status_code == 200


# ---- ノートの楽観ロック（基本設計 §14：If-Match は必須） ----

async def test_notes_of_a_recreated_meeting_do_not_accept_a_revision_of_the_deleted_one(client: httpx.AsyncClient) -> None:
    """削除して同じ ID で作り直した会議のノートは、消した会議が使った revision を使わない。使うと、消した会議で待っていた保存が一致して上書きする。"""
    # Arrange: revision 2 まで進めて削除する。ノートを作らないまま、もう一度削除しても忘れない
    async def save(json: object, revision: int) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": json}, headers={"If-Match": str(revision)})
    await create_meeting(client)
    for revision in range(2):
        assert (await save(["前の会議"], revision)).json()["revision"] == revision + 1
    for _ in range(2):
        assert (await delete_meeting(client, "m-1")).status_code == 204
        await create_meeting(client)
    empty = (await client.get("/v1/meetings/m-1/notes")).json()
    assert empty["blocknoteJson"] is None and empty["revision"] == 4       # 使った番号（0〜2）の次の 3 は、間に作り直した会議のもの
    # Act: 作り直した会議のノートを作った後に、前の会議の保存が届く
    created = await save(["作り直した会議"], 4)
    stale = [(await save(["前の会議の保存"], revision)).status_code for revision in (0, 1, 2, 3)]
    # Assert
    assert created.status_code == 200 and created.json()["revision"] == 5
    assert stale == [409, 409, 409, 409]
    assert (await client.get("/v1/meetings/m-1/notes")).json()["blocknoteJson"] == ["作り直した会議"]
    assert (await save(["続き"], 5)).json()["revision"] == 6


async def test_notes_of_a_deleted_meeting_do_not_expose_the_next_revision(client: httpx.AsyncClient) -> None:
    """会議が無ければ、ノートの読み取りも 404。控えた番号を返すと、消した会議の画面がそれを自分の revision とみなし、同じ ID で作り直した会議の
    最初のノートとして保存できてしまう。"""
    # Arrange / Act
    await create_meeting(client)
    assert (await delete_meeting(client, "m-1")).status_code == 204
    gone, unknown = await client.get("/v1/meetings/m-1/notes"), await client.get("/v1/meetings/unknown/notes")
    # Assert: 作り直した会議には、控えた番号を従来どおり返す
    assert [(r.status_code, r.json()["code"]) for r in (gone, unknown)] == [(404, "NOT_FOUND")] * 2
    await create_meeting(client)
    assert (await client.get("/v1/meetings/m-1/notes")).json()["revision"] == 1


@pytest.mark.parametrize("value", [2**63, -(2**63) - 1, 10**30])
async def test_numbers_beyond_the_database_integers_are_rejected(client: httpx.AsyncClient, value: int) -> None:
    """SQLite の整数（64 ビット）に収まらない番号は 422。そのまま渡すと OverflowError で 500 になる。"""
    # Arrange
    await create_meeting(client)
    # Act
    responses = [await client.get("/v1/meetings/m-1/summary", params={"version": value}),
                 await client.post(f"/v1/meetings/m-1/chunks/mic/{value}/transcribe"),
                 await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": [], "lastAppliedSummaryVersion": value}, headers={"If-Match": "0"})]
    # Assert
    assert [(r.status_code, r.json()["code"]) for r in responses] == [(422, "VALIDATION")] * 3
    # 収まる番号は、無ければ従来どおり 404
    assert (await client.get("/v1/meetings/m-1/summary", params={"version": 2**63 - 1})).status_code == 404
    assert (await client.get("/v1/meetings/m-1/summary")).status_code == 404


@pytest.mark.parametrize("stale_first", [True, False], ids=["stale-save-first", "new-save-first"])
async def test_first_save_of_a_deleted_meeting_does_not_enter_its_replacement(client: httpx.AsyncClient, stale_first: bool) -> None:
    """ノートを一度も保存しないまま削除した会議の最初の保存（If-Match: 0）は、作り直した会議のノートにならない。どちらが先に届いても同じ。"""
    # Arrange: どちらの画面も、ノートがまだ無い状態で revision を読んでいる
    async def save(json: object, revision: int) -> httpx.Response:
        return await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": json}, headers={"If-Match": str(revision)})

    async def revision() -> int:
        value = (await client.get("/v1/meetings/m-1/notes")).json()["revision"]
        assert isinstance(value, int)
        return value
    await create_meeting(client)
    old = await revision()
    assert (await delete_meeting(client, "m-1")).status_code == 204
    await create_meeting(client)
    new = await revision()
    # Act
    sends = [("前の会議", old), ("作り直した会議", new)]
    results = {text: (await save([text], rev)).status_code for text, rev in (sends if stale_first else reversed(sends))}
    # Assert: 初めて作った会議の revision は従来どおり 0
    assert old == 0 and new != old
    assert results == {"前の会議": 409, "作り直した会議": 200}
    assert (await client.get("/v1/meetings/m-1/notes")).json()["blocknoteJson"] == ["作り直した会議"]



@pytest.mark.parametrize(("if_match", "status"), [
    (None, 428),                                     # 付け忘れ
    ("", 422), ('"1"', 422), ("*", 422), ("-1", 422), ("1.0", 422),
    (b"\xb2", 422),                                  # 「²」。str.isdigit() は通すが int() は受けない
    ("9" * 5000, 422),                               # int() の桁数の上限を超える
], ids=["missing", "empty", "quoted", "any", "negative", "decimal", "superscript", "too-long"])
async def test_notes_put_requires_a_revision(client: httpx.AsyncClient, if_match: str | bytes | None, status: int) -> None:
    """If-Match が無い・revision として読めない保存は、無条件の上書きにせず断る。通すと、別の画面の新しい保存を 409 なしで消す。"""
    # Arrange: revision 1 のノート
    await create_meeting(client)
    saved = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["保存済み"]}, headers={"If-Match": "0"})
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["上書き"]},
                         headers={} if if_match is None else {"If-Match": if_match})
    # Assert
    assert r.status_code == status and r.json()["code"] == "VALIDATION"
    notes = (await client.get("/v1/meetings/m-1/notes")).json()
    assert notes["blocknoteJson"] == ["保存済み"] and notes["revision"] == 1


@pytest.mark.parametrize(("sent", "stored"), [({}, 2), ({"lastAppliedSummaryVersion": None}, None), ({"lastAppliedSummaryVersion": 3}, 3)],
                         ids=["omitted", "null", "number"])
async def test_notes_put_distinguishes_null_from_an_omitted_summary_version(client: httpx.AsyncClient, sent: dict[str, int | None],
                                                                            stored: int | None) -> None:
    """反映した要約の版は、省略なら前の値のまま、null なら消す。null を省略と同じに扱うと、要約を反映していない内容に置き換えても前の版が残る。"""
    # Arrange: 要約の版 2 を反映したノート
    await create_meeting(client)
    first = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["要約入り"], "lastAppliedSummaryVersion": 2}, headers={"If-Match": "0"})
    assert first.json()["lastAppliedSummaryVersion"] == 2
    # Act
    r = await client.put("/v1/meetings/m-1/notes", json={"blocknoteJson": ["書き直し"], **sent}, headers={"If-Match": "1"})
    # Assert
    assert r.status_code == 200 and r.json()["lastAppliedSummaryVersion"] == stored
    assert (await client.get("/v1/meetings/m-1/notes")).json()["lastAppliedSummaryVersion"] == stored
```

## 23.9 テストと基本設計 §26 の対応

| 基本設計 §26 の項目 | テスト |
| --- | --- |
| faster-whisper 正常処理 | `test_full_pipeline_with_silent_chunk` |
| モデルを落とすのは、メモリ不足・確保の失敗を名指しするエラーと、Python の `MemoryError` だけ（§3・§11） | `test_only_memory_errors_lower_the_model`、`test_python_memory_error_is_oom_whatever_it_says`、`test_provider_classifies_load_errors` |
| GPU OOM retry + ダウングレード | `test_oom_downgrades_model_per_meeting`、`test_downgrade_advances_updated_at_of_the_waiting_jobs_it_changes`、`test_two_jobs_failing_with_oom_on_the_same_model_downgrade_once`、`test_downgrade_starts_from_the_model_that_ran_out_of_memory`、`test_downgrade_does_not_move_waiting_jobs_to_a_larger_model`、`test_two_manual_jobs_failing_with_oom_on_the_same_model_downgrade_once`（`model_name` の無い手動 STT）、`test_oom_on_a_smaller_model_does_not_move_the_retry_to_a_larger_one`、`test_downgrade_skips_models_that_are_not_installed`、`test_provider_loads_on_the_requested_device_and_keeps_one_model`、OOM 以外で待機に戻ったジョブも落とした後のモデルで走ることは `test_job_running_during_a_downgrade_uses_the_smaller_model_next_time`・`test_leasing_does_not_move_a_job_to_a_larger_model`、落とす前から走っていたジョブの完了が元に戻さないことは `test_finished_job_does_not_undo_a_downgrade_made_while_it_ran` |
| ワーカークラッシュ → Sweeper → 再 lease | `test_sweeper_recovers_expired_lease_and_ignores_stale_owner`、`test_pool_is_rebuilt_after_a_worker_crash`、`test_pool_is_rebuilt_after_a_timeout` |
| 落ち続けるジョブを永久に実行しない（lease 切れの回数上限） | `test_sweeper_fails_job_whose_lease_keeps_expiring` |
| 回数切れでも、会議が落とした後のモデルをまだ試していなければ続ける。小さいモデルが無くなれば `failed`（§13.2・§14） | `test_last_attempt_still_tries_the_smaller_model_a_peer_selected`、`test_manual_job_timing_out_on_its_last_attempt_tries_the_smaller_model`、`test_exhausted_job_fails_once_there_is_no_smaller_model_left`、`test_lease_expiry_on_the_smaller_model_fails_the_exhausted_job`、`test_unreadable_audio_is_not_retried_on_a_smaller_model`。手動 STT の lease 切れは、試行が控えたモデルで比べる：`test_manual_job_lost_with_its_worker_tries_the_smaller_model`、`test_manual_job_lost_before_choosing_a_model_is_not_judged_by_the_previous_attempt`、`test_manual_job_uses_the_newly_selected_model_after_its_worker_was_lost` |
| 合成の途中で落ちた要約は、控えた版から transcript が進んでいれば回数切れでも failed にせず戻す。版が同じ・控える前に落ちたときは回数を数える（§14・§12.7） | `test_sweep_requeues_expired_summary_only_when_transcript_advanced` |
| 要約をコミットした後・`finish_job` の前に落ちた試行は、版が進んでいても回数切れでも回収しない（作り直さず、failed にもしない。§14・§12.7 `repo.mark_job_committed`） | `test_committed_summary_is_not_requeued_when_transcript_advanced_before_lease_expired`、`test_sweeper_keeps_meeting_completed_by_summary_before_lease_expired`、完了のイベントは `test_committed_summary_publishes_completion_even_when_finish_job_raises` |
| 書き込みをコミットした後・`finish_job` の前に落ちた merge は回収しない（版を進めず、要約まで終えた会議を `transcribed` に戻さず、failed にもしない。§14 `repo.mark_job_committed`） | `test_committed_merge_is_not_recovered_and_does_not_reopen_the_meeting`、完了のイベントは `test_committed_merge_publishes_completion_even_when_finish_job_raises` |
| merge が書き込みをコミットした後・`finish_job` の前に落ちても、その後に終わった撮り直しは作り直した merge が公開する。書き込みの前に failed になった merge の実行中に置いた撮り直しも、作り直した merge が公開する（同じミリ秒でも）。落ち続ける merge は際限なく作り直さない（§12 `rerun_merge_for_staged`） | `test_committed_merge_expiring_after_staged_retry_schedules_followup_merge`、`test_merge_failing_without_commit_is_not_recreated_endlessly`、`test_failed_merge_replaced_for_staged_retry_still_publishes_its_failure`（Runner の失敗で消した failed の行も流す） |
| 最後の Chunk を無音と記録した後に VAD が回数切れで failed になっても、merge を作って会議を進める（§14） | `test_vad_expiring_after_its_committed_result_still_schedules_the_merge`、結果を書く前の失敗では作らないことは `test_vad_or_merge_failure_keeps_meeting_transcribing_until_retry` |
| 常駐ループと lease の延長が 1 周の失敗で終わらない | `test_runner_loop_survives_failed_iteration`、`test_sweeper_loop_survives_failed_iteration`、`test_heartbeat_keeps_renewing_after_a_failed_renewal` |
| invalid audio no-retry | `test_failed_chunk_blocks_until_excluded`、`test_retry_decisions` |
| duplicate job / duplicate segment | `test_lease_is_exclusive`、`test_list_and_finalize`（finalize 冪等） |
| DLQ = failed + 再試行 | `test_retry_failed_job_via_api`、`test_failed_chunk_blocks_until_excluded` |
| 録音を読めずに `failed` になった VAD・STT は、再 PUT の修復で待機に戻る（除外した STT は戻さない。Runner の記録の前の修復も、試行が落ちたときの修復も拾う。§14・§21.2） | `test_repair_restarts_the_job_that_failed_on_missing_audio`、`test_repair_does_not_restart_an_excluded_job`、`test_repair_between_the_missing_mark_and_the_failure_record_restarts_the_job`、`test_repair_resumes_the_meeting_when_the_failing_worker_was_interrupted`、落ちた試行の STT も除外できることは `test_unreadable_chunk_can_be_excluded_when_the_failing_worker_was_interrupted`、除外を戻さないことは `test_exclusion_before_the_failure_record_is_kept`、失敗のイベントは `test_unreadable_job_publishes_its_failure_even_when_finish_job_raises` |
| STT の結果をコミットした後・`finish_job` の前に落ちた試行は、回数切れでも回収せず、merge を止めない（§14） | `test_committed_transcribe_is_not_recovered_and_does_not_block_the_merge`、完了のイベントは `test_committed_transcribe_publishes_completion_even_when_finish_job_raises` |
| Overlap は、前の Chunk の終わりが今の Chunk の始まりと一致するときだけ付ける（§16.4） | `test_transcribe_overlaps_only_with_audio_that_ends_where_the_chunk_starts` |
| 作り直したジョブの番号（`creation_seq`）は、消した前のジョブより必ず大きい（§21.4） | `test_recreated_job_gets_a_larger_creation_seq` |
| ジョブの `updated_at` は、時計が戻っても遷移のたびに必ず進む（§8・§21.4） | `test_every_job_transition_advances_updated_at_when_the_clock_goes_back` |
| Structured Output / sourceSegmentIds / assignee 検出 | `test_validate_stage3_to_7`、`test_synthesize_single_window_retries_schema_once` |
| 短縮 ID は行に出した形とだけ解決し（衝突しても元の行に戻る・切り詰めない）、重複は採用した項目とだけ比べる（基本設計 §11.5・§12.5 段 3・段 6） | `test_colliding_segment_refs_resolve_to_their_own_line`、`test_nonexistent_full_id_is_not_resolved_by_its_prefix`、`test_rejected_item_does_not_suppress_a_later_valid_duplicate` |
| 担当者は、quote に名前として現れるときだけ通す（ラテン文字の名前は語の境目で比べ、「token」の中の「Ken」・「in a」の「Ina」では通さない。日本語は部分文字列で比べ、「田中さん」の「田中」は通す。基本設計 §12.5 段 4） | `test_assignee_must_appear_as_a_name_in_the_quote` |
| 期限は quote に同じ期限表現があるときだけ通す（quote の別の相対表現・日付への換算・別の日付の部品の寄せ集め・文の終わり（「。」「！」「？」と英語の「.」）をまたいだ部品の寄せ集め・年や元号の違う同じ月日・年度と月日が別の句にあるもの・タイムゾーンの違う（または `quote` に無い）時刻・別の週の同じ曜日・時刻や時間帯（午前／午後）の違う同じ日では通さない。「5 p.m.」と「5pm」は同じ時刻とみなす。基本設計 §12.5 段 5） | `test_deadline_needs_the_same_expression_in_quote`、`test_today_and_yesterday_are_part_of_the_time_expression`、`test_english_day_and_japanese_time_are_one_expression`、`test_japanese_today_and_yesterday_are_part_of_the_time_expression`、`test_colon_time_keeps_the_japanese_meridiem`、`test_dotted_am_pm_is_the_same_time_expression`、`test_compound_deadline_is_not_matched_by_its_part`、`test_deadline_is_not_assembled_from_parts_of_other_dates`、`test_deadline_year_must_match_the_quote`、`test_deadline_absolute_year_joined_with_no_must_match_the_quote`、`test_deadline_relative_year_must_match_the_quote`、`test_deadline_standalone_relative_year_must_match_the_quote`、`test_deadline_fiscal_year_must_be_attached_to_the_date_in_the_quote`、`test_deadline_time_zone_must_match_the_quote`、`test_deadline_era_must_match_the_quote`、`test_week_and_weekday_are_matched_as_a_pair`、`test_english_week_phrases_are_not_matched_as_fragments`、`test_slash_date_keeps_the_separator_before_a_time`、`test_japanese_time_of_day_is_part_of_the_deadline_expression`、`test_deadline_expression_does_not_cross_sentence_end`、`test_english_deadline_does_not_cross_sentence_end`、`test_deadline_expression_within_a_sentence_ignores_commas` |
| 段 3a (4) は語彙の重なりで含意は見ない（quote と矛盾する claim も通る既知の制限） | `test_claim_contradicting_its_quote_passes_as_known_limitation` |
| 反映した要約の版は、`null` で消し、省略で残す（§21.3） | `test_notes_put_distinguishes_null_from_an_omitted_summary_version` |
| STT の再実行の途中で受け付けた要約の再生成は、再実行の merge の後に 1 回だけ走る（会議は `transcribing` のまま。前の版は読める。§14） | `test_summary_regeneration_waits_for_an_unfinished_rerun` |
| 要約の実行中は再生成を断り、STT との排他を保つ。再試行を待っている要約は、すぐに始める（§21.3） | `test_regenerate_is_refused_while_the_summary_is_running`、`test_regenerate_restarts_a_summary_that_waits_for_its_retry` |
| AI 再生成 / Manual Notes 保護（revision の無い保存・削除した会議の revision で上書きしない） | `test_regenerate_creates_new_version_and_keeps_notes`、`test_notes_put_requires_a_revision`、`test_notes_of_a_recreated_meeting_do_not_accept_a_revision_of_the_deleted_one`、`test_first_save_of_a_deleted_meeting_does_not_enter_its_replacement`（前の会議の保存が先でも後でも） |
| 日本語の長い会議でも、要約の要求が `num_ctx` から出力の分を除いた残りに収まる。トークンの見積もりは実際のトークナイザを下回らない（§19.5 `estimate_tokens`） | `test_japanese_windows_leave_room_for_the_output`、`test_token_estimate_is_not_below_real_tokenizers` |
| Reduce の要求も指示文を含めて予算に収め、段階を分けても、LLM を通さずにつないでも、根拠を失わない（§19.5） | `test_reduce_requests_stay_within_the_context_budget`、`test_reduce_prompt_asks_to_keep_every_piece_of_evidence` |
| スキーマ不一致の再生成は 1 回だけ（ジョブの再試行を重ねない。基本設計 §9.4） | `test_schema_failure_is_regenerated_only_once`、`test_synthesize_schema_failure_twice_raises` |
| 曜日・相対の日と月日の日付を並べた期限（「Friday 11/20」「金曜11/20」）は、quote でもその 2 つが並んでいるときだけ通す（語順・区切りは問わない。基本設計 §12.5 段 5） | `test_weekday_and_numeric_date_must_be_paired_in_the_quote` |
| 期限表現として切り出せない日付（月名・序数）が残る期限は、曜日が同じでも日付が違えば通さない（基本設計 §12.5 段 5） | `test_shared_weekday_does_not_hide_a_different_calendar_date`、略記の曜日は `test_abbreviated_weekday_must_match_the_quote` |
| 数字・日本語の日付と時刻の間の「at」の有無を問わず 1 つの表現として比べる（基本設計 §12.5 段 5） | `test_numeric_date_and_time_joined_by_at_are_one_expression` |
| Ollama 停止中に transcript まで完了 | `test_ollama_outage_leaves_transcribed_then_completes`、`test_summary_runs_once_ollama_is_started_after_the_server`、`test_ollama_without_models_is_model_missing`、予算に収まるモデルが無いときの待機の理由は `test_summary_waiting_for_a_model_that_fits_says_so`、形の違う応答も待つことは `test_ollama_malformed_response_is_unreachable`、形の違う一覧を「モデルが無い」にしないことは `test_ollama_malformed_inventory_is_not_an_empty_one` |
| ハードウェア区分と実行デバイス（Apple Silicon は CPU の int8） | `test_apple_silicon_runs_whisper_on_cpu_int8`、`test_cuda_keeps_tier_compute_type_and_small_gpu_uses_the_gpu`、`test_cpu_only_and_forced_model_follow_the_backend` |
| LLM は大きさの表記の全体で、メモリの予算内から選び、STT と重ねるかは選んだ LLM の目安で決める（起動時・選び直しのどちらでも） | `test_llm_size_is_matched_as_a_whole_token`、`test_automatic_llm_selection_stays_within_the_memory_budget`、`test_startup_and_refresh_select_the_llm_with_the_same_budget`、`test_concurrency_follows_the_selected_llm`、STT はワーカーの本数分を引く `test_overlap_counts_every_resident_stt_worker`、区分外の STT の指定は `test_forced_stt_outside_the_tier_keeps_a_memory_estimate`・`test_forced_large_stt_is_not_overlapped_beyond_the_vram_budget`、注意書き（§19.6）は `test_llm_caveats_match_the_size_as_a_whole_token` |
| サーバー VAD の音声区間の集計（基本設計 §13.1） | `test_voiced_windows_count_whole_runs`、最後の短い窓は `test_last_partial_window_counts_only_its_audio`・`test_silero_reads_the_last_partial_window`（後者は numpy が要る） |
| LLM の応答の上限は、GPU の無い区分だけ 1,800 秒（基本設計 §12.2） | `test_llm_read_timeout_follows_the_tier` |
| 起動時の照合は、イベントループの外で専用の枠を使って読み、止まれば打ち切ってその会議を `finalized` のまま残す（§14） | `test_resume_finalized_checks_files_off_the_event_loop_and_skips_stalled_reads`、`test_resume_finalized_stops_starting_reads_when_its_slots_are_stalled` |
| モデル未配置で待機 → 配置後に再開 | `test_transcribe_runs_once_a_model_is_placed_after_the_server`、`test_download_result_is_visible_and_reselects_the_model` |
| モデル取得の allowlist（外向き通信の唯一の例外） | `test_download_checks_the_redirect_target_before_requesting_it`、`test_download_follows_the_hf_cdn_redirect`、`test_whisper_files_per_model`、`test_download_failure_is_reported_not_lost`、取得の後の選び直しの失敗は `test_download_finishes_even_if_the_reselection_fails` |
| 取り直しに失敗しても配置済みのモデルを残し、そろったときだけディレクトリごと置き換える（§10.2） | `test_failed_download_keeps_the_installed_model_unchanged`、`test_completed_download_replaces_the_whole_model`、`test_model_whose_publication_cannot_be_synced_is_rolled_back`、`test_interrupted_publication_is_settled` |
| 読み込みの間はモデルを置き換えず、置き換えの間は読み込みを待たせる（§10.3） | `test_model_is_not_replaced_while_it_is_being_loaded`、`test_model_load_started_during_the_replacement_waits_for_it` |
| 登録済みの録音を書き込みロックの中で照合する読み取りが止まったら、上限で打ち切ってロックを手放し、`500` を返す（成功も書き戻しもしない。§21.2 `_recheck_under_lock`） | `test_stalled_recheck_of_a_chunk_registered_while_waiting_releases_the_write_lock` |
| 書き込みロックの中の録音の有無の確かめ直しとディレクトリの同期も、止まったら打ち切って `500` を返す（行・会議・ジョブを変えない。会議の登録の再送の同期も同じで、正常な再送が重なっても枠は足りる。§21.2 `_sync_stored`） | `test_stalled_storage_does_not_hold_the_write_lock_or_acknowledge`、`test_parallel_reregistrations_do_not_run_out_of_sync_workers` |
| ハンドラが作ったジョブのイベントは、コミットの後に DB を読まずに流す。配信に失敗しても、コミット済みのジョブを再試行しない（§13・§20） | `test_created_job_is_published_without_reading_after_the_commit`、`test_failed_notification_does_not_rerun_a_committed_job` |
| 保存とモデルの取得は、内容とディレクトリを同期してから成功を返す（やり直しも同じ。§10・§21.2） | `test_atomic_write_syncs_the_directories_after_the_rename`、`test_atomic_write_propagates_directory_sync_failures`、`test_download_is_synced_before_and_after_it_is_published`、`test_failed_download_sync_leaves_nothing_published_and_can_be_retried`、`test_download_whose_directory_sync_fails_is_not_shown_as_installed`、`test_resend_does_not_succeed_until_the_directories_are_synced`、`test_put_of_a_chunk_registered_while_waiting_syncs_before_success`、確定は `test_finalize_does_not_verify_audio_until_its_directories_are_synced` |
| SSE の長時間接続（keepalive） | `test_sse_stream_survives_keepalive` |
| 購読のキューがあふれたら接続を閉じ、つなぎ直しの補完に任せる（§13.1・§21.5） | `test_event_broker_ends_the_subscription_when_the_queue_overflows`、`test_event_broker_subscribe_delivers_and_stops_after_overflow`、`test_sse_stream_closes_when_the_subscriber_falls_behind` |
| ハンドラ・完了処理で作った transcribe・merge・要約と、再試行・除外・要約の再生成・手動 STT で変えたジョブを、コミットの後に流す。STT の再実行では、作り直したジョブの全件と戻した会議の状態を流す | `test_runner_publishes_job_events`、`test_created_merge_job_is_published_while_pending`、`test_vad_publishes_the_transcribe_job_it_creates`、`test_created_summary_job_is_published_while_pending`、`test_retry_publishes_the_pending_job`、`test_exclude_failed_publishes_every_changed_job`、`test_regenerate_publishes_the_queued_summary_after_commit`、`test_manual_transcribe_publishes_the_queued_job_after_commit`、`test_rerun_publishes_the_replaced_jobs_and_the_new_status_after_commit` |
| Runner と Sweeper は流す job・meeting_status を書き込みトランザクションの中で確定し、コミットの後に読み直さない（読み直しの失敗でハンドラが止まらず、イベントも落ちない。§13・§14） | `test_runner_publishes_job_events_without_reading_after_commit`、`test_sweeper_publishes_recovered_jobs_without_reading_after_commit` |
| 無音 Chunk のサンプリング STT（既定は回さない。判定は Chunk の ID で決まり、発話があれば `vad_false_negative` に数える。基本設計 §13.2） | `test_sampling_ratio_sends_silent_chunks_to_stt`、`test_sampling_is_decided_by_the_chunk_id` |
| VAD false negative の手動 STT（merge の実行中に受け付け・完了しても、作り直した merge が入れる） | `test_manual_transcribe_of_skipped_chunk_reaches_the_transcript`、`test_manual_transcribe_is_refused_unless_the_chunk_is_skipped`、`test_manual_transcribe_is_refused_before_the_transcript_exists`、`test_manual_stt_committed_during_merge_schedules_followup_merge`、`test_manual_stt_finishing_after_running_merge_remerges` |
| 手動 STT（再実行）は公開中の segments を merge まで残し、新しい結果だけに入れ替える。STT に失敗して除外した Chunk は前の行を残して gap にせず、VAD が無音にした Chunk の前の行は消す（§12 `request_rerun_stt`・`on_vad_completed`、§18 `render_lines`） | `test_rerun_keeps_published_transcript_until_its_merge_replaces_it`、`test_rerun_keeps_previous_rows_of_chunk_whose_stt_failed_and_was_excluded`、`test_rerun_drops_previous_rows_of_chunk_that_vad_now_finds_silent`、`test_rerun_before_merge_drops_unmerged_rows_of_chunk_that_vad_now_finds_silent` |
| transcript は今の版だけを返し、残っていない版は 404 にする（§21.3） | `test_transcript_of_a_version_that_is_not_kept_is_rejected` |
| 録音中の操作が保存を止めない | `test_rerun_is_refused_while_recording_and_upload_continues`、`test_rerun_rejects_a_model_that_is_not_installed`、`test_exclude_failed_is_refused_while_recording_and_upload_continues` |
| 会議の削除は、行の削除がディスクに残ってから録音を消す。途中で失敗しても、残った会議の録音は 1 つも欠けない。録音を消し終えなければ 500 で、送り直しか次の起動で続きを消す（§10.4・§21.3、確認項目書 DL-01）。起動時も、行の削除をディスクに残してから消し、残せなければ消さない。送り直した削除は、作り直した会議を消さず、`If-Match` の値をパスに使わない | `test_failed_delete_keeps_every_recording_of_the_remaining_meeting`、`test_delete_whose_audio_could_not_be_removed_is_finished_by_resending_it`、`test_recordings_are_removed_only_after_the_row_deletion_is_on_disk`、`test_interrupted_delete_is_settled_at_startup`、`test_startup_removes_recordings_only_after_the_row_deletion_is_on_disk`、`test_startup_keeps_recordings_while_the_row_deletion_cannot_be_flushed`、`test_delete_never_uses_the_generation_header_as_a_path`、`test_delete_refuses_a_linked_recordings_directory`、`test_delete_of_a_meeting_without_recordings_succeeds`、`test_delete_resent_after_recreation_keeps_the_new_recording`、`test_delete_requires_the_generation` |
| 録音だけが失われた Chunk は、一覧で `registered: false` になり、送り直しで直せる（§21.2） | `test_chunk_list_does_not_report_removed_audio_as_registered`、`test_chunk_list_reports_audio_marked_missing_as_unregistered` |
| 大文字小文字だけが違う ID は、録音のディレクトリが同じになるときだけ断り、録音のディレクトリを共有する会議を消さない | `test_create_rejects_an_id_that_differs_only_in_case`、`test_create_accepts_a_case_variant_that_has_its_own_directory`、`test_delete_does_not_remove_recordings_shared_with_another_meeting` |
| 設定値の検証・存在しない会議 | `test_settings_are_validated_and_model_can_be_reset_to_auto`、`test_exclude_failed_on_unknown_meeting_is_404` |
| STT 実行中は要約を、要約の実行中は STT を lease しない（重ねてよいときを除く。ジョブが実際に読むモデルで決める） | `test_allowed_types_excludes_summary_while_stt_running`、`test_allowed_types_excludes_stt_while_summary_running`、`test_overlap_follows_the_model_the_job_will_load`、`test_waiting_job_does_not_block_overlap_before_it_can_run` |
| 実行中のジョブの行が消えても・待機に戻っても（STT の再実行・会議の削除・lease 切れの回収）、推論が終わるまで STT と要約を重ねない（§13 `_run_handler`） | `test_exclusion_holds_until_the_handler_ends_even_if_its_row_vanishes`、`test_summary_that_cannot_overlap_starts_after_idle_workers_release` |
| 待機中のワーカーが抱えるモデルも予算に数え、重ねない要約の前に手放す（§13） | `test_overlap_counts_a_model_left_in_an_idle_worker`、`test_summary_that_cannot_overlap_starts_after_idle_workers_release`、`test_pool_reports_and_releases_the_models_its_workers_hold` |
| 外部通信ゼロ（モジュール規則・Ollama への要求はプロキシを通らない） | `test_httpx_only_in_allowed_modules`・`test_network_modules_only_in_allowed_modules`・`test_ollama_requests_do_not_go_through_a_configured_proxy` |
| ワーカーは DB を触らない（どの import の形でも見つける） | `test_stt_worker_does_not_import_db`、`test_db_import_is_detected_in_every_form` |
| 既存 DB のアップグレード（列補完・会議の世代） | `test_phase1_db_gains_missing_columns_and_keeps_rows`、`test_existing_meetings_get_distinct_generations_that_migrate_keeps`、`test_migrate_is_idempotent` |
| トランザクションの失敗は元の例外のまま上がり、接続は使い続けられる（ディスク満杯・`ROLLBACK` の失敗・`COMMIT` の失敗。§6） | `test_storage_full_is_not_replaced_by_the_rollback_failure`、`test_rollback_failure_does_not_replace_the_original_error`、`test_failed_commit_does_not_leave_the_transaction_open` |
| lease 失効ワーカーの結果を書かせない | `test_expired_worker_cannot_write_segments` |
| 空の正規化テキストを重複扱いしない | `test_similarity_treats_empty_normalized_text_as_different`、`test_empty_candidates_are_kept_both` |
| 英語の重複は単語単位で比べる（本番と同じ、空白の無い `normalized_text` から） | `test_english_overlap_is_deduplicated_by_words` |
| 重複を解決するのは、続いた Chunk（連番が隣り合い、前の終わりと次の始まりが一致する）の境界の前後に、両方の行が掛かる組だけ（基本設計 §11.3） | `test_only_adjacent_chunks_are_deduplicated`、`test_only_rows_near_a_contiguous_boundary_are_deduplicated` |
| 確信度が同点の重複は、後の Chunk の行が先に始まっていても先行 Chunk を残す（基本設計 §11.3） | `test_equal_confidence_keeps_the_preceding_chunk_even_if_it_starts_later` |
| 重複として残した行が別の行に置き換わったら、その重複として外した行を見直し、残っている行のどれとも重複しなければ残す（基本設計 §11.3） | `test_rows_dropped_for_a_replaced_row_are_reconsidered`、`test_reconsidered_row_stays_dropped_when_another_kept_row_covers_it`、`test_separate_utterance_survives_the_merge_when_its_cover_is_replaced` |
| Mic/System 同期誤差の保存と P95/P99 | `test_drift_samples_are_stored_and_aggregated`、`test_mic_only_meeting_has_no_drift`、`test_resend_does_not_duplicate_samples`、差が float の範囲を超える組は `test_drift_difference_beyond_float_does_not_break_the_meeting` |
| 始めるときに選び直したモデルが、もう片方と一緒に載らなければ待機へ戻す。実行中の LLM も数える（§13） | `test_summary_waits_when_the_llm_chosen_at_its_start_does_not_fit_beside_running_stt`、`test_summary_releases_idle_stt_models_for_the_llm_chosen_at_its_start`、`test_stt_waits_when_the_model_chosen_at_its_start_does_not_fit_beside_a_running_summary`、`test_overlap_counts_the_llm_that_is_still_running` |
| LLM の選び直しを待つ間に lease を失った要約は、transcript を LLM に送らない（§13） | `test_summary_that_lost_its_job_while_choosing_the_llm_does_not_send_a_transcript` |
| merge は、終わっていない Chunk がある間は始めず、取っては戻すことも繰り返さない。除外すれば進む（§13） | `test_waiting_merge_does_not_start_while_a_chunk_is_unfinished`、`test_excluding_the_unfinished_chunk_lets_the_waiting_merge_start`、`test_leased_merge_waits_for_a_chunk_requested_before_it_writes` |
| 消した merge を作り直せないときは、今のジョブの全件を流す（§21.4） | `test_removing_the_merge_without_a_replacement_publishes_the_whole_list`、`test_failed_merge_removed_without_a_replacement_publishes_the_whole_list` |
| lease の切れた要約が待機に戻ったら、会議も `transcribed` に戻す（§14） | `test_expired_summary_returns_the_meeting_to_a_readable_status` |
| 落ちた・固まったワーカーの要求だけを失敗にし、並行した要求と次の要求を巻き込まない（§16.2） | `test_only_the_request_whose_worker_failed_is_blamed`、`test_worker_that_died_while_idle_is_not_blamed_on_the_next_request`、`test_cancelled_request_keeps_its_worker_busy_until_it_ends` |
| LLM の目安は量子化に合わせ、VRAM は推論に使う GPU のものを使う（§9） | `test_llm_estimate_follows_the_quantization`、`test_detected_gpu_is_the_one_cuda_runs_on` |
| 書き込みはイベントループの外で行い、終わるまでロックを持つ。コミットの後に消えた会議の控えは書かない（§21.2） | `test_stalled_write_does_not_block_the_server`、`test_cancelled_put_keeps_the_write_lock_until_its_write_ends`、`test_meeting_json_is_not_written_for_a_meeting_deleted_after_the_commit` |
| macOS では記憶装置のキャッシュの先まで書き出す。データディレクトリの親も同期する（§10.1・§22） | `test_mac_writes_are_flushed_past_the_drive_cache`、`test_mac_flush_failure_is_not_reported_as_saved`、`test_checkpoints_are_flushed_past_the_drive_cache`、`test_new_data_dir_is_synced_into_its_parents`、`test_unreadable_ancestors_do_not_stop_the_start` |
| 退けたまま戻せなかった録音を、後の起動・削除で合わせる。一覧を読めなくても起動は続ける（§10.4） | `test_recordings_left_aside_are_recovered_after_the_directory_was_recreated`、`test_recordings_are_put_back_under_a_parent_that_does_not_exist_yet`、`test_startup_continues_when_set_aside_recordings_cannot_be_listed` |
| 外部入力の扱い：ASCII でないトークンは 401、64 ビットに収まらない番号は 422、消した会議のノートは 404（§21.1・§21.3） | `test_non_ascii_credentials_are_rejected_not_an_error`、`test_numbers_beyond_the_database_integers_are_rejected`、`test_notes_of_a_deleted_meeting_do_not_expose_the_next_revision` |
| Ollama の一覧は全体で 2 秒までしか待たず、深すぎる入れ子の応答は壊れた応答として扱う（§19.1） | `test_ollama_inventory_has_a_total_deadline`、`test_ollama_response_nested_beyond_the_decoder_limit_is_a_failed_response` |
| `frameClockDriftMs` 欠落時の後方互換。範囲外の計測値で録音の保存を止めない | `test_missing_drift_field_is_ignored_not_rejected`、`test_out_of_range_telemetry_does_not_reject_the_audio`、`test_sample_without_a_usable_wall_clock_is_stored_at_the_receipt_time`、`test_valid_wall_clock_is_stored_as_the_end_of_the_chunk` |

§23.3.1（`tests/test_phase1_server_compat.py`）と、Phase 1 のサーバーテスト（`server_tests/test_phase1_api.py`）の対応：

| Phase 1 のテスト | 引き継いだテスト |
| --- | --- |
| `test_health_auth_cors_and_persistent_restart` | `test_preflight_is_answered_without_token_for_dev_origin_only`、`test_error_responses_carry_cors_headers_and_api_error_body`、`test_rotate_token_changes_value_and_keeps_owner_only_permission`、§23.3 の `test_health_without_token_has_no_capabilities`・`test_health_with_token` |
| `test_put_validation_idempotency_and_finalize` | `test_put_to_unknown_meeting_is_404`、`test_finalize_returns_404_when_meeting_is_deleted_during_file_check`、`test_first_finalize_wins_and_resend_does_not_republish_status`、`test_reregistering_a_finalized_meeting_answers_finalized`、§23.3 の `test_create_meeting_idempotent`・`test_put_chunk_idempotent_and_conflict`・`test_put_chunk_rejects_invalid_wav_and_bad_hash`・`test_list_and_finalize` |
| `test_parallel_put_same_key` | `test_parallel_put_of_same_key_registers_once`、内容の違う PUT・確定・削除と重なる場合は `test_competing_puts_of_same_key_keep_file_and_row_consistent`・`test_put_of_a_chunk_registered_and_finalized_while_waiting_is_idempotent`・`test_put_does_not_store_a_chunk_of_a_meeting_deleted_while_waiting` |
| `test_hash_integrity_cors_and_storage_full` | `test_put_chunk_rejects_bad_key_and_headers`、`test_disk_full_returns_507_and_leaves_no_row`、`test_full_database_returns_507_and_recovers`、`test_other_database_errors_stay_500`、`test_corrupt_file_blocks_finalize_until_resend_repairs_it`、`test_resend_repairs_unreadable_chunk_file_instead_of_500` |
| `test_put_rejects_new_chunk_after_finalize_but_allows_retry_and_repair` | `test_after_finalize_new_chunk_is_rejected_but_resend_and_repair_pass` |
| `test_concurrent_finalize_keeps_first_result_in_db_and_snapshot`、`test_concurrent_atomic_writes_to_same_path_do_not_share_temp_file` | 同名のテスト |
| `test_stop_metadata_persists_across_restart_and_first_finalize_wins`、`test_invalid_stop_metadata_is_rejected_and_legacy_request_stays_unknown` | `test_stop_metadata_is_stored_and_first_finalize_wins`、`test_invalid_stop_metadata_is_rejected_and_legacy_request_stays_unknown` |
| `test_existing_database_gets_nullable_stop_columns_without_changing_recordings` | §23.4.1 の `test_phase1_db_gains_missing_columns_and_keeps_rows` |
| `test_start_server_state_creates_data_dir_and_token_owner_only_from_creation` | `test_acquire_data_dir_lock_creates_data_dir_owner_only`、`test_build_context_creates_data_dir_owner_only`（データディレクトリを作る 2 つの入口）、`test_rotate_token_creates_token_owner_only_from_creation` |
| `test_start_server_state_tightens_loose_existing_permissions` | `test_restrict_to_current_user_sets_owner_only_mode_on_unix`、`test_rotate_token_changes_value_and_keeps_owner_only_permission` |
| （Phase 1 のテストにない規則） | `test_create_meeting_rejects_unsafe_id`、`test_put_chunk_rejects_meta_that_disagrees_with_url_or_wav`、`test_finalize_requires_both_sources_and_non_negative_counts`、`test_finalize_rejects_sequence_gap_even_when_count_matches`、`test_finalize_does_not_confirm_a_meeting_recreated_during_file_check`、`test_finalize_rejects_audio_lost_during_file_check`、`test_finalize_binds_to_the_verified_rows`、`test_put_does_not_store_audio_in_a_meeting_recreated_while_the_body_arrives`、`test_health_reports_the_current_free_disk_space`、`test_unhandled_exception_is_logged_with_its_traceback`、`test_rotate_token_writes_every_byte_even_when_writes_are_short`、`test_meeting_without_chunks_completes`、`test_web_dir_is_served_at_root_without_token_and_does_not_shadow_api` ほか |

---

# 24. Invariant / DoD 対応（コード箇所）

| Invariant | 担保するコード |
| --- | --- |
| 1 Live STT failure ≠ Recording failure | Phase 3。Phase 2 のサーバーは録音経路（Phase 1 §12 の PUT）をジョブ状態と独立に受け付ける（`routes_phase1.put_chunk` はジョブを参照しない） |
| 2 AI failure ≠ Transcript loss | `handlers.handle_summary` は `transcript_segments` に書かない。`runner._on_failure` → `pipeline.on_summary_deferred / on_summary_failed` は `meetings.status` のみ変更 |
| 3 STT failure ≠ Recording loss | `handle_transcribe` は `read_pcm` のみ。`InvalidAudioError` 時は `save_status='missing'` を記録するだけ |
| 4 Queue failure ≠ Job metadata loss | `processing_jobs` が唯一の Job Store。`sweeper.sweep_once` で再起動後に回収 |
| 5 Duplicate delivery ≠ Duplicate transcript | 冪等再送の `200` は、録音がディスクにあることを書き込みロックの中で確かめてから返す（`routes_phase1.put_chunk`）。`repo.finish_job` と `repo.insert_segments` の `lease_owner` + `attempts`（fencing token）検証、`INSERT OR IGNORE`、部分一意インデックス。`handle_transcribe` は Chunk の segments を置き換える（再試行で前の attempt の行と混ざらない） |
| 6 AI regeneration ≠ Manual note overwrite | `routes_meetings.put_notes` のみが `meeting_notes` を書く。`jobs/` に `put_notes` 呼び出しなし |
| 7 VAD false negative ≠ Original audio loss | `pipeline.on_vad_completed` は `stt_status='skipped'` にするだけ。`transcribe_silent_chunk` で救済し、設定した割合は自動でも STT に回す（`handlers._sampled_for_stt`） |
| 8 Browser tab hidden ≠ timer-based recording failure | サーバー側の該当なし。Sweeper / heartbeat のタイマーは処理進捗にのみ影響し、録音には関与しない |
| 9 Speaker source ≠ Speaker identity | `validate` 段 4（担当者は、引用の中に名前として現れるときのみ。`_name_in`）、`prompts.SYSTEM_*`（話者名を推測しない） |
| 10 Queue ≠ Source of Truth | `request_rerun_stt` が `processing_jobs` を消して WAV から再生成できることを示す |

---

# 25. 実装順序

基本設計 §29 の Step 2-a〜2-i に本書のセクションを対応付ける。

`tests/conftest.py` は `jobs/handlers.py` と全 Fake Provider を読み込むので、2-a のテストを動かすには `__main__.py` 以外の 48 ファイルが要る（§1.2 の 1 で全部を並べる）。2-b 以降の自動テストも 2-a の時点で通る。2-b 以降に残るのは、各行の実機の確認と基本設計 §29 の完了判定である。

| Step | 本書のセクション | 通過すべきテスト |
| --- | --- | --- |
| 2-a | §1.2（移行手順）、§5〜§8、§21.1・§21.2 | `test_phase1_contract.py`、`test_phase1_server_compat.py`、`test_imports.py`。移行前は既存の `server_tests` 12 件も通ったまま |
| 2-b | §9、§10.2、§13.1（`jobs/selection.py`）、§21.4、§22 | `doctor` の出力確認。`test_stt_runtime.py` のうちデバイスと LLM の選定・モデル取得（`test_apple_silicon_*`・`test_cuda_*`・`test_cpu_only_*`・`test_llm_size_*`・`test_automatic_llm_*`・`test_startup_and_refresh_*`・`test_concurrency_*`・`test_whisper_files_*`・`test_download_*`）。**Apple Silicon の実機では `doctor` の `stt` 行が `<モデル名>/int8` になること**を確かめる |
| 2-c | §11〜§15、§17 | `test_jobs.py`、`test_stt_runtime.py` の `test_voiced_windows_*` |
| 2-d | §16、§20（`handle_transcribe`）、§21.3、§21.5 | `test_pipeline.py`、`test_sse_and_outage.py`、`test_stt_runtime.py` の残り（Provider・プール・ダウングレード・モデルの選び直し）、`test_route_guards.py` |
| 2-e | §18 | `test_overlap_and_merge.py` |
| 2-f | §19、§20（`handle_summary`） | `test_summary.py`、`test_stt_runtime.py` の `test_ollama_requests_*`・`test_ollama_malformed_*` |
| 2-g | §21.3（notes） | `test_regenerate_creates_new_version_and_keeps_notes`、`test_notes_put_requires_a_revision` |
| 2-h〜2-i | ブラウザ側文書 | 実機 |

---

# 26. 残課題（本書に未反映の事項）

2026-11-13 のレビューで見つけ、本書では直していないもの。実装の前に要否を判断する（R5 は 2026-12-23、R6 は 2026-12-24 に対応済み。番号は振り直さない。R8・R9 は 2026-12-24 のレビューで足し、同日の 2 回目のレビューで R9 と R8 の一部に対応した）。

| # | 事項 | 現状 | 影響 |
| --- | --- | --- | --- |
| R1 | モデル取得中の `/v1/health.status = "degraded"`（基本設計 §7.4） | 未実装。取得の状態は `GET /v1/models` の `downloads` でだけ分かる | Phase 1 のクライアント（`BackendHealthMonitor`）が `degraded` を「保存できない」と扱うなら、録音中の取得で Chunk の送信が止まる。扱いを確かめてから決める |
| R2 | 手動の「この区間を文字起こし」で発話があった件数（基本設計 §13.2 の `vad_false_negative`） | サンプリング STT（`vad_sampling_ratio`）は 2026-12-26（3 回目）に対応し、発話があれば数える。手動は受け付けた件数（`vad_manual_transcribe`）だけを数える。受け付けたときに `has_voice` を真にするので、完了のときに無音の判定だったかを見分けられない | 手動の分は誤りの率に入らない |
| R3 | LLM の OOM 時に `num_ctx` を縮める・1 段小さい LLM に落とす（基本設計 §5.2） | 未実装。`OOM` は同じ条件のまま再試行し、上限で `failed` | VRAM が足りない構成では要約が必ず失敗する。利用者は `PUT /v1/settings` の `llmModel` で小さいモデルを選べる |
| R4 | SSE の `job` イベントの形 | `JobRunner` は DB 行（snake_case）を流し、`GET /jobs` は camelCase（`job_view`）。ブラウザ側 §3 の `jobFromServerRow` が両方を受ける | 動作はするが契約が 2 つある。`job_view` を共有の場所へ移して SSE もそれを流せば 1 つにできる |
| R5 | `PUT /notes` の `If-Match` なし | **対応済み（2026-12-23）**：基本設計 §14 の「必須」に合わせ、無ければ 428、revision として読めなければ 422 で断る（§21.3） | — |
| R6 | `transcribe_chunk` 実行中の排他は片方向 | **対応済み（2026-12-24）**：重ねない設定では、要約の実行中も STT を lease しない（§13 `allowed_types`、基本設計 §5.2） | 要約の時間だけ、ほかの会議の STT が待つ |
| R7 | サーバーの通常終了（Ctrl-C）が実行中のジョブの lease を返さない | `_cmd_serve` の `finally` は Task を cancel するだけで、ジョブは `processing` のまま残る。次の起動では lease の期限（最長 5 分）が切れるまで再実行されず、切れた時点で 1 回分の試行として数える（§14） | 同じジョブの実行中に 5 回終了すると `failed` になる（利用者の再試行で戻せる）。直すなら、cancel を受けた `_execute` が `attempts` を戻して `pending` にし、`_cmd_serve` が Task の終了を待ってから DB を閉じる |
| R8 | 削除して同じ ID で作り直した会議と、前の会議への要求の見分け | **一部対応済み（2026-12-24）**：本文を受け取る間・照合の間の作り直し（§21.2）、ノートの保存（最初の保存を含む。§21.3）、送り直した `DELETE`（§21.3）は見分ける。作り直した後に**始まった**前の録音の作成・PUT・確定は見分けられない（Phase 1 §12 の契約で、要求が会議 ID しか持たない）。**切り替え（§1.2 の 3）の前に決める**（Phase 1 のサーバーには `DELETE` が無いので、切り替えで初めて起こる） | (1) ブラウザに未送信の Chunk が残っていると、`LocalSaver` は送る前に `MeetingRegistrar` で同じ ID の会議を登録するので、削除した会議と録音が、利用者が録音し直さなくても戻る。(2) 同じ ID で別の録音をしていれば、前の録音の PUT がまだ無い連番に入り、本来の音声が後から `409` で断られる。(3) 前の録音の確定は、作り直した会議の Chunk の件数が合えば通り、終了時刻と録音の長さに前の録音の値が入る。(4) 開いたままの SSE（§21.5 `GET …/events`）は会議 ID だけで購読し、`DELETE` でも閉じないので、作り直した会議の状態とジョブのイベントを、前の会議のものとして受け取る（2026-12-27 に再現）。Phase 3 では、別の利用者が同じ ID で作り直しても届く（所有者の照合は購読を始めるときだけ。設計書のコードを展開して再現した）。(5) 削除の前に開いた画面からの処理の要求（`POST …/transcript/rerun`・`…/jobs/exclude-failed`・`…/summary/regenerate`・`…/chunks/{source}/{sequenceNo}/transcribe`。§21.3・§21.4）も会議 ID しか持たず、作り直した会議の状態だけを見て通る（2026-12-27 に 4 つとも再現）：再実行はジョブをすべて作り直し、merge 前の結果を捨てる。除外は失敗した Chunk を欠けたまま要約まで進める。`POST /jobs/{id}/retry` はジョブの id で引き、id は作り直した会議と重ならないので起こらない。ブラウザは録音ごとに新しい UUID を使うので、(2)〜(5) が起こるのは (1) で戻った会議だけ。直すなら、削除した ID の再利用を断る（同じ ID の再登録が 201 でなくなる。5 つとも塞げる）か、作成の応答で世代を返し、PUT と確定の要求に付けさせる（Phase 1 §12 の契約とブラウザの変更が要る。(4) は塞げないので、購読も世代で区切る。`DELETE` で購読を閉じるだけでは足りない。画面は会議 ID でつなぎ直し、`/events` は会議の有無を見ずに受け付ける。(5) は、4 つの要求にも `DELETE` と同じく `If-Match` で世代を付けさせ、書き込みトランザクションの中で照合する） |
| R9 | 並行した OOM の 2 件目の自動ジョブが、落とす前のモデルのまま再試行される | **対応済み（2026-12-24）**：既に落とした後の失敗では、会議のモデルを変えずに、そのジョブの `model_name` を会議のモデルに合わせる（§13 `_downgrade_stt`・§15）。OOM 以外で待機に戻ったジョブも、次の lease で合わせる（2026-12-25。§13 `_follow_downgrade`） | — |

---

*本書のコードは Fake Provider によるテストで検証済みだが、faster-whisper / Silero / Ollama との結合は実モデルを配置した実機でのみ確認できる。基本設計 §26.4 の実機項目を通過したものだけを Phase 2 サーバー側の完了とする。*
