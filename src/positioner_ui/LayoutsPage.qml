import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "controls"
import "theme"

RowLayout {
    id: page
    required property var host
    readonly property var matches: host.info.layouts.filter(l =>
        l.name.toLowerCase().includes(search.text.trim().toLowerCase()))
    readonly property var layoutData: matches.find(l => l.id === host.selectedId) || matches[0] || null
    readonly property bool expanded: map.expanded
    readonly property int outside: layoutData && map.monitors.length
        ? layoutData.count - map.monitors.reduce((sum, m) => sum + m.points.length, 0) : 0
    Connections {
        target: page.host
        function onSelectedIdChanged() {
            if (!page.matches.some(l => l.id === page.host.selectedId)) search.clear()
        }
    }
    property string deleting: ""
    onVisibleChanged: deleting = ""
    spacing: 16
    Card {
        visible: !page.expanded
        Layout.preferredWidth: page.host.width < 960 ? 205 : 248
        Layout.fillHeight: true
        EditField {
            id: search
            objectName: "layoutSearch"
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 9
            placeholderText: "Search layouts"
            onTextEdited: {
                page.deleting = ""
                if (page.matches.length) page.host.selectedId = page.matches[0].id
            }
        }
        ListView {
            id: library
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: search.bottom
            anchors.bottom: parent.bottom
            anchors.margins: 8
            clip: true
            spacing: 5
            model: page.matches
            ScrollBar.vertical: ScrollBar {}
            delegate: ItemDelegate {
                id: row
                required property var modelData
                required property int index
                readonly property var slotInfo: page.host.info.slots.find(s => s.id === modelData.id)
                readonly property color accent: slotInfo?.color || Theme.colors[index % Theme.colors.length]
                width: library.width
                height: 73
                highlighted: modelData.id === page.layoutData?.id
                onClicked: {
                    page.host.selectedId = modelData.id
                    page.deleting = ""
                }
                background: Rectangle {
                    radius: Theme.buttonRadius
                    color: row.highlighted ? Qt.tint(Theme.footer, Qt.alpha(row.accent, 0.10))
                         : row.hovered ? Theme.raised : "transparent"
                    border.color: row.highlighted ? row.accent : "transparent"
                    Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
                }
                contentItem: RowLayout {
                    spacing: 9
                    LayoutArtwork {
                        Layout.preferredWidth: 58
                        Layout.preferredHeight: 46
                        radius: 6
                        accent: row.accent
                        waves: page.host.settings.show_waves
                        LayoutMiniature {
                            visible: page.host.settings.show_miniatures
                            anchors.fill: parent
                            anchors.margins: 6
                            points: row.modelData.points
                            accent: row.accent
                            dotSize: 3
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Caption {
                            Layout.fillWidth: true
                            font.weight: Font.DemiBold
                            text: (row.modelData.active ? "✓  " : "") + row.modelData.name
                            color: row.highlighted ? row.accent : Theme.text
                        }
                        Caption {
                            Layout.fillWidth: true
                            text: row.modelData.count + " icons"
                            font.pixelSize: 12
                            muted: true
                        }
                        Caption {
                            Layout.fillWidth: true
                            text: row.modelData.date
                            font.pixelSize: 11
                            muted: true
                        }
                    }
                }
            }
        }
        Caption {
            anchors.centerIn: parent
            visible: library.count === 0
            text: search.text ? "No matching layouts" : "No saved layouts"
            muted: true
        }
    }
    Caption {
        Layout.fillWidth: true
        visible: !page.layoutData
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: search.text ? "Try a different search." : "Save your current desktop to get started."
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: page.host.height < 630 ? 5 : 10
        visible: !!page.layoutData
        RowLayout {
            visible: !page.expanded
            EditField {
                id: name
                Layout.fillWidth: true
                text: page.layoutData?.name || ""
                maximumLength: 128
                onAccepted: if (rename.enabled) rename.clicked()
            }
            ActionButton {
                id: rename
                text: "Rename"
                enabled: page.host.writable && !!name.text.trim() && name.text.trim() !== page.layoutData?.name
                onClicked: page.host.studio.run("rename", {id: page.layoutData.id, name: name.text.trim()})
            }
        }
        LayoutPreview {
            id: map
            Layout.fillWidth: true
            Layout.fillHeight: true
            layoutData: page.layoutData
        }
        RowLayout {
            Caption {
                Layout.fillWidth: true
                text: !page.layoutData ? "" : map.focusedDisplay ? map.focusedDisplay.points.length + " icons"
                    : page.layoutData.count + " icons" + (page.outside ? " · " + page.outside + " outside displays"
                    : !map.monitors.length ? " · No display data"
                    : width > 155 ? " · " + map.monitors.length + (map.monitors.length === 1 ? " display" : " displays") : "")
                muted: true
            }
            Choice {
                objectName: "layoutDisplay"
                visible: map.monitors.length > 1
                Layout.preferredWidth: page.width < 700 && !page.expanded ? 123 : 170
                model: ["All displays"].concat(map.monitors.map((m, i) =>
                    "Display " + (i + 1) + (m.primary ? " · Primary" : "")))
                keys: [-1].concat(map.monitors.map((m, i) => i))
                selection: map.selectedDisplay
                onChosen: key => {
                    map.selectedDisplay = key
                    map.forceActiveFocus()
                }
            }
            ActionButton {
                objectName: "expandLayout"
                text: page.expanded ? "Exit expanded" : "Expand"
                hint: page.expanded ? "Exit expanded preview (Esc)" : "Expand preview (F)"
                onClicked: map.toggleExpanded()
            }
            ActionButton {
                visible: !page.expanded
                text: page.layoutData?.mismatch ? "Display mismatch  ›" : "Displays  ›"
                danger: !!page.layoutData?.mismatch
                quiet: true
                onClicked: page.host.page = 2
            }
        }
        RowLayout {
            visible: !page.expanded
            Caption { text: "Transition"; Layout.fillWidth: true }
            Choice {
                objectName: "layoutPreset"
                Layout.preferredWidth: 202
                model: ["Use panel selection"].concat(page.host.info.presets.map(p => p.name))
                keys: [""].concat(page.host.info.presets.map(p => p.id))
                selection: page.layoutData?.override || ""
                enabled: page.host.writable
                onChosen: key => page.host.studio.run("layoutPreset", {id: page.layoutData.id, preset: key})
            }
        }
        RowLayout {
            visible: !page.expanded
            Caption { text: "Quick slot"; Layout.fillWidth: true }
            Choice {
                Layout.preferredWidth: 202
                model: ["Not attached"].concat(page.host.info.slots.map((s, i) =>
                    (i + 1) + "  ·  " + (s.name || "Empty")))
                keys: [-1].concat(page.host.info.slots.map((s, i) => i))
                selection: page.host.info.slots.findIndex(s => s.id === page.layoutData?.id)
                enabled: page.host.writable
                onChosen: key => {
                    if (key >= 0) page.host.studio.run("attach", {slot: key, id: page.layoutData.id})
                    else if (selection >= 0) page.host.studio.run("detach", {slot: selection, id: page.layoutData.id})
                }
            }
        }
        Option {
            visible: !page.expanded
            Layout.fillWidth: true
            objectName: "automaticLayout"
            text: "Use this layout when these displays reconnect"
            value: !!page.layoutData?.automatic
            enabled: page.host.writable && !!page.layoutData?.monitors
            onClicked: page.host.studio.run("autoLayout", {id: page.layoutData.id, enabled: !value})
        }
        RowLayout {
            visible: !page.expanded
            spacing: 8
            ActionButton {
                text: page.deleting ? "Confirm delete" : "Delete"
                danger: true
                quiet: true
                enabled: page.host.writable
                onClicked: {
                    if (page.deleting === page.layoutData.id) {
                        page.host.studio.run("delete", {id: page.deleting})
                        page.deleting = ""
                    } else page.deleting = page.layoutData.id
                }
            }
            ActionButton { text: "Cancel"; visible: !!page.deleting; onClicked: page.deleting = "" }
            Item { Layout.fillWidth: true }
            ActionButton { text: "Preview"; visible: !page.deleting; onClicked: page.host.page = 1 }
            ActionButton {
                objectName: "restoreLayout"
                text: "Restore layout"
                primary: true
                enabled: page.host.writable
                onClicked: page.host.studio.run("restore", {id: page.layoutData.id})
            }
        }
    }
}
