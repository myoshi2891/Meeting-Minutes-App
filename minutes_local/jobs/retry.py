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
