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
