// SPDX-FileCopyrightText: 2026 haoyn231
// SPDX-License-Identifier: MIT
//
// Popup content: multi-GPU switch bar (if 2+ GPUs) → GPU summary → VRAM/shared memory bar → load trend → adaptive sensors → process usage.
// All colors come from Kirigami.Theme; light/dark theme switches apply instantly.

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.extras as PlasmaExtras

PlasmaExtras.Representation {
    id: page

    signal selectGpu(string gpuId)

    property var snap: null            // Top-level Schema v2 snapshot (used for error state and interval)
    property var gpus: []              // Array of all discovered GPUs
    property var activeGpu: null       // Currently selected GPU object
    property int maxProcs: 12
    property string preferredSort: "vram"
    property bool active: true

    readonly property bool ready: activeGpu !== null
    readonly property bool suspended: ready && activeGpu.power_state === "suspended"
    readonly property color textColor: Kirigami.Theme.textColor
    readonly property color accentColor: Kirigami.Theme.highlightColor
    readonly property color dimColor: Qt.rgba(textColor.r, textColor.g, textColor.b, 0.6)
    readonly property color faintColor: Qt.rgba(textColor.r, textColor.g, textColor.b, 0.4)
    readonly property color hairline: Qt.rgba(textColor.r, textColor.g, textColor.b, 0.12)

    readonly property var load: ready ? activeGpu.load : ({ gfx: 0, mem: 0, media: 0 })
    readonly property var vram: ready ? activeGpu.vram : ({ used: 0, total: 0, gtt_used: 0, gtt_total: 0, shared_only: false })
    readonly property var temp: ready ? activeGpu.temp : ({ edge: null, junction: null, mem: null })
    readonly property var power: ready ? activeGpu.power : ({ avg: null, gfx: null })
    readonly property var fan: ready ? activeGpu.fan : ({ rpm: null, max: null })
    readonly property var clk: ready ? activeGpu.clk : ({ sclk: null, mclk: null, fclk: null, max: null })
    readonly property var history: ready && activeGpu.hist ? activeGpu.hist.gfx : []
    readonly property int historySeconds: Math.round(page.history.length * (snap && snap.interval ? snap.interval : 1))

    readonly property real vramFraction: vram.total > 0 ? vram.used / vram.total : 0
    readonly property color loadColor: load.gfx >= 90 ? Kirigami.Theme.negativeTextColor
                                     : (load.gfx >= 70 ? Kirigami.Theme.neutralTextColor : accentColor)
    readonly property color vramColor: vramFraction >= 0.9 ? Kirigami.Theme.negativeTextColor
                                     : (vramFraction >= 0.75 ? Kirigami.Theme.neutralTextColor : accentColor)
    readonly property color tempColor: temp.edge === null || temp.edge === undefined ? dimColor
                                     : (temp.edge >= 85 ? Kirigami.Theme.negativeTextColor
                                        : (temp.edge >= 70 ? Kirigami.Theme.neutralTextColor : textColor))

    // Dynamically generate StatTiles based on sensors the current GPU actually has, avoiding a screen of "—" on iGPUs
    readonly property var sensorTiles: {
        if (!ready || suspended) {
            return [];
        }
        const items = [];
        const has = (v) => v !== null && v !== undefined && !isNaN(v);

        if (has(power.avg)) {
            items.push({ title: qsTr("Power"), value: fixed(power.avg, power.avg < 10 ? 1 : 0), unit: "W" });
        }
        if (has(temp.junction)) {
            items.push({ title: qsTr("Junction"), value: fixed(temp.junction, 0), unit: "°C" });
        }
        if (has(temp.mem)) {
            items.push({ title: qsTr("VRAM temp"), value: fixed(temp.mem, 0), unit: "°C" });
        }
        if (has(fan.rpm)) {
            items.push({ title: qsTr("Fan"), value: fixed(fan.rpm, 0), unit: "RPM" });
        }
        if (has(clk.sclk)) {
            items.push({ title: qsTr("Core clock"), value: fixed(clk.sclk, 0), unit: "MHz" });
        }
        if (has(clk.mclk)) {
            items.push({ title: qsTr("Mem clock"), value: fixed(clk.mclk, 0), unit: "MHz" });
        }
        if (has(activeGpu.volt)) {
            items.push({ title: qsTr("Voltage"), value: fixed(activeGpu.volt, 0), unit: "mV" });
        }
        if (!vram.shared_only && vram.gtt_total > 0) {
            items.push({ title: "GTT", value: fixed(vram.gtt_used, 0), unit: "MiB" });
        }

        // For GPUs with fewer sensors (like iGPUs), add max clock and media load to fill a clean 4-tile row
        if (items.length < 4 && has(clk.max)) {
            items.push({ title: qsTr("Max clock"), value: fixed(clk.max, 0), unit: "MHz" });
        }
        if (items.length < 4) {
            items.push({ title: qsTr("Media engine"), value: fixed(load.media, 0), unit: "%" });
        }
        if (items.length < 4 && vram.shared_only) {
            items.push({ title: qsTr("Shared used"), value: fixed(vram.used, 0), unit: "MiB" });
        }
        return items;
    }

    function fixed(value, digits) {
        if (value === null || value === undefined || isNaN(value)) {
            return "—";
        }
        return digits > 0 ? Number(value).toFixed(digits) : String(Math.round(value));
    }

    function gib(mib) {
        return (mib / 1024).toFixed(1) + " G";
    }

    function metaLine() {
        if (!ready) {
            if (snap === null) {
                return qsTr("Starting collector…");
            }
            return snap.error ? qsTr("Collector unavailable") : qsTr("Reading GPU data…");
        }
        if (suspended) {
            return [activeGpu.chip, activeGpu.type, qsTr("Suspended (zero-wake)")].filter(Boolean).join("  ·  ");
        }
        const parts = [];
        if (activeGpu.chip) {
            parts.push(activeGpu.chip);
        }
        if (activeGpu.type) {
            parts.push(activeGpu.type);
        }
        if (activeGpu.pcie) {
            parts.push(activeGpu.pcie);
        }
        return parts.join("  ·  ");
    }

    Layout.minimumWidth: Kirigami.Units.gridUnit * 21
    Layout.preferredWidth: Kirigami.Units.gridUnit * 25
    Layout.maximumWidth: Kirigami.Units.gridUnit * 34
    Layout.minimumHeight: Kirigami.Units.gridUnit * 22
    Layout.preferredHeight: Kirigami.Units.gridUnit * 31

    contentItem: Item {
        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Math.round(Kirigami.Units.gridUnit * 0.85)
            spacing: Kirigami.Units.largeSpacing

            // ---------------- Multi-GPU switch bar (shown when 2+ GPUs detected) ----------------
            RowLayout {
                Layout.fillWidth: true
                visible: page.gpus.length > 1
                spacing: Kirigami.Units.smallSpacing

                Repeater {
                    model: page.gpus

                    delegate: Rectangle {
                        id: pill

                        required property var modelData
                        readonly property bool selected: page.activeGpu !== null && modelData.id === page.activeGpu.id
                        readonly property bool cardSuspended: modelData.power_state === "suspended"

                        Layout.fillWidth: true
                        implicitHeight: Math.round(Kirigami.Units.gridUnit * 1.75)
                        radius: Kirigami.Units.smallSpacing
                        color: selected
                               ? Qt.rgba(page.accentColor.r, page.accentColor.g, page.accentColor.b, 0.18)
                               : (pillHover.hovered
                                  ? Qt.rgba(page.textColor.r, page.textColor.g, page.textColor.b, 0.08)
                                  : Qt.rgba(page.textColor.r, page.textColor.g, page.textColor.b, 0.04))
                        border.width: 1
                        border.color: selected
                                      ? Qt.rgba(page.accentColor.r, page.accentColor.g, page.accentColor.b, 0.5)
                                      : Qt.rgba(page.textColor.r, page.textColor.g, page.textColor.b, 0.1)

                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: Kirigami.Units.smallSpacing * 1.5
                            anchors.rightMargin: Kirigami.Units.smallSpacing * 1.5
                            spacing: Kirigami.Units.smallSpacing

                            Text {
                                Layout.fillWidth: true
                                text: pill.modelData.short_name || pill.modelData.name
                                color: pill.selected ? page.accentColor : page.textColor
                                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.6)
                                font.bold: pill.selected
                                elide: Text.ElideRight
                            }

                            Text {
                                text: pill.cardSuspended ? qsTr("Suspended") : Math.round(pill.modelData.load.gfx) + "%"
                                color: pill.selected ? page.accentColor : page.dimColor
                                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.56)
                                font.features: ({ "tnum": 1 })
                            }
                        }

                        HoverHandler {
                            id: pillHover
                            cursorShape: Qt.PointingHandCursor
                        }

                        TapHandler {
                            onTapped: page.selectGpu(pill.modelData.id)
                        }
                    }
                }
            }

            // ---------------- Header: load ring + model + temperature/Suspended badge ----------------
            RowLayout {
                Layout.fillWidth: true
                spacing: Math.round(Kirigami.Units.gridUnit * 0.7)

                Item {
                    Layout.preferredWidth: Math.round(Kirigami.Units.gridUnit * 2.6)
                    Layout.preferredHeight: Layout.preferredWidth

                    RingGauge {
                        anchors.fill: parent
                        value: page.suspended ? 0 : page.load.gfx
                        color: page.suspended ? page.dimColor : page.loadColor
                        opacity: page.ready && !page.suspended ? 1 : 0.35
                    }

                    Text {
                        anchors.centerIn: parent
                        text: !page.ready ? "—" : (page.suspended ? "Zzz" : Math.round(page.load.gfx) + "%")
                        color: page.suspended ? page.dimColor : page.textColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.62)
                        font.bold: true
                    }
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        Layout.fillWidth: true
                        text: page.ready ? page.activeGpu.name : qsTr("GPU Monitor")
                        color: page.textColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.84)
                        font.bold: true
                        elide: Text.ElideRight
                    }

                    Text {
                        Layout.fillWidth: true
                        text: page.metaLine()
                        color: page.dimColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.58)
                        elide: Text.ElideRight
                    }
                }

                Rectangle {
                    visible: page.ready && (page.suspended || (page.temp.edge !== null && page.temp.edge !== undefined))
                    implicitWidth: badgeLabel.implicitWidth + Kirigami.Units.smallSpacing * 3
                    implicitHeight: Kirigami.Units.gridUnit * 1.6
                    radius: height / 2
                    readonly property color badgeColor: page.suspended ? page.dimColor : page.tempColor
                    color: Qt.rgba(badgeColor.r, badgeColor.g, badgeColor.b, 0.14)
                    border.width: 1
                    border.color: Qt.rgba(badgeColor.r, badgeColor.g, badgeColor.b, 0.3)

                    Text {
                        id: badgeLabel
                        anchors.centerIn: parent
                        text: page.suspended ? qsTr("Suspended") : page.fixed(page.temp.edge, 0) + " °C"
                        color: parent.badgeColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.62)
                        font.bold: true
                    }
                }
            }

            // ---------------- VRAM / Shared memory bar ----------------
            MeterBar {
                visible: page.ready && !page.suspended && page.vram.total > 0
                title: page.vram.shared_only ? qsTr("Shared memory") : qsTr("VRAM")
                value: page.gib(page.vram.used) + " / " + page.gib(page.vram.total)
                caption: Math.round(page.vramFraction * 100) + "%"
                fraction: page.vramFraction
                barColor: page.vramColor
                textColor: page.textColor
            }

            // ---------------- Load trend ----------------
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                visible: page.ready && !page.suspended && page.history.length > 1

                RowLayout {
                    Layout.fillWidth: true

                    Text {
                        text: qsTr("GPU load")
                        color: page.faintColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
                    }

                    Item { Layout.fillWidth: true }

                    Text {
                        text: qsTr("Last %1 s").arg(page.historySeconds)
                        color: page.faintColor
                        font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
                    }
                }

                Sparkline {
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.round(Kirigami.Units.gridUnit * 1.7)
                    values: page.history
                    lineColor: page.loadColor
                }
            }

            // ---------------- Adaptive sensor tiles ----------------
            GridLayout {
                Layout.fillWidth: true
                visible: page.sensorTiles.length > 0
                columns: Math.min(4, Math.max(2, page.sensorTiles.length))
                columnSpacing: Kirigami.Units.smallSpacing
                rowSpacing: Kirigami.Units.smallSpacing

                Repeater {
                    model: page.sensorTiles

                    delegate: StatTile {
                        required property var modelData
                        title: modelData.title
                        value: modelData.value
                        unit: modelData.unit
                        textColor: page.textColor
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                visible: page.ready && !page.suspended
                color: page.hairline
            }

            // ---------------- Processes ----------------
            ProcessList {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: page.ready && !page.suspended
                snap: page.activeGpu
                maxProcs: page.maxProcs
                preferredSort: page.preferredSort
                active: page.active
            }

            // ---------------- Suspended state message ----------------
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: page.ready && page.suspended
                spacing: Kirigami.Units.smallSpacing

                Item { Layout.fillHeight: true }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: qsTr("GPU is in deep suspend (D3)")
                    color: page.textColor
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.72)
                    font.bold: true
                    wrapMode: Text.WordWrap
                }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: qsTr("Sensors skipped to save power; resumes when a program uses this GPU.")
                    color: page.dimColor
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.58)
                    wrapMode: Text.WordWrap
                }

                Item { Layout.fillHeight: true }
            }

            // ---------------- Error / waiting state ----------------
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !page.ready
                spacing: Kirigami.Units.smallSpacing

                Item { Layout.fillHeight: true }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: page.snap === null ? qsTr("Starting collector…") : (page.snap.error || qsTr("Unknown error"))
                    color: page.textColor
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.75)
                    font.bold: true
                    wrapMode: Text.WordWrap
                }

                Text {
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    visible: page.snap !== null && !!page.snap.hint
                    text: page.snap !== null ? (page.snap.hint || "") : ""
                    color: page.dimColor
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.6)
                    wrapMode: Text.WordWrap
                }

                Item { Layout.fillHeight: true }
            }
        }
    }
}
