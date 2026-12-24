# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""Lightweight kernel sysfs / hwmon / proc reader, no external deps."""

from __future__ import annotations

import os
import re
from typing import Dict, Optional, Tuple

# Map PCIe speed GT/s to generation
_PCIE_GEN_BY_GTS = {
    2.5: 1,
    5.0: 2,
    8.0: 3,
    16.0: 4,
    32.0: 5,
    64.0: 6,
}

_MEM_UNIT_TO_MIB = {
    "b": 1.0 / (1024.0 * 1024.0),
    "kib": 1.0 / 1024.0,
    "kb": 1.0 / 1024.0,
    "mib": 1.0,
    "mb": 1.0,
    "gib": 1024.0,
    "gb": 1024.0,
}


def read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read().strip()
    except OSError:
        return None


def read_int(path: str) -> Optional[int]:
    raw = read_text(path)
    if raw is None:
        return None
    try:
        return int(raw, 0)
    except ValueError:
        return None


def read_float(path: str) -> Optional[float]:
    raw = read_text(path)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def round_or_none(value: Optional[float], digits: int = 1) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), digits)


def runtime_status(device_dir: str) -> str:
    """Read PCI device runtime power state (active / suspended / unsupported / "").

    Reading power/runtime_status does not wake D3-suspended devices; first gate of zero-wake protection.
    """
    return read_text(os.path.join(device_dir, "power", "runtime_status")) or ""


def is_suspended(device_dir: str) -> bool:
    return runtime_status(device_dir) == "suspended"


def parse_pcie_link(device_dir: str) -> str:
    """Build text like 'PCIe 5.0 ×16' from current_link_speed and current_link_width."""
    speed_raw = read_text(os.path.join(device_dir, "current_link_speed"))
    width_raw = read_text(os.path.join(device_dir, "current_link_width"))
    if not speed_raw or not width_raw:
        return ""
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*GT/s", speed_raw, re.IGNORECASE)
    if not match:
        return ""
    try:
        gts = float(match.group(1))
        width = int(width_raw)
    except ValueError:
        return ""
    if width <= 0:
        return ""
    gen = _PCIE_GEN_BY_GTS.get(gts)
    if gen is None:
        return f"{gts:g} GT/s ×{width}"
    return f"PCIe {gen}.0 ×{width}"


def find_hwmon_dir(device_dir: str) -> Optional[str]:
    hwmon_root = os.path.join(device_dir, "hwmon")
    try:
        entries = sorted(os.listdir(hwmon_root))
    except OSError:
        return None
    for entry in entries:
        if entry.startswith("hwmon"):
            candidate = os.path.join(hwmon_root, entry)
            if os.path.isdir(candidate):
                return candidate
    return None


def read_hwmon_sensors(hwmon_dir: Optional[str]) -> Dict[str, Dict[str, Optional[float]]]:
    """Scan hwmon dirs, organize sensor readings by category and label.

    Example return:
        {
            "temp": {"edge": 26.0, "junction": 28.0, "mem": 48.0, "edge_crit": 110.0},
            "power": {"avg": 8.0, "input": None},
            "fan": {"rpm": 0.0, "max": 3200.0},
            "freq": {"sclk": 500.0, "mclk": 96.0},
            "volt": {"vddgfx": 703.0},
        }
    """
    result: Dict[str, Dict[str, Optional[float]]] = {
        "temp": {},
        "power": {},
        "fan": {},
        "freq": {},
        "volt": {},
    }
    if not hwmon_dir or not os.path.isdir(hwmon_dir):
        return result

    try:
        names = set(os.listdir(hwmon_dir))
    except OSError:
        return result

    # Temperature (millidegree C -> degree C)
    for idx in range(1, 10):
        input_name = f"temp{idx}_input"
        if input_name not in names:
            continue
        val = read_int(os.path.join(hwmon_dir, input_name))
        if val is None:
            continue
        label = (read_text(os.path.join(hwmon_dir, f"temp{idx}_label")) or f"temp{idx}").lower()
        result["temp"][label] = val / 1000.0
        crit_name = f"temp{idx}_crit"
        if crit_name in names:
            crit = read_int(os.path.join(hwmon_dir, crit_name))
            if crit is not None:
                result["temp"][f"{label}_crit"] = crit / 1000.0

    # Power (microwatt -> watt)
    for key, fname in (("avg", "power1_average"), ("input", "power1_input")):
        if fname in names:
            val = read_int(os.path.join(hwmon_dir, fname))
            if val is not None:
                result["power"][key] = val / 1_000_000.0

    # Fan (RPM)
    if "fan1_input" in names:
        val = read_int(os.path.join(hwmon_dir, "fan1_input"))
        if val is not None:
            result["fan"]["rpm"] = float(val)
    if "fan1_max" in names:
        val = read_int(os.path.join(hwmon_dir, "fan1_max"))
        if val is not None:
            result["fan"]["max"] = float(val)

    # Clock (Hz -> MHz)
    for idx in range(1, 6):
        input_name = f"freq{idx}_input"
        if input_name not in names:
            continue
        val = read_int(os.path.join(hwmon_dir, input_name))
        if val is None:
            continue
        label = (read_text(os.path.join(hwmon_dir, f"freq{idx}_label")) or f"freq{idx}").lower()
        result["freq"][label] = val / 1_000_000.0

    # Voltage (mV)
    for idx in range(0, 4):
        input_name = f"in{idx}_input"
        if input_name not in names:
            continue
        val = read_int(os.path.join(hwmon_dir, input_name))
        if val is None:
            continue
        label = (read_text(os.path.join(hwmon_dir, f"in{idx}_label")) or f"in{idx}").lower()
        result["volt"][label] = float(val)

    return result


def parse_mem_mib(raw_value: str) -> float:
    """Parse DRM fdinfo memory field (e.g. '167584 KiB' / '2 MiB' / '0') to MiB."""
    parts = raw_value.strip().split()
    if not parts:
        return 0.0
    try:
        amount = float(parts[0])
    except ValueError:
        return 0.0
    if len(parts) < 2:
        return amount / (1024.0 * 1024.0)
    factor = _MEM_UNIT_TO_MIB.get(parts[1].lower(), 0.0)
    return amount * factor


def read_meminfo_total_mib(meminfo_path: str = "/proc/meminfo") -> float:
    """Read total system RAM (MiB) for iGPU shared memory limit estimate."""
    raw = read_text(meminfo_path)
    if not raw:
        return 0.0
    for line in raw.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return float(parts[1]) / 1024.0
                except ValueError:
                    return 0.0
    return 0.0


def proc_meta(pid: int, proc_root: str = "/proc") -> Tuple[str, int, str]:
    """Read /proc/<pid> for (cmdline, ppid, comm); return empty if process gone."""
    cmdline = ""
    comm = ""
    ppid = 0
    pid_dir = os.path.join(proc_root, str(pid))
    try:
        with open(os.path.join(pid_dir, "comm"), "rb") as handle:
            comm = handle.read(64).decode("utf-8", "replace").strip()
    except OSError:
        pass
    try:
        with open(os.path.join(pid_dir, "cmdline"), "rb") as handle:
            cmdline = handle.read(600).replace(b"\0", b" ").decode("utf-8", "replace").strip()
    except OSError:
        pass
    try:
        with open(os.path.join(pid_dir, "stat"), "rb") as handle:
            raw = handle.read(2048)
        ppid = int(raw[raw.rindex(b")") + 2 :].split()[1])
    except (OSError, ValueError, IndexError):
        ppid = 0
    if len(cmdline) > 400:
        cmdline = cmdline[:399] + "…"
    return cmdline, ppid, comm
