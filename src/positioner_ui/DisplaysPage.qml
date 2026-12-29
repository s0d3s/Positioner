import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "controls"
import "theme"

ColumnLayout {
    id: page
    required property var host
    readonly property var monitors: host.info.monitors
    readonly property var settings: host.settings
    spacing: 12
    DisplayMap {
        monitors: page.monitors
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 116
        Caption {
            visible: !page.monitors.length
            anchors.centerIn: parent
            text: "No connected displays detected"
            muted: true
        }
    }
    ListView {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(110, contentHeight)
        clip: true
        model: page.monitors
        ScrollBar.vertical: ScrollBar {}
        delegate: Column {
            id: metrics
            required property var modelData
            required property int index
            width: ListView.view.width
            height: 50
            Caption {
                width: parent.width
                text: (metrics.index + 1) + "   " + metrics.modelData.id + "   ·   "
                    + (metrics.modelData.bounds[2] - metrics.modelData.bounds[0]) + " × "
                    + (metrics.modelData.bounds[3] - metrics.modelData.bounds[1]) + "   ·   "
                    + Math.round(metrics.modelData.scale * (metrics.modelData.scale <= 8 ? 100 : 1)) + "%"
            }
            Caption {
                width: parent.width
                text: "Work area  " + metrics.modelData.work.join(",  ") + "     ·     Grid  "
                      + metrics.modelData.cell.join(" × ") + " px"
                muted: true
                font.pixelSize: 13
            }
        }
    }
    Caption {
        Layout.fillWidth: true
        color: page.host.layout?.mismatch ? Theme.warning : Theme.success
        text: !page.host.layout?.monitors ? "No display metadata for this layout."
              : page.host.layout.mismatch ? "Display configuration changed. Check placement before restoring."
              : "✓  Connected displays match this layout."
    }
    RowLayout {
        enabled: !page.host.info.busy
        Caption { text: "Placement"; Layout.fillWidth: true }
        Choice {
            Layout.preferredWidth: 200
            model: ["Exact coordinates", "Grid planning", "Fit to work area", "Primary display", "Selected display"]
            keys: ["exact", "grid", "fit", "primary", "monitor"]
            selection: page.settings.placement
            onChosen: key => {
                const changes = {placement: key}
                if (key === "monitor") changes.monitor = page.monitors[0]?.id || ""
                page.host.studio.run("settings", changes)
            }
        }
        Choice {
            visible: page.settings.placement === "monitor"
            model: page.monitors.map(m => m.id)
            selection: page.settings.monitor || ""
            onChosen: key => page.host.studio.run("settings", {monitor: key})
        }
    }
    Option {
        Layout.fillWidth: true
        text: "Restore Windows desktop flags with layouts"
        enabled: !page.host.info.busy
        value: page.settings.restore_flags
        onClicked: page.host.studio.run("settings", {restore_flags: !value})
    }
}
