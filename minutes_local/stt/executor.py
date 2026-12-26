# minutes_local/stt/executor.py
"""STT の実行先。本番は ProcessPoolExecutor、テストは InlineExecutor。"""
from __future__ import annotations

import asyncio
from collections.abc import Callable, Collection
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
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


class PoolExecutor:
    """faster-whisper をワーカープロセスで実行する（基本設計 §5.1）。ワーカーは DB を触らない。

    プールは壊れたら作り直す（基本設計 §5.1「プールの再生成が必要」）。壊れたとみなすのは次の 2 つの場合：
    - タイムアウト：実行中のタスクは cancel できない。放置すると固まった推論がワーカーと GPU を握り続け、
      ワーカーが 1 本なら後続のジョブも順番待ちのままタイムアウトする。
    - ワーカーの異常終了（OS のメモリ不足による kill、ネイティブ層のクラッシュ）：ProcessPoolExecutor は
      BrokenProcessPool になり、以後の submit がすべて失敗する。
    作り直しは同じプールを使っていた他のジョブも巻き込む（max_workers が 2 のとき）。巻き込まれた側は
    原因ではないので OOM にせず、通常の再試行（INTERNAL）にする。

    壊れていなくても、待機中のワーカーが抱えるモデルのメモリを空けるために作り直すことがある（release_models。重ねない要約の前に Runner が呼ぶ）。
    """

    def __init__(self, max_workers: int, fn: Callable[[STTRequest], STTResult] | None = None) -> None:
        if fn is None:
            from .worker import transcribe_in_worker
            fn = transcribe_in_worker
        self._fn = fn                    # spawn で渡すので、モジュールのトップレベル関数であること
        self._max_workers = max_workers
        self._pool = self._new_pool()
        self._resident: set[str] = set()  # 今のプールに渡したモデル（resident_models）
        self.recycle_count = 0           # 作り直した回数（release_models を含む。doctor・テスト用）

    def _new_pool(self) -> ProcessPoolExecutor:
        import multiprocessing as mp
        return ProcessPoolExecutor(max_workers=self._max_workers, mp_context=mp.get_context("spawn"))

    async def transcribe(self, req: STTRequest, timeout_s: float) -> STTResult:
        pool = self._pool
        self._resident.add(req.model_name)   # 結果を待たずに記録する。推論が失敗しても、読み込んだモデルはワーカーに残る
        loop = asyncio.get_running_loop()
        try:
            return await asyncio.wait_for(loop.run_in_executor(pool, self._fn, req), timeout=timeout_s)
        except asyncio.TimeoutError:
            self._recycle(pool)
            raise                        # 呼び出し側（handle_transcribe）が JobTimeoutError にする
        except BrokenProcessPool as e:
            if not self._recycle(pool):
                # 他のジョブのタイムアウト・異常終了で作り直された。このジョブは原因ではない
                raise JobError("stt worker pool was restarted while this job was running") from e
            # 最初に気づいたジョブを原因として扱う。ワーカーの突然死の大半はメモリ不足なので、1 段落として再試行する
            raise OOMError("stt worker process died (killed by the OS or crashed)") from e

    def _recycle(self, pool: ProcessPoolExecutor) -> bool:
        """pool が現行なら止めて作り直し True。他の呼び出しが作り直し済みなら何もせず False。"""
        if pool is not self._pool:
            return False
        self._pool = self._new_pool()
        self._resident = set()
        self.recycle_count += 1
        _stop_pool(pool)
        return True

    def resident_models(self) -> Collection[str]:
        """ワーカーが抱えている可能性のあるモデル（今のプールに渡したもの全部）。ワーカーは最後に使った 1 つをジョブの後も手放さない（FasterWhisperProvider）。"""
        return frozenset(self._resident)

    def release_models(self) -> None:
        """ワーカーを止めてモデルのメモリを空ける。次の STT は新しいワーカーで読み直す。STT が走っていないときに呼ぶ（走っていれば巻き込む）。

        止めるのを待たない（呼び出し側はイベントループ）。メモリは、OS がプロセスを片付けたときに空く
        """
        if self._resident:
            self._recycle(self._pool)

    def shutdown(self) -> None:
        _stop_pool(self._pool)           # 推論の途中でもサーバーの終了を待たせない（未完了のジョブは次の起動で Sweeper が戻す）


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
