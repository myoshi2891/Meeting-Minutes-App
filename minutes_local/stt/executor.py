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
        # 最初の submit で作る。ここで作ると、資源の不足（ファイル記述子など）で作れないときに、落ちた・固まったワーカーを入れ替えることもできない
        self.pool: ProcessPoolExecutor | None = None
        self.model: str | None = None    # 最後に渡したモデル。ワーカーは 1 つだけを、ジョブが終わっても抱える（FasterWhisperProvider）
        # 抱えている可能性のあるモデル。前のモデルを手放すのは、渡した時点ではなく、ワーカーが次のモデルを読み始めるとき。いつ手放したかは
        # 外から見えないので、次のモデルでの推論が成功するまで（_release_when_done）、前のモデルも残っているとみなす
        self.held: set[str] = set()
        self.busy = False
        self.died = False                # 推論の途中で落ちた（_release_when_done）。release_models などが止めたものは False のまま

    def submit(self, fn: Callable[[STTRequest], STTResult], req: STTRequest) -> Future[STTResult]:
        """推論を始める。プールが無ければ作る。作れない・最初の要求を渡せないときは例外を送出し、次の submit で作り直す。"""
        import multiprocessing as mp
        pool = self.pool or ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context("spawn"))
        try:
            future = pool.submit(fn, req)
        except BaseException:
            # 作ったばかりのプールは残さない（失敗で返した要求を列に抱えている）。プロセスだけ起動できていることがあるので、捨てる前に止める。
            # 前からあるプールは、呼び出し側が作り直す（_start）
            if self.pool is None:
                _stop_pool(pool)
            raise
        self.pool = pool
        return future

    def reuse_rank(self, model: str) -> int:
        """model の推論をどのワーカーで始めるかの順（小さいほど先）。読み直しとメモリを増やさないよう、同じモデルを抱えたもの →
        別のモデルを抱えたもの（読み直しで置き換わる）→ まだ使っていないものの順にする"""
        if self.model is None:
            return 2
        return 0 if self.model == model else 1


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
        future: Future[STTResult] | None = None
        try:
            async with asyncio.timeout(timeout_s):      # 空きを待つ時間も含める
                worker, future = await self._start(req)
                return await asyncio.wrap_future(future)
        except asyncio.TimeoutError:
            # 終わっていなければ、ワーカーはまだこの要求のもの（空きになるのは終わった後。_release_when_done）。期限と同時に終わっていれば止めない：
            # 固まってはおらず、もう次の要求を走らせていることがある
            if worker is not None and future is not None and not future.done():
                self._recycle(worker)
            raise                        # 呼び出し側（handle_transcribe）が JobTimeoutError にする
        except BrokenProcessPool as e:
            # 作り直しは _release_when_done が済ませている（ここより先に走る）
            if worker is None or not worker.died:
                # release_models・shutdown が止めた。このジョブは原因ではない
                raise JobError("stt worker was stopped while this job was running") from e
            # ワーカーの突然死の大半はメモリ不足なので、1 段落として再試行する
            raise OOMError("stt worker process died (killed by the OS or crashed)") from e

    async def _start(self, req: STTRequest) -> tuple[_Worker, Future[STTResult]]:
        """空いているワーカー（_Worker.reuse_rank の順）で推論を始める。無ければ空くまで待つ（ふつうは Runner の数と同じ本数なので待たない）。"""
        while True:
            idle = [w for w in self._workers if not w.busy]
            if not idle:
                self._freed.clear()
                await self._freed.wait()
                continue
            worker = min(idle, key=lambda w: w.reuse_rank(req.model_name))
            try:
                future = worker.submit(self._fn, req)
            except BrokenProcessPool:
                self._recycle(worker)        # 待機中に落ちていた（OS のメモリ不足による kill など）。この要求のせいではないので、作り直して始める
                continue
            previous = (worker.model, frozenset(worker.held))
            worker.busy = True
            worker.model = req.model_name    # 結果を待たずに記録する。推論が失敗しても、読み込んだモデルはワーカーに残る
            worker.held.add(req.model_name)
            future.add_done_callback(partial(self._release_when_done, asyncio.get_running_loop(), worker, previous))
            return worker, future

    def _release_when_done(self, loop: asyncio.AbstractEventLoop, worker: _Worker, previous: tuple[str | None, frozenset[str]],
                           future: Future[STTResult]) -> None:
        """推論が実際に終わったときに、worker を空きにする。待つ側が取り消されても、ワーカーは走り続けるので空きにしない。プールの管理スレッドが呼ぶ。

        成功していれば、ワーカーが抱えるのは今のモデルだけになった。失敗からは分からない（読み始める前に失敗したのかもしれない）ので、減らさない。
        取り消せたのは、ワーカーに届く前だけ（Future.cancel）なので、抱えるモデルを渡す前（previous）に戻す。
        ワーカーが落ちていれば、空きにせずここで作り直す。空きにすると、待っていた要求が先に作り直し、落ちた要求からは release_models などが
        止めたのと区別できない。落ちた要求に任せると、取り消されていたときに誰も作り直さない
        """
        cancelled = future.cancelled()
        error = None if cancelled else future.exception()

        def free() -> None:
            if isinstance(error, BrokenProcessPool):
                worker.died = self._recycle(worker)
                return
            if cancelled:
                worker.model, worker.held = previous[0], set(previous[1])
            elif error is None and worker.model is not None:
                worker.held = {worker.model}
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
        """ワーカーが抱えている可能性のあるモデル。ワーカーは最後に使った 1 つをジョブの後も手放さない（FasterWhisperProvider）。
        別のモデルに替えている間は、前のモデルも含む（_Worker.held）。"""
        return frozenset().union(*(w.held for w in self._workers))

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


def _stop_pool(pool: ProcessPoolExecutor | None) -> None:
    """ワーカープロセスを止めてからプールを閉じる。shutdown(cancel_futures=True) は実行中のタスクを止めない。

    Python 3.14 以降は公開 API の kill_workers()。それより前は公開 API がないので、非公開の `_processes`
    （pid → Process）を使う（§3。§23.8.2 のテストが実プロセスで確かめる）。
    """
    if pool is None:
        return                           # まだ作っていない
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
