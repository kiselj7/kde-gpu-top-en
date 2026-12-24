# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""NVIDIA GPU zero-overhead collector (phase-2 placeholder: ctypes directly calls libnvidia-ml.so.1).

Design contract (phase-2):
1. In-process ctypes load of libnvidia-ml.so.1 (NVML), never fork nvidia-smi.
2. Always check device/power/runtime_status before collecting; never call NVML API when suspended,
   to avoid waking laptop Optimus / Prime suspended dGPU.
3. This phase keeps skeleton only; when disabled, does not interfere with AMD and Intel collection.
"""

from __future__ import annotations

from typing import Optional

from ..discovery import GpuDevice
from ..fdinfo import DeviceFdinfoSummary
from .base import GpuProvider, empty_gpu_snapshot


class NvidiaProvider(GpuProvider):
    """Phase-2 placeholder NVIDIA NVML Provider skeleton."""

    SUPPORTED = False

    def __init__(self, device: GpuDevice):
        super().__init__(device)

    def collect(
        self,
        fdinfo: Optional[DeviceFdinfoSummary],
        now: float,
        max_procs: int,
    ) -> dict:
        del fdinfo, now, max_procs
        return empty_gpu_snapshot(self.device, backend="nvml-pending", power_state="unsupported")
