# SPDX-FileCopyrightText: 2026 haoyn231
# SPDX-License-Identifier: MIT
"""Zero-overhead DRM fdinfo tracker: readlink filter + known fd cache, ~1.4 ms/frame single-process collection.

Supports standard Linux DRM fdinfo spec (amdgpu / i915 / xe):
- Strict dedup by (pid, drm-pdev, drm-client-id), avoid double-counting VRAM and engine time for one process.
- Compute per-process and card-wide GFX / Media / Encode / Decode utilization from monotonic frame delta.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .sysfs_utils import parse_mem_mib, proc_meta

RESCAN_INTERVAL = 3.0  # Scan /proc/*/fd every 3 s to discover new DRI processes


@dataclass
class ClientRaw:
    pid: int
    client_id: str
    driver: str
    pdev: str
    vram_mib: float = 0.0
    gtt_mib: float = 0.0
    engines_ns: Dict[str, int] = field(default_factory=dict)
    capacities: Dict[str, int] = field(default_factory=dict)


@dataclass
class DeviceFdinfoSummary:
    procs: List[dict] = field(default_factory=list)
    total_vram_mib: float = 0.0
    total_gtt_mib: float = 0.0
    total_gfx_pct: float = 0.0
    total_media_pct: float = 0.0
    has_local_vram: bool = False
    has_engine_stats: bool = False


def parse_fdinfo_text(pid: int, text: str) -> Optional[ClientRaw]:
    """Parse one /proc/<pid>/fdinfo/<fd> text; return None for non-DRM client."""
    if "drm-driver:" not in text:
        return None

    driver = ""
    client_id = ""
    pdev = ""
    vram_mib = 0.0
    gtt_mib = 0.0
    has_resident_vram = False
    has_resident_gtt = False
    engines_ns: Dict[str, int] = {}
    capacities: Dict[str, int] = {}

    for line in text.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()

        if key == "drm-driver":
            driver = val
        elif key == "drm-client-id":
            client_id = val
        elif key == "drm-pdev":
            pdev = val
        # Prefer resident (actual physical memory), then legacy drm-memory-*
        elif key in ("drm-resident-vram", "drm-resident-vram0", "drm-resident-local0"):
            vram_mib += parse_mem_mib(val)
            has_resident_vram = True
        elif key == "drm-memory-vram" and not has_resident_vram:
            vram_mib = parse_mem_mib(val)
        elif key in ("drm-resident-gtt", "drm-resident-system0", "drm-resident-system"):
            gtt_mib += parse_mem_mib(val)
            has_resident_gtt = True
        elif key == "drm-memory-gtt" and not has_resident_gtt:
            gtt_mib = parse_mem_mib(val)
        elif key.startswith("drm-engine-capacity-"):
            eng_name = key[len("drm-engine-capacity-") :]
            try:
                capacities[eng_name] = max(1, int(val))
            except ValueError:
                pass
        elif key.startswith("drm-engine-"):
            eng_name = key[len("drm-engine-") :]
            parts = val.split()
            if parts:
                try:
                    ns = int(parts[0])
                    engines_ns[eng_name] = engines_ns.get(eng_name, 0) + ns
                except ValueError:
                    pass

    if not driver or not pdev:
        return None
    return ClientRaw(
        pid=pid,
        client_id=client_id or "0",
        driver=driver,
        pdev=pdev,
        vram_mib=vram_mib,
        gtt_mib=gtt_mib,
        engines_ns=engines_ns,
        capacities=capacities,
    )


def _classify_engine(name: str) -> str:
    """Classify each driver engine name into gfx / media / enc / dec."""
    low = name.lower()
    if low in ("gfx", "render", "compute", "rcs", "ccs"):
        return "gfx"
    if low in ("enc", "encode", "vcn_enc"):
        return "enc"
    if low in ("dec", "decode", "vcn_dec"):
        return "dec"
    if low in ("video", "video-enhance", "media", "vcn", "vcn_unified", "jpeg", "vpe"):
        return "media"
    return ""


class FdinfoTracker:
    """Zero-overhead fdinfo tracker with DRI fd cache and process metadata cache."""

    def __init__(self, proc_root: str = "/proc", rescan_interval: float = RESCAN_INTERVAL):
        self.proc_root = proc_root
        self.rescan_interval = rescan_interval
        self._known_fds: Set[Tuple[int, str]] = set()
        self._last_rescan: float = 0.0
        self._prev_clients: Dict[Tuple[int, str, str], Tuple[float, Dict[str, int]]] = {}
        self._meta_cache: Dict[int, Tuple[str, int, str]] = {}

    def _rescan_dri_fds(self) -> Set[Tuple[int, str]]:
        """Find fds pointing to /dev/dri/* only via readlink, avoid opening thousands of unrelated fdinfo."""
        discovered: Set[Tuple[int, str]] = set()
        try:
            entries = os.listdir(self.proc_root)
        except OSError:
            return discovered

        for entry in entries:
            if not entry.isdigit():
                continue
            pid = int(entry)
            fd_dir = os.path.join(self.proc_root, entry, "fd")
            try:
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            for fd in fds:
                try:
                    target = os.readlink(os.path.join(fd_dir, fd))
                except OSError:
                    continue
                if target.startswith("/dev/dri/"):
                    discovered.add((pid, fd))
        return discovered

    def _get_proc_meta(self, pid: int) -> Tuple[str, int, str]:
        cached = self._meta_cache.get(pid)
        if cached is not None:
            return cached
        meta = proc_meta(pid, self.proc_root)
        self._meta_cache[pid] = meta
        return meta

    def sample(
        self,
        now: Optional[float] = None,
        force_rescan: bool = False,
        target_pdevs: Optional[Set[str]] = None,
    ) -> Dict[str, DeviceFdinfoSummary]:
        """Collect process and engine usage for all (or specified) PCI devices.

        Returns { pci_address: DeviceFdinfoSummary }.
        """
        ts = time.monotonic() if now is None else now
        if force_rescan or not self._known_fds or (ts - self._last_rescan) >= self.rescan_interval:
            self._known_fds = self._rescan_dri_fds()
            self._last_rescan = ts
            # Clean metadata cache of exited processes
            alive_pids = {pid for pid, _ in self._known_fds}
            self._meta_cache = {p: m for p, m in self._meta_cache.items() if p in alive_pids}

        # Dedup by (pid, pdev, client_id)
        dedup: Dict[Tuple[int, str, str], ClientRaw] = {}
        dead_fds: List[Tuple[int, str]] = []

        for pid, fd in list(self._known_fds):
            fdinfo_path = os.path.join(self.proc_root, str(pid), "fdinfo", fd)
            try:
                with open(fdinfo_path, "r", encoding="utf-8", errors="replace") as handle:
                    text = handle.read()
            except OSError:
                dead_fds.append((pid, fd))
                continue

            parsed = parse_fdinfo_text(pid, text)
            if parsed is None:
                # This fd may have been reused for a non-DRI file
                dead_fds.append((pid, fd))
                continue
            if target_pdevs is not None and parsed.pdev not in target_pdevs:
                continue

            key = (pid, parsed.pdev, parsed.client_id)
            if key not in dedup:
                dedup[key] = parsed

        for dead in dead_fds:
            self._known_fds.discard(dead)

        # Aggregate different client_id of same process by (pdev, pid)
        per_dev_pid: Dict[str, Dict[int, dict]] = {}
        dev_has_local_vram: Dict[str, bool] = {}
        dev_has_engines: Dict[str, bool] = {}
        next_prev: Dict[Tuple[int, str, str], Tuple[float, Dict[str, int]]] = {}

        for key, client in dedup.items():
            pid, pdev, _cid = key
            next_prev[key] = (ts, client.engines_ns)
            if client.engines_ns:
                dev_has_engines[pdev] = True

            gfx_pct = 0.0
            media_pct = 0.0
            enc_pct = 0.0
            dec_pct = 0.0

            prev = self._prev_clients.get(key)
            if prev is not None:
                prev_ts, prev_engines = prev
                dt_ns = (ts - prev_ts) * 1e9
                if dt_ns > 0:
                    for eng_name, cur_ns in client.engines_ns.items():
                        prev_ns = prev_engines.get(eng_name)
                        if prev_ns is None or cur_ns < prev_ns:
                            continue
                        cap = client.capacities.get(eng_name, 1)
                        pct = ((cur_ns - prev_ns) / (dt_ns * cap)) * 100.0
                        pct = max(0.0, min(100.0, pct))
                        bucket = _classify_engine(eng_name)
                        if bucket == "gfx":
                            gfx_pct += pct
                        elif bucket == "enc":
                            enc_pct += pct
                            media_pct += pct
                        elif bucket == "dec":
                            dec_pct += pct
                            media_pct += pct
                        elif bucket == "media":
                            media_pct += pct

            if client.vram_mib > 0:
                dev_has_local_vram[pdev] = True

            dev_map = per_dev_pid.setdefault(pdev, {})
            entry = dev_map.get(pid)
            if entry is None:
                cmdline, ppid, comm = self._get_proc_meta(pid)
                name = comm or (os.path.basename(cmdline.split(" ")[0]) if cmdline else str(pid))
                entry = {
                    "pid": pid,
                    "name": name,
                    "cmd": cmdline,
                    "ppid": ppid,
                    "vram": 0.0,
                    "gtt": 0.0,
                    "gfx": 0.0,
                    "media": 0.0,
                    "enc": 0.0,
                    "dec": 0.0,
                }
                dev_map[pid] = entry

            entry["vram"] += client.vram_mib
            entry["gtt"] += client.gtt_mib
            entry["gfx"] += gfx_pct
            entry["media"] += media_pct
            entry["enc"] += enc_pct
            entry["dec"] += dec_pct

        self._prev_clients = next_prev

        results: Dict[str, DeviceFdinfoSummary] = {}
        for pdev, pid_map in per_dev_pid.items():
            has_local = dev_has_local_vram.get(pdev, False)
            procs: List[dict] = []
            total_vram = 0.0
            total_gtt = 0.0
            total_gfx = 0.0
            total_media = 0.0

            for entry in pid_map.values():
                vram = round(entry["vram"], 1)
                gtt = round(entry["gtt"], 1)
                gfx = round(min(100.0, entry["gfx"]), 1)
                media = round(min(100.0, entry["media"]), 1)
                enc = round(min(100.0, entry["enc"]), 1)
                dec = round(min(100.0, entry["dec"]), 1)

                total_vram += vram
                total_gtt += gtt
                total_gfx += gfx
                total_media += media

                # For iGPU (no dedicated VRAM), frontend "VRAM" column shows shared memory (gtt)
                display_mem = vram if has_local else gtt
                # Filter noisy processes that only inherited /dev/dri fd but use no memory or compute
                if display_mem <= 0.0 and gtt <= 0.0 and gfx <= 0.0 and media <= 0.0:
                    continue
                procs.append(
                    {
                        "pid": entry["pid"],
                        "name": entry["name"],
                        "cmd": entry["cmd"],
                        "ppid": entry["ppid"],
                        "vram": display_mem,
                        "gtt": gtt,
                        "gfx": gfx,
                        "media": media,
                        "enc": enc,
                        "dec": dec,
                    }
                )

            procs.sort(key=lambda item: (-item["vram"], -item["gfx"], item["pid"]))
            results[pdev] = DeviceFdinfoSummary(
                procs=procs,
                total_vram_mib=round(total_vram, 1),
                total_gtt_mib=round(total_gtt, 1),
                total_gfx_pct=round(min(100.0, total_gfx), 1),
                total_media_pct=round(min(100.0, total_media), 1),
                has_local_vram=has_local,
                has_engine_stats=dev_has_engines.get(pdev, False),
            )

        return results
