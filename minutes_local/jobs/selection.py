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
