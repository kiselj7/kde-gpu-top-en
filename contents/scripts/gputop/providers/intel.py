# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""Intel GPU zero-overhead native collector: supports both i915 and xe drivers, no root, no external tools."""

from __future__ import annotations

import os
from typing import Optional, Tuple

from ..discovery import GpuDevice
from ..fdinfo import DeviceFdinfoSummary
from ..sysfs_utils import (
    find_hwmon_dir,
    parse_pcie_link,
    read_hwmon_sensors,
    read_int,
    read_meminfo_total_mib,
    read_text,
    round_or_none,
    runtime_status,
)
from .base import GpuProvider, empty_gpu_snapshot


def _find_rapl_uncore_energy_path(powercap_root: str = "/sys/class/powercap") -> Optional[str]:
    """Find Intel iGPU RAPL uncore energy counter (must be readable by current user)."""
    if not os.path.isdir(powercap_root):
        return None
    try:
        entries = sorted(os.listdir(powercap_root))
    except OSError:
        return None
    for entry in entries:
        if not entry.startswith("intel-rapl:"):
            continue
        domain_dir = os.path.join(powercap_root, entry)
        name = (read_text(os.path.join(domain_dir, "name")) or "").lower()
        if name == "uncore":
            energy = os.path.join(domain_dir, "energy_uj")
            if os.access(energy, os.R_OK):
                return energy
    return None


