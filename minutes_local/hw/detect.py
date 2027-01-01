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


def _execution_gpu(listed: list[str]) -> tuple[str | None, str] | None:
    """nvidia-smi の行（index, uuid, name, memory.total）から、推論に使う GPU（CUDA の論理デバイス 0）の (名前, メモリ) を選ぶ。メモリが分からなければ None。

    nvidia-smi は CUDA_VISIBLE_DEVICES を見ずに、全部の GPU を PCI の順に並べる。先頭の行を使うと、別の GPU の容量で区分・モデル・重ねてよいかを決める。
    CUDA の番号は既定では速い順（CUDA_DEVICE_ORDER=FASTEST_FIRST）なので、番号で行と対応するのは PCI_BUS_ID を指定したときだけ。UUID なら
    順序によらず対応する。どちらでもなければ、どの行も同じ容量（1 枚だけの場合を含む）のときだけ使う。名前が違えば、名前だけを None にする
    （容量まで捨てると、選定の予算（selection._memory_budget）が上限なしになる）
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
    found = [(name, memory) for _index, _uuid, name, memory in matched]
    names, memories = {name for name, _memory in found}, {memory for _name, memory in found}
    if len(memories) != 1:
        return None
    return names.pop() if len(names) == 1 else None, memories.pop()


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
