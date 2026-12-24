// SPDX-FileCopyrightText: 2026 haoyn231
// SPDX-License-Identifier: MIT

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents3

Kirigami.FormLayout {
    id: page

    property alias cfg_sampleInterval: intervalSpin.value
    property alias cfg_maxProcesses: processSpin.value
    property alias cfg_showIcon: iconCheck.checked
    property alias cfg_showLoad: loadCheck.checked
    property alias cfg_showVram: vramCheck.checked
    property alias cfg_showLabels: labelsCheck.checked
    property alias cfg_vramUnit: vramUnitBox.currentValue
    property alias cfg_sortKey: sortKeyBox.currentValue

    PlasmaComponents3.SpinBox {
        id: intervalSpin
        Kirigami.FormData.label: i18n("Refresh interval:")
        from: 1
        to: 10
        stepSize: 1
        editable: true
    }

    PlasmaComponents3.Label {
        Kirigami.FormData.isSection: false
        text: i18n("Backend reads kernel sysfs and DRM fdinfo directly, no external tools; suspended dGPU is not woken.")
        font: Kirigami.Theme.smallFont
        opacity: 0.65
        Layout.maximumWidth: Kirigami.Units.gridUnit * 22
        wrapMode: Text.WordWrap
    }

    Kirigami.Separator {
        Kirigami.FormData.isSection: true
        Kirigami.FormData.label: i18n("Panel display")
    }

    PlasmaComponents3.CheckBox {
        id: iconCheck
        text: i18n("Show GPU icon")
    }

    PlasmaComponents3.CheckBox {
        id: loadCheck
        text: i18n("Show load %")
    }

    PlasmaComponents3.CheckBox {
        id: vramCheck
        text: i18n("Show VRAM / shared memory usage")
    }

    PlasmaComponents3.CheckBox {
        id: labelsCheck
        text: i18n("Show GPU / VRAM labels")
    }

    PlasmaComponents3.ComboBox {
        id: vramUnitBox
        Kirigami.FormData.label: i18n("VRAM display as:")
        enabled: vramCheck.checked
        textRole: "text"
        valueRole: "value"
        model: [
            { text: i18n("Percent"), value: "percent" },
            { text: i18n("Actual size"), value: "absolute" }
        ]
    }

    PlasmaComponents3.Label {
        text: i18n("With multiple GPUs, open the popup to switch between GPUs at the top; panel display updates too.")
        font: Kirigami.Theme.smallFont
        opacity: 0.65
        Layout.maximumWidth: Kirigami.Units.gridUnit * 22
        wrapMode: Text.WordWrap
    }

    Kirigami.Separator {
        Kirigami.FormData.isSection: true
        Kirigami.FormData.label: i18n("Process list")
    }

    PlasmaComponents3.SpinBox {
        id: processSpin
        Kirigami.FormData.label: i18n("Max shown:")
        from: 3
        to: 40
        stepSize: 1
        editable: true
    }

    PlasmaComponents3.ComboBox {
        id: sortKeyBox
        Kirigami.FormData.label: i18n("Default sort:")
        textRole: "text"
        valueRole: "value"
        model: [
            { text: i18n("VRAM used"), value: "vram" },
            { text: i18n("GPU usage"), value: "gfx" },
            { text: i18n("Process name"), value: "name" }
        ]
    }
}
