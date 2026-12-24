# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""AMD GPU zero-overhead native collector: pure sysfs + hwmon + DRM fdinfo, no amdgpu_top, no wake of suspended GPU."""

from __future__ import annotations

import os
import re
from typing import Optional, Tuple

from ..discovery import GpuDevice
from ..fdinfo import DeviceFdinfoSummary
from ..sysfs_utils import (
    find_hwmon_dir,
    parse_pcie_link,
    read_hwmon_sensors,
    read_int,
    read_text,
    round_or_none,
    runtime_status,
)
from .base import GpuProvider, empty_gpu_snapshot

_DPM_MHZ_RE = re.compile(r"(\d+)\s*[Mm][Hh][Zz]")


def _parse_pp_dpm(path: str) -> Tuple[Optional[float], Optional[float]]:
    """Parse pp_dpm_sclk / pp_dpm_mclk / pp_dpm_fclk, return (current MHz, max MHz)."""
    raw = read_text(path)
    if not raw:
        return None, None
    current: Optional[float] = None
    maximum: Optional[float] = None
    for line in raw.splitlines():
        match = _DPM_MHZ_RE.search(line)
        if not match:
            continue
        mhz = float(match.group(1))
        if maximum is None or mhz > maximum:
            maximum = mhz
        if "*" in line:
            current = mhz
    return current, maximum


class AmdProvider(GpuProvider):
    """Pure kernel interface AMD GPU collector."""

    def __init__(self, device: GpuDevice):
        super().__init__(device)
        self._hwmon_dir: Optional[str] = None

    def _resolve_hwmon(self) -> Optional[str]:
        if self._hwmon_dir and os.path.isdir(self._hwmon_dir):
            return self._hwmon_dir
        self._hwmon_dir = find_hwmon_dir(self.device.device_dir)
        return self._hwmon_dir

    def collect(
        self,
        fdinfo: Optional[DeviceFdinfoSummary],
        now: float,
        max_procs: int,
    ) -> dict:
        del now
        dev_dir = self.device.device_dir
        pstate = runtime_status(dev_dir) or "active"
        snap = empty_gpu_snapshot(self.device, backend="sysfs+hwmon+fdinfo", power_state=pstate)

        # D3 / Runtime Suspend zero-wake: never touch hwmon / dpm / gpu_busy_percent
        if pstate == "suspended":
            return snap

        # 1) Load
        gfx_busy = read_int(os.path.join(dev_dir, "gpu_busy_percent"))
        mem_busy = read_int(os.path.join(dev_dir, "mem_busy_percent"))
        snap["load"]["gfx"] = round(float(gfx_busy), 1) if gfx_busy is not None else (
            fdinfo.total_gfx_pct if fdinfo else 0.0
        )
        snap["load"]["mem"] = round(float(mem_busy), 1) if mem_busy is not None else 0.0
        snap["load"]["media"] = fdinfo.total_media_pct if fdinfo else 0.0

        # 2) VRAM / GTT (bytes -> MiB)
        vram_total_b = read_int(os.path.join(dev_dir, "mem_info_vram_total"))
        vram_used_b = read_int(os.path.join(dev_dir, "mem_info_vram_used"))
        gtt_total_b = read_int(os.path.join(dev_dir, "mem_info_gtt_total"))
        gtt_used_b = read_int(os.path.join(dev_dir, "mem_info_gtt_used"))

        vram_total = (vram_total_b / (1024.0 * 1024.0)) if vram_total_b is not None else 0.0
        vram_used = (vram_used_b / (1024.0 * 1024.0)) if vram_used_b is not None else 0.0
        gtt_total = (gtt_total_b / (1024.0 * 1024.0)) if gtt_total_b is not None else 0.0
        gtt_used = (gtt_used_b / (1024.0 * 1024.0)) if gtt_used_b is not None else 0.0

        snap["vram"]["total"] = round(vram_total, 1)
        snap["vram"]["used"] = round(vram_used, 1)
        snap["vram"]["gtt_total"] = round(gtt_total, 1)
        snap["vram"]["gtt_used"] = round(gtt_used, 1)
        snap["vram"]["shared_only"] = vram_total <= 0.0 and gtt_total > 0.0

        # 3) PCIe link
        snap["pcie"] = parse_pcie_link(dev_dir)

        # 4) hwmon sensors
        hw = read_hwmon_sensors(self._resolve_hwmon())
        temps = hw["temp"]
        snap["temp"]["edge"] = round_or_none(temps.get("edge", temps.get("temp1")))
        snap["temp"]["junction"] = round_or_none(temps.get("junction", temps.get("hotspot")))
        snap["temp"]["mem"] = round_or_none(temps.get("mem"))
        snap["temp"]["critical"] = round_or_none(temps.get("edge_crit", temps.get("temp1_crit")))

        powers = hw["power"]
        power_w = powers.get("avg")
        if power_w is None:
            power_w = powers.get("input")
        snap["power"]["avg"] = round_or_none(power_w)

        snap["fan"]["rpm"] = round_or_none(hw["fan"].get("rpm"), 0)
        snap["fan"]["max"] = round_or_none(hw["fan"].get("max"), 0)

        volt = hw["volt"].get("vddgfx")
        if volt is None and hw["volt"]:
            volt = next(iter(hw["volt"].values()))
        snap["volt"] = round_or_none(volt, 0)

        # 5) Clocks: prefer hwmon, then pp_dpm for current/max clock and FCLK
        sclk_dpm, sclk_max = _parse_pp_dpm(os.path.join(dev_dir, "pp_dpm_sclk"))
        mclk_dpm, _ = _parse_pp_dpm(os.path.join(dev_dir, "pp_dpm_mclk"))
        fclk_dpm, _ = _parse_pp_dpm(os.path.join(dev_dir, "pp_dpm_fclk"))

        sclk = hw["freq"].get("sclk")
        if sclk is None:
            sclk = sclk_dpm
        mclk = hw["freq"].get("mclk")
        if mclk is None:
            mclk = mclk_dpm

        snap["clk"]["sclk"] = round_or_none(sclk, 0)
        snap["clk"]["mclk"] = round_or_none(mclk, 0)
        snap["clk"]["fclk"] = round_or_none(fclk_dpm, 0)
        snap["clk"]["max"] = round_or_none(sclk_max, 0)

        # 6) Process list
        if fdinfo is not None:
            snap["totals"]["vram"] = fdinfo.total_vram_mib
            snap["totals"]["gtt"] = fdinfo.total_gtt_mib
            snap["totals"]["gfx"] = fdinfo.total_gfx_pct
            snap["procs"] = fdinfo.procs[:max_procs]
            snap["proc_count"] = len(fdinfo.procs)

        return snap
