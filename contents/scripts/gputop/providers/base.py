# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""Vendor Provider abstract base class and unified GPU snapshot builder."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..discovery import GpuDevice
from ..fdinfo import DeviceFdinfoSummary


def empty_gpu_snapshot(
    device: GpuDevice,
    backend: str,
    power_state: str = "active",
) -> dict:
    """Build unified Schema v2 single-GPU dict, all keys always present, missing sensors None."""
    return {
        "id": device.id,
        "vendor": device.vendor,
        "driver": device.driver,
        "backend": backend,
        "name": device.name,
        "short_name": device.short_name,
        "chip": device.driver or device.vendor.upper(),
        "type": device.gpu_type,
        "pci": device.pci,
        "card": device.card_path,
        "pcie": "",
        "power_state": power_state,
        "load": {
            "gfx": 0.0,
            "mem": 0.0,
            "media": 0.0,
        },
        "vram": {
            "used": 0.0,
            "total": 0.0,
            "gtt_used": 0.0,
            "gtt_total": 0.0,
            "shared_only": False,
        },
        "temp": {
            "edge": None,
            "junction": None,
            "mem": None,
            "critical": None,
        },
        "power": {
            "avg": None,
            "gfx": None,
        },
        "fan": {
            "rpm": None,
            "max": None,
        },
        "clk": {
            "sclk": None,
            "mclk": None,
            "fclk": None,
            "max": None,
        },
        "volt": None,
        "totals": {
            "vram": 0.0,
            "gtt": 0.0,
            "gfx": 0.0,
        },
        "procs": [],
        "proc_count": 0,
    }


class GpuProvider(ABC):
    """Zero-overhead collector base class for a single GPU."""

    def __init__(self, device: GpuDevice):
        self.device = device

    @abstractmethod
    def collect(
        self,
        fdinfo: Optional[DeviceFdinfoSummary],
        now: float,
        max_procs: int,
    ) -> dict:
        """Collect one frame of single-GPU data."""

    def close(self) -> None:
        """Release resources (e.g. phase-2 NVML handles)."""