class IntelProvider(GpuProvider):
    """Pure kernel interface Intel GPU collector (compatible with i915 and xe, covers iGPU and Arc dGPU)."""

    def __init__(
        self,
        device: GpuDevice,
        powercap_root: str = "/sys/class/powercap",
        meminfo_path: str = "/proc/meminfo",
    ):
        super().__init__(device)
        self._powercap_root = powercap_root
        self._meminfo_path = meminfo_path
        self._hwmon_dir: Optional[str] = None
        self._rapl_energy_path: Optional[str] = (
            _find_rapl_uncore_energy_path(powercap_root) if device.gpu_type == "iGPU" else None
        )
        self._prev_ts: Optional[float] = None
        self._prev_rc6_ms: Optional[int] = None
        self._prev_media_rc6_ms: Optional[int] = None
        self._prev_rapl_uj: Optional[int] = None
        self._prev_hwmon_uj: Optional[int] = None
        # Linux DRM iGPU shared memory limit defaults to 50% of total system RAM
        self._shared_total_mib: float = round(read_meminfo_total_mib(meminfo_path) * 0.5, 1)

    def _resolve_hwmon(self) -> Optional[str]:
        if self._hwmon_dir and os.path.isdir(self._hwmon_dir):
            return self._hwmon_dir
        self._hwmon_dir = find_hwmon_dir(self.device.device_dir)
        return self._hwmon_dir

    def _read_freqs(self) -> Tuple[Optional[float], Optional[float]]:
        """Read (act_freq_mhz, max_freq_mhz), compatible with i915 multi-GT, i915 legacy path and xe driver."""
        drm_dir = self.device.drm_dir
        dev_dir = self.device.device_dir

        if self.device.driver == "xe":
            freq_dir = os.path.join(dev_dir, "tile0", "gt0", "freq0")
            act = read_int(os.path.join(freq_dir, "act_freq"))
            if act is None:
                act = read_int(os.path.join(freq_dir, "cur_freq"))
            mx = read_int(os.path.join(freq_dir, "max_freq"))
            if mx is None:
                mx = read_int(os.path.join(freq_dir, "rp0_freq"))
            return (float(act) if act is not None else None, float(mx) if mx is not None else None)

        # i915: prefer gt/gt0, fallback to cardX root path
        gt0 = os.path.join(drm_dir, "gt", "gt0")
        act = read_int(os.path.join(gt0, "rps_act_freq_mhz"))
        if act is None:
            act = read_int(os.path.join(drm_dir, "gt_act_freq_mhz"))
        mx = read_int(os.path.join(gt0, "rps_max_freq_mhz"))
        if mx is None:
            mx = read_int(os.path.join(drm_dir, "gt_max_freq_mhz"))
        return (float(act) if act is not None else None, float(mx) if mx is not None else None)

    def _read_rc6_busy(self, now: float) -> Tuple[Optional[float], Optional[float]]:
        """Compute hardware-level (gfx_busy%, media_busy%) from i915 rc6_residency_ms delta."""
        gt0_rc6 = read_int(os.path.join(self.device.drm_dir, "gt", "gt0", "rc6_residency_ms"))
        if gt0_rc6 is None:
            gt0_rc6 = read_int(os.path.join(self.device.drm_dir, "power", "rc6_residency_ms"))
        gt1_rc6 = read_int(os.path.join(self.device.drm_dir, "gt", "gt1", "rc6_residency_ms"))

        gfx_busy: Optional[float] = None
        media_busy: Optional[float] = None

        if self._prev_ts is not None:
            dt_ms = (now - self._prev_ts) * 1000.0
            if dt_ms > 50.0:
                if gt0_rc6 is not None and self._prev_rc6_ms is not None and gt0_rc6 >= self._prev_rc6_ms:
                    delta_rc6 = gt0_rc6 - self._prev_rc6_ms
                    gfx_busy = max(0.0, min(100.0, 100.0 - (delta_rc6 / dt_ms) * 100.0))
                if gt1_rc6 is not None and self._prev_media_rc6_ms is not None and gt1_rc6 >= self._prev_media_rc6_ms:
                    delta_m = gt1_rc6 - self._prev_media_rc6_ms
                    media_busy = max(0.0, min(100.0, 100.0 - (delta_m / dt_ms) * 100.0))

        self._prev_rc6_ms = gt0_rc6
        self._prev_media_rc6_ms = gt1_rc6
        return gfx_busy, media_busy

    def _read_power_w(self, hw: dict, hwmon_dir: Optional[str], now: float) -> Optional[float]:
        """Prefer hwmon for dGPU power, then RAPL uncore for iGPU power."""
        # 1) hwmon power1_average / power1_input
        power_w = hw["power"].get("avg")
        if power_w is None:
            power_w = hw["power"].get("input")
        if power_w is not None:
            return power_w

        # 2) Intel Arc dGPU hwmon usually energy1_input (microjoule cumulative)
        if hwmon_dir:
            energy_uj = read_int(os.path.join(hwmon_dir, "energy1_input"))
            if energy_uj is not None:
                watts = None
                if self._prev_ts is not None and self._prev_hwmon_uj is not None:
                    dt = now - self._prev_ts
                    if dt > 0.05 and energy_uj >= self._prev_hwmon_uj:
                        watts = (energy_uj - self._prev_hwmon_uj) / (dt * 1_000_000.0)
                self._prev_hwmon_uj = energy_uj
                return watts

        # 3) Intel iGPU RAPL uncore (some distros need permission; skip and return None if denied)
        if self._rapl_energy_path:
            energy_uj = read_int(self._rapl_energy_path)
            if energy_uj is not None:
                watts = None
                if self._prev_ts is not None and self._prev_rapl_uj is not None:
                    dt = now - self._prev_ts
                    if dt > 0.05 and energy_uj >= self._prev_rapl_uj:
                        watts = (energy_uj - self._prev_rapl_uj) / (dt * 1_000_000.0)
                self._prev_rapl_uj = energy_uj
                return watts

        return None

    def collect(
        self,
        fdinfo: Optional[DeviceFdinfoSummary],
        now: float,
        max_procs: int,
    ) -> dict:
        dev_dir = self.device.device_dir
        pstate = runtime_status(dev_dir) or "active"
        backend = f"{self.device.driver or 'intel'}-sysfs+fdinfo"
        snap = empty_gpu_snapshot(self.device, backend=backend, power_state=pstate)

        # D3 / Runtime Suspend zero-wake protection
        if pstate == "suspended":
            self._prev_ts = now
            return snap

        # 1) Load: prefer DRM fdinfo real engine execution time (no root, not affected by desktop refresh blocking RC6),
        #    fallback to RC6 activity estimate only if current kernel lacks fdinfo engine fields.
        rc6_gfx, rc6_media = self._read_rc6_busy(now)
        has_fd_engines = bool(fdinfo and fdinfo.has_engine_stats)
        fd_gfx = fdinfo.total_gfx_pct if fdinfo else 0.0
        fd_media = fdinfo.total_media_pct if fdinfo else 0.0

        snap["load"]["gfx"] = round(fd_gfx if has_fd_engines else (rc6_gfx or 0.0), 1)
        snap["load"]["media"] = round(fd_media if has_fd_engines else (rc6_media or 0.0), 1)

        # 2) Clocks
        act_freq, max_freq = self._read_freqs()
        snap["clk"]["sclk"] = round_or_none(act_freq, 0)
        snap["clk"]["max"] = round_or_none(max_freq, 0)

        # 3) PCIe (dGPU usually has valid PCIe speed; iGPU empty)
        if self.device.gpu_type == "dGPU":
            snap["pcie"] = parse_pcie_link(dev_dir)

        # 4) hwmon & RAPL sensors
        hwmon_dir = self._resolve_hwmon()
        hw = read_hwmon_sensors(hwmon_dir)

        temps = hw["temp"]
        if temps:
            edge = temps.get("edge") or temps.get("pkg") or temps.get("temp1")
            if edge is None:
                edge = next((v for k, v in temps.items() if not k.endswith("_crit")), None)
            snap["temp"]["edge"] = round_or_none(edge)
            snap["temp"]["mem"] = round_or_none(temps.get("vram", temps.get("mem")))

        snap["fan"]["rpm"] = round_or_none(hw["fan"].get("rpm"), 0)
        snap["fan"]["max"] = round_or_none(hw["fan"].get("max"), 0)
        snap["power"]["avg"] = round_or_none(self._read_power_w(hw, hwmon_dir, now), 1)

        # 5) VRAM / shared memory
        has_local = bool(fdinfo and fdinfo.has_local_vram) or (self.device.gpu_type == "dGPU")
        if has_local:
            vram_used = fdinfo.total_vram_mib if fdinfo else 0.0
            gtt_used = fdinfo.total_gtt_mib if fdinfo else 0.0
            # Some Arc dGPU kernels expose lmem_total_bytes
            lmem_bytes = read_int(os.path.join(dev_dir, "lmem_total_bytes"))
            vram_total = round(lmem_bytes / (1024.0 * 1024.0), 1) if lmem_bytes else 0.0
            snap["vram"]["used"] = round(vram_used, 1)
            snap["vram"]["total"] = vram_total
            snap["vram"]["gtt_used"] = round(gtt_used, 1)
            snap["vram"]["gtt_total"] = self._shared_total_mib
            snap["vram"]["shared_only"] = False
        else:
            shared_used = fdinfo.total_gtt_mib if fdinfo else 0.0
            snap["vram"]["used"] = round(shared_used, 1)
            snap["vram"]["total"] = self._shared_total_mib
            snap["vram"]["gtt_used"] = round(shared_used, 1)
            snap["vram"]["gtt_total"] = self._shared_total_mib
            snap["vram"]["shared_only"] = True

        # 6) Process list
        if fdinfo is not None:
            snap["totals"]["vram"] = fdinfo.total_vram_mib if has_local else fdinfo.total_gtt_mib
            snap["totals"]["gtt"] = fdinfo.total_gtt_mib
            snap["totals"]["gfx"] = fdinfo.total_gfx_pct
            snap["procs"] = fdinfo.procs[:max_procs]
            snap["proc_count"] = len(fdinfo.procs)

        self._prev_ts = now
        return snap
