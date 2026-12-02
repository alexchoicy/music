"""VRAM budgeting and peak-usage tracking.

The study targets an 8 GB RTX 2060 Super. On a larger card, `cap_vram(8)` limits this
process's PyTorch allocator so out-of-memory behaviour matches the target hardware.
Peaks are PyTorch allocator peaks (tensors + cache), which excludes the ~300-500 MB CUDA
context; `nvml_used_gb` reports the device-wide figure for comparison.
"""

from __future__ import annotations

import gc
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

import torch


def cap_vram(gb: float | None) -> None:
    if not gb or not torch.cuda.is_available():
        return
    total = torch.cuda.get_device_properties(0).total_memory / 2**30
    if gb < total:
        torch.cuda.set_per_process_memory_fraction(gb / total, 0)


def free_cuda() -> None:
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def nvml_used_gb() -> float | None:
    if not torch.cuda.is_available():
        return None
    free, total = torch.cuda.mem_get_info()
    return round((total - free) / 2**30, 3)


@dataclass
class StageStats:
    name: str
    seconds: float = 0.0
    peak_allocated_gb: float = 0.0
    peak_reserved_gb: float = 0.0


@dataclass
class Profiler:
    stages: list[StageStats] = field(default_factory=list)

    @contextmanager
    def stage(self, name: str):
        st = StageStats(name)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
        t0 = time.perf_counter()
        try:
            yield st
        finally:
            if torch.cuda.is_available():
                torch.cuda.synchronize()
                st.peak_allocated_gb = round(torch.cuda.max_memory_allocated() / 2**30, 3)
                st.peak_reserved_gb = round(torch.cuda.max_memory_reserved() / 2**30, 3)
            st.seconds = round(time.perf_counter() - t0, 2)
            self.stages.append(st)

    def to_dict(self) -> dict:
        return {
            "stages": [vars(s) for s in self.stages],
            "total_seconds": round(sum(s.seconds for s in self.stages), 2),
            "peak_allocated_gb": max((s.peak_allocated_gb for s in self.stages), default=0.0),
            "peak_reserved_gb": max((s.peak_reserved_gb for s in self.stages), default=0.0),
        }
