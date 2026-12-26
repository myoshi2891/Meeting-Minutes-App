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
                [smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5, check=False,
            ).stdout.strip().splitlines()
            if out:
                n, mem = out[0].split(",")
                name = n.strip()
                vram = int(float(mem.strip())) * 1024 * 1024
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
