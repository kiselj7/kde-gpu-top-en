// SPDX-FileCopyrightText: 2026 haoyn231
// SPDX-License-Identifier: MIT
//
// GPU Monitor (org.hao.gputop) — main entry.
//
// Data path:
//   daemon(gpu-topd.py) --pure kernel sysfs/hwmon/fdinfo--> atomically writes snapshot.json (multi-GPU Schema v2)
//   QML --executable data engine--> `cat snapshot.json` --> panel (selected GPU) / popup (multi-GPU switch)

import QtQuick
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.plasma5support as P5Support

PlasmoidItem {
    id: root

    Plasmoid.backgroundHints: PlasmaCore.Types.DefaultBackground
    Plasmoid.title: i18n("GPU Monitor")

    preferredRepresentation: compactRepresentation

    // ---------------------------------------------------------------- Backend channel
    readonly property string scriptPath: {
        const url = String(Qt.resolvedUrl("../scripts/gpu-topd.py"));
        return url.replace(/^file:\/\//, "");
    }
    readonly property int sampleInterval: Math.max(1, Number(plasmoid.configuration.sampleInterval) || 1)
    readonly property string ensureCommand: "python3 " + root.quote(root.scriptPath)
        + " --ensure"
        + " --interval " + root.sampleInterval
        + " --guard"
    // Read slightly faster than sampling, delay invisible; duplicate snapshots filtered by timestamp
    readonly property int pollInterval: Math.max(400, Math.round(root.sampleInterval * 500))

    // When clicking GPU / VRAM numbers on panel, use this column as initial process list sort
    property string requestedSort: ""

    property string snapshotPath: ""
    property var snapshot: null
    property bool stalled: false

    readonly property var gpus: (snapshot !== null && snapshot.ok === true && snapshot.gpus)
                                ? snapshot.gpus : []
    readonly property string selectedGpuId: String(plasmoid.configuration.selectedGpuId || "")
    readonly property var activeGpu: {
        if (gpus.length === 0) {
            return null;
        }
        if (selectedGpuId !== "") {
            for (let i = 0; i < gpus.length; ++i) {
                if (gpus[i].id === selectedGpuId) {
                    return gpus[i];
                }
            }
        }
        return gpus[0];
    }

    readonly property bool ready: activeGpu !== null
    readonly property bool isSuspended: ready && activeGpu.power_state === "suspended"
    readonly property bool sharedOnly: ready && activeGpu.vram && activeGpu.vram.shared_only === true
    readonly property real gfxLoad: ready ? activeGpu.load.gfx : 0
    readonly property real vramPercent: ready && activeGpu.vram.total > 0
                                       ? activeGpu.vram.used / activeGpu.vram.total * 100 : 0
    readonly property string vramShort: ready
                                       ? (activeGpu.vram.used / 1024).toFixed(1) + " G"
                                       : "—"

    function selectGpu(gpuId) {
        if (!gpuId) {
            return;
        }
        plasmoid.configuration.selectedGpuId = String(gpuId);
    }

    function quote(value) {
        return "'" + String(value).replace(/'/g, "'\\''") + "'";
    }

    function consume(payload) {
        if (!payload) {
            return;
        }
        let parsed = null;
        try {
            parsed = JSON.parse(payload);
        } catch (error) {
            return;
        }
        if (parsed === null || typeof parsed !== "object") {
            return;
        }
        if (root.snapshot !== null && parsed.ts === root.snapshot.ts) {
            return;
        }
        root.snapshot = parsed;
        root.stalled = false;
    }

    function kickLauncher() {
        launcher.connectedSources = [];
        relaunch.restart();
    }

    // Start collector (idempotent), also keepalive every 15 s;
    // stdout is snapshot file path, reader starts reading after receiving it.
    P5Support.DataSource {
        id: launcher
        engine: "executable"
        interval: 15000
        connectedSources: [root.ensureCommand]
        onNewData: (source, data) => {
            if (data["exit code"] !== 0) {
                console.warn("gpu-topd ensure failed:", data.stderr);
                return;
            }
            const lines = String(data.stdout).trim().split("\n");
            const path = lines[lines.length - 1];
            if (path && path.charAt(0) === "/" && path !== root.snapshotPath) {
                root.snapshotPath = path;
            }
        }
    }

    P5Support.DataSource {
        id: reader
        engine: "executable"
        interval: root.pollInterval
        connectedSources: root.snapshotPath !== "" ? ["cat " + root.quote(root.snapshotPath)] : []
        onNewData: (source, data) => {
            if (data["exit code"] !== 0) {
                root.stalled = true;
                return;
            }
            root.consume(data.stdout);
        }
    }

    Timer {
        id: relaunch
        interval: 60
        repeat: false
        onTriggered: launcher.connectedSources = [root.ensureCommand]
    }

    Timer {
        interval: 2000
        repeat: true
        running: true
        onTriggered: {
            if (root.snapshotPath === "") {
                return;
            }
            const age = root.snapshot !== null ? Date.now() / 1000 - root.snapshot.ts : 999;
            root.stalled = age > Math.max(6, root.sampleInterval * 3);
            if (root.stalled) {
                root.kickLauncher();
            }
        }
    }

    Timer {
        interval: 4000
        repeat: false
        running: true
        onTriggered: {
            if (root.snapshotPath === "") {
                root.kickLauncher();
            }
        }
    }

    Timer {
        interval: 12000
        repeat: false
        running: true
        onTriggered: {
            if (root.snapshot === null) {
                root.snapshot = {
                    schema: 2,
                    ok: false,
                    ts: Date.now() / 1000,
                    gpus: [],
                    error: qsTr("Collector not responding"),
                    hint: qsTr("Troubleshoot with: python3 ") + root.scriptPath + " --status"
                };
            }
        }
    }

    // ---------------------------------------------------------------- Tooltip
    toolTipMainText: root.ready ? root.activeGpu.name : i18n("GPU Monitor")
    toolTipSubText: {
        if (!root.ready) {
            return root.snapshot !== null && root.snapshot.error
                   ? root.snapshot.error : i18n("Reading GPU data…");
        }
        const g = root.activeGpu;
        const lines = [];
        if (g.power_state === "suspended") {
            lines.push(i18n("Suspended (zero-wake)"));
        } else {
            const gpu = i18n("Load %1%", Math.round(g.load.gfx));
            const memLabel = g.vram.shared_only ? i18n("Shared memory") : i18n("VRAM");
            const mem = g.vram.total > 0
                        ? memLabel + " " + (g.vram.used / 1024).toFixed(1) + " / " + (g.vram.total / 1024).toFixed(1) + " GiB"
                        : memLabel + " " + (g.vram.used / 1024).toFixed(1) + " GiB";
            lines.push(gpu + "   ·   " + mem);

            const extra = [];
            if (g.temp.edge !== null && g.temp.edge !== undefined) {
                extra.push(Math.round(g.temp.edge) + " °C");
            }
            if (g.power.avg !== null && g.power.avg !== undefined) {
                extra.push(Number(g.power.avg).toFixed(g.power.avg < 10 ? 1 : 0) + " W");
            }
            if (g.clk.sclk !== null && g.clk.sclk !== undefined) {
                extra.push(Math.round(g.clk.sclk) + " MHz");
            }
            if (extra.length > 0) {
                lines.push(extra.join("   ·   "));
            }
        }

        // Also show other GPU summaries on multi-GPU
        if (root.gpus.length > 1) {
            for (let i = 0; i < root.gpus.length; ++i) {
                const other = root.gpus[i];
                if (other.id === g.id) {
                    continue;
                }
                const status = other.power_state === "suspended"
                               ? i18n("Suspended")
                               : Math.round(other.load.gfx) + "% · " + (other.vram.used / 1024).toFixed(1) + " G";
                lines.push(other.short_name + "：" + status);
            }
        }
        return lines.join("\n");
    }

    // ---------------------------------------------------------------- Presentation
    compactRepresentation: CompactRepresentation {
        gfxLoad: root.gfxLoad
        vramPercent: root.vramPercent
        vramText: {
            if (!root.ready) {
                return "—";
            }
            if (root.isSuspended) {
                return qsTr("Suspended");
            }
            return plasmoid.configuration.vramUnit === "absolute"
                   ? root.vramShort
                   : Math.round(root.vramPercent) + "%";
        }
        ready: root.ready
        suspended: root.isSuspended
        sharedOnly: root.sharedOnly
        showIcon: plasmoid.configuration.showIcon
        showLoad: plasmoid.configuration.showLoad
        showVram: plasmoid.configuration.showVram
        showLabels: plasmoid.configuration.showLabels
        vertical: plasmoid.formFactor === PlasmaCore.Types.Vertical

        onActivated: (sortKey) => {
            if (root.expanded) {
                root.expanded = false;
                return;
            }
            root.requestedSort = sortKey;
            root.expanded = true;
        }
    }

    fullRepresentation: FullRepresentation {
        snap: root.snapshot
        gpus: root.gpus
        activeGpu: root.activeGpu
        maxProcs: plasmoid.configuration.maxProcesses
        preferredSort: root.requestedSort !== "" ? root.requestedSort : plasmoid.configuration.sortKey
        active: root.expanded
        onSelectGpu: (gpuId) => root.selectGpu(gpuId)
    }
}
