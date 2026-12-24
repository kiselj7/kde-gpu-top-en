// SPDX-FileCopyrightText: 2026 haoyn231
// SPDX-License-Identifier: MIT
//
// Process usage list.
//
// Refresh strategy inspired by DankMaterialShell ProcessesView: rebuild model only when list is at top
// rebuild every second; once user scrolls down, freeze into static table to avoid reordering interrupting reading.
// Back to top (or click "Paused" hint) resumes live refresh.

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Item {
    id: section

    property var snap: null
    property int maxProcs: 12
    property string preferredSort: "vram"
    property bool active: true          // No rebuild when popup is closed

    property string sortKey: preferredSort
    property bool sortDesc: true
    property bool paused: false
    property int expandedPid: -1

    readonly property bool ready: snap !== null && snap !== undefined && snap.vram !== undefined
    readonly property bool sharedOnly: ready && snap.vram.shared_only === true
    readonly property real totalVram: ready && snap.vram.total > 0 ? snap.vram.total : 1
    readonly property int processCount: ready ? (snap.proc_count || 0) : 0
    readonly property color textColor: Kirigami.Theme.textColor
    readonly property color accentColor: Kirigami.Theme.highlightColor
    readonly property real pidWidth: Math.round(Kirigami.Units.gridUnit * 2.9)
    readonly property real gfxWidth: Math.round(Kirigami.Units.gridUnit * 2.4)
    readonly property real vramWidth: Math.round(Kirigami.Units.gridUnit * 4.2)

    property string lastSignature: ""

    implicitHeight: Kirigami.Units.gridUnit * 11
    implicitWidth: Kirigami.Units.gridUnit * 18

    onPreferredSortChanged: {
        sortKey = preferredSort;
        sortDesc = true;
        resume();
    }
    onSnapChanged: refresh()
    onActiveChanged: {
        if (active) {
            // Each popup open resets to the column selected on panel click, avoiding leftover manual sort
            sortKey = preferredSort;
            sortDesc = true;
            resume();
        }
    }

    function resume() {
        if (list.contentY > 0) {
            list.positionViewAtBeginning();
        }
        paused = false;
        lastSignature = "";
        refresh();
    }

    function setSort(key) {
        if (sortKey === key) {
            sortDesc = !sortDesc;
        } else {
            sortKey = key;
            sortDesc = true;
        }
        resume();
    }

    // Organize sorted processes into "what the model should look like"
    function wantedRows() {
        // Note: do not read ready binding here, binding value is still old at property change notification,
        // so compute directly from snap.
        const usable = snap !== null && snap !== undefined && snap.vram !== undefined;
        if (!usable || !snap.procs || snap.procs.length === 0) {
            return [];
        }
        const rows = snap.procs.slice(0);
        const key = sortKey;
        const desc = sortDesc;
        rows.sort(function (left, right) {
            let diff = 0;
            if (key === "gfx") {
                diff = left.gfx - right.gfx;
            } else if (key === "name") {
                const a = String(left.name).toLowerCase();
                const b = String(right.name).toLowerCase();
                diff = a < b ? -1 : (a > b ? 1 : 0);
            } else {
                diff = left.vram - right.vram;
            }
            if (diff === 0) {
                diff = left.pid - right.pid;
            }
            return desc ? -diff : diff;
        });

        const limited = rows.slice(0, Math.max(1, maxProcs));
        const vramTotal = snap.vram && snap.vram.total > 0 ? snap.vram.total : 1;
        const out = [];
        for (let i = 0; i < limited.length; ++i) {
            const item = limited[i];
            out.push({
                pid: item.pid,
                name: item.name,
                cmd: item.cmd,
                ppid: item.ppid,
                vram: item.vram,
                gtt: item.gtt,
                gfx: item.gfx,
                media: item.media,
                share: (item.vram / vramTotal) * 100
            });
        }
        return out;
    }

    // Incremental model sync instead of clear() + append() every second: latter destroys and rebuilds all delegates,
    // UI flickers frame by frame. Here only move positions, add/remove rows, change changed fields, row objects stay.
    function refresh() {
        if (!active || paused) {
            return;
        }
        const wanted = wantedRows();

        let signature = "";
        for (let i = 0; i < wanted.length; ++i) {
            const row = wanted[i];
            signature += row.pid + ":" + row.name + ":" + row.gfx + ":" + row.vram
                       + ":" + row.gtt + ":" + row.media + ":" + row.share.toFixed(1) + ";";
        }
        if (signature === lastSignature) {
            return;                        // No field changed, skip setProperty
        }
        lastSignature = signature;

        // 1) Align row order with pid sequence: move existing, insert new
        for (let i = 0; i < wanted.length; ++i) {
            if (i >= procModel.count) {
                procModel.append(wanted[i]);
                continue;
            }
            if (procModel.get(i).pid === wanted[i].pid) {
                continue;
            }
            let existing = -1;
            for (let j = i + 1; j < procModel.count; ++j) {
                if (procModel.get(j).pid === wanted[i].pid) {
                    existing = j;
                    break;
                }
            }
            if (existing >= 0) {
                procModel.move(existing, i, 1);
            } else {
                procModel.insert(i, wanted[i]);
            }
        }

        // 2) Remove extra tail
        if (procModel.count > wanted.length) {
            procModel.remove(wanted.length, procModel.count - wanted.length);
        }

        // 3) Update only truly changed fields
        for (let i = 0; i < wanted.length; ++i) {
            const current = procModel.get(i);
            const target = wanted[i];
            for (const key in target) {
                if (current[key] !== target[key]) {
                    procModel.setProperty(i, key, target[key]);
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Kirigami.Units.smallSpacing

        // ---------- Title bar ----------
        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            Text {
                text: qsTr("Processes")
                color: section.textColor
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.66)
                font.bold: true
            }

            Text {
                text: section.processCount
                visible: section.ready
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.45)
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.6)
            }

            Rectangle {
                visible: section.paused
                implicitWidth: pausedLabel.implicitWidth + Kirigami.Units.smallSpacing * 2
                implicitHeight: Kirigami.Units.gridUnit * 1.35
                radius: height / 2
                color: Qt.rgba(section.accentColor.r, section.accentColor.g, section.accentColor.b, 0.18)

                Text {
                    id: pausedLabel
                    anchors.centerIn: parent
                    text: qsTr("Paused · back to top")
                    color: section.accentColor
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.55)
                }

                TapHandler { onTapped: section.resume() }
            }

            Item { Layout.fillWidth: true }

            SortChip {
                text: section.sharedOnly ? qsTr("Memory") : qsTr("VRAM")
                active: section.sortKey === "vram"
                descending: section.sortDesc
                onClicked: section.setSort("vram")
            }

            SortChip {
                text: qsTr("GPU")
                active: section.sortKey === "gfx"
                descending: section.sortDesc
                onClicked: section.setSort("gfx")
            }
        }

        // ---------- Column headers ----------
        // Use exact same geometry as delegate (width - 10 scrollbar reserve, 4 margin left/right),
        // so column headers and values always align.
        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: headerRow.implicitHeight
            visible: section.ready

            RowLayout {
                id: headerRow
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.leftMargin: Kirigami.Units.smallSpacing
                width: Math.max(0, list.width - 10 - Kirigami.Units.smallSpacing * 2)
                spacing: Kirigami.Units.smallSpacing

            Text {
                Layout.fillWidth: true
                text: qsTr("Name")
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.36)
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
            }
            Text {
                Layout.preferredWidth: section.pidWidth
                horizontalAlignment: Text.AlignRight
                text: "PID"
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.36)
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
            }
            Text {
                Layout.preferredWidth: section.gfxWidth
                horizontalAlignment: Text.AlignRight
                text: "GPU"
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.36)
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
            }
                Text {
                    Layout.preferredWidth: section.vramWidth
                    horizontalAlignment: Text.AlignRight
                    text: section.sharedOnly ? qsTr("Memory") : qsTr("VRAM")
                    color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.36)
                    font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.54)
                }
            }
        }

        // ---------- List ----------
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            ListView {
                id: list
                anchors.fill: parent
                clip: true
                model: procModel
                boundsBehavior: Flickable.StopAtBounds
                cacheBuffer: 400
                bottomMargin: Kirigami.Units.smallSpacing
                onContentYChanged: {
                    if (contentY > 1 && !section.paused) {
                        section.paused = true;
                    } else if (contentY <= 1 && section.paused) {
                        section.paused = false;
                        section.lastSignature = "";
                        section.refresh();
                    }
                }

                // Animate sort-induced row shifts briefly, avoid sudden jump
                move: Transition {
                    NumberAnimation {
                        properties: "y"
                        duration: Kirigami.Units.shortDuration
                        easing.type: Easing.OutCubic
                    }
                }

                displaced: Transition {
                    NumberAnimation {
                        properties: "y"
                        duration: Kirigami.Units.shortDuration
                        easing.type: Easing.OutCubic
                    }
                }

                delegate: ProcessRow {
                    width: list.width - 10
                    name: model.name
                    pid: model.pid
                    cmd: model.cmd
                    ppid: model.ppid
                    vram: model.vram
                    gtt: model.gtt
                    gfx: model.gfx
                    media: model.media
                    share: model.share
                    expanded: section.expandedPid === model.pid
                    onToggled: section.expandedPid = (section.expandedPid === model.pid ? -1 : model.pid)
                }
            }

            // Very thin scroll position hint, no focus, no wheel events
            Rectangle {
                id: scrollHint
                visible: list.contentHeight > list.height + 1
                width: 3
                radius: 1.5
                height: Math.max(24, list.height * list.height / Math.max(1, list.contentHeight))
                x: parent.width - width - 1
                y: list.contentY / Math.max(1, list.contentHeight - list.height) * (list.height - height)
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.25)
            }

            Text {
                anchors.centerIn: parent
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                visible: section.ready && procModel.count === 0
                text: qsTr("No process uses VRAM")
                color: Qt.rgba(section.textColor.r, section.textColor.g, section.textColor.b, 0.45)
                font.pixelSize: Math.round(Kirigami.Units.gridUnit * 0.62)
            }
        }
    }

    ListModel { id: procModel }
}
