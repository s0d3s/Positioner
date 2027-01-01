import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "controls"
import "theme"

ChildWindowBase {
    id: window
    title: "Positioner  ·  Settings"
    heading: "Settings"
    headingIcon: Qt.resolvedUrl("assets/app_settings.svg")
    width: 480
    height: 680
    property int appearanceSlot: 0
    readonly property bool customPoint: settings.gather === "custom" && settings.hide_mode !== "instant"
    function openAppearance() {
        Qt.callLater(() => scroll.contentItem.contentY = Math.max(0, scroll.contentHeight - scroll.availableHeight))
    }
    function update(changes) { studio.run("settings", changes) }
    function updateCoordinate(key: string, value: int) {
        if (value !== settings[key]) update({[key]: value})
    }
    actions: ActionButton {
        text: "GitHub  ·  " + window.info.version
        quiet: true
        onClicked: window.studio.run("home", {})
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        anchors.margins: 20
        anchors.topMargin: window.headerHeight + 14
        anchors.bottomMargin: window.footerHeight + 14
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: parent.width
            spacing: window.customPoint ? 3 : 4
            Caption { text: "Startup"; overline: true }
            Card {
                Layout.fillWidth: true
                enabled: !window.info.busy
                implicitHeight: startup.implicitHeight + 18
                ColumnLayout {
                    id: startup
                    anchors.fill: parent
                    anchors.margins: 9
                    spacing: 3
                    Option {
                        Layout.fillWidth: true
                        text: "Launch when I sign in"
                        value: window.settings.launch_on_system_startup
                        onClicked: window.update({launch_on_system_startup: !value})
                    }
                    Option {
                        Layout.fillWidth: true
                        text: "Start minimized to tray"
                        value: window.settings.start_minimized
                        onClicked: window.update({start_minimized: !value})
                    }
                    RowLayout {
                        Caption { text: "Restore at startup"; Layout.fillWidth: true }
                        Choice {
                            objectName: "startupLayout"
                            Layout.preferredWidth: 196
                            model: ["No layout"].concat(window.info.slots.map((s, i) =>
                                (i + 1) + "  ·  " + (s.name || "Empty")))
                            keys: [-1].concat(window.info.slots.map((s, i) => i))
                            selection: window.settings.restore_from_snapshot_on_system_startup
                            onChosen: key => window.update({restore_from_snapshot_on_system_startup: key})
                        }
                    }
                    RowLayout {
                        enabled: window.settings.restore_from_snapshot_on_system_startup >= 0
                        Caption { text: "Startup transition"; Layout.fillWidth: true }
                        Choice {
                            Layout.preferredWidth: 196
                            model: window.info.presets.map(p => p.name)
                            keys: window.info.presets.map(p => p.id)
                            selection: window.settings.startup_preset
                            onChosen: key => window.update({startup_preset: key})
                        }
                    }
                }
            }
            Caption { text: "Appearance"; overline: true }
            Card {
                Layout.fillWidth: true
                enabled: !window.info.busy
                implicitHeight: appearance.implicitHeight + 18
                ColumnLayout {
                    id: appearance
                    anchors.fill: parent
                    anchors.margins: 9
                    spacing: 2
                    RowLayout {
                        Choice {
                            Layout.fillWidth: true
                            model: ["Slot 1 color", "Slot 2 color", "Slot 3 color"]
                            keys: [0, 1, 2]
                            selection: window.appearanceSlot
                            onChosen: key => window.appearanceSlot = key
                        }
                        Repeater {
                            model: Theme.colors
                            delegate: AbstractButton {
                                required property int index
                                required property string modelData
                                objectName: "accent" + index
                                implicitWidth: 30
                                implicitHeight: 30
                                Accessible.name: Theme.colorNames[index]
                                property string field: ["first", "second", "third"][window.appearanceSlot] + "_slot_main_color"
                                background: Rectangle {
                                    radius: 15
                                    color: "transparent"
                                    border.color: parent.visualFocus || parent.hovered ? "white" :
                                        window.settings[parent.field] === parent.modelData ? Theme.accent : "transparent"
                                    Rectangle {
                                        anchors.centerIn: parent
                                        width: 21
                                        height: 21
                                        radius: 11
                                        color: parent.parent.modelData
                                    }
                                }
                                onClicked: window.update({[field]: modelData})
                            }
                        }
                    }
                    Repeater {
                        model: [
                            ["show_waves", "Decorative waves"], ["show_miniatures", "Layout miniatures"],
                            ["compact_panel", "Compact quick panel"], ["reduce_motion", "Reduce interface motion"]
                        ]
                        delegate: Option {
                            required property var modelData
                            objectName: modelData[0]
                            Layout.fillWidth: true
                            text: modelData[1]
                            value: window.settings[modelData[0]]
                            onClicked: window.update({[modelData[0]]: !value})
                        }
                    }
                }
            }
            Caption { text: "Hide and show"; overline: true }
            Card {
                Layout.fillWidth: true
                enabled: !window.info.busy
                implicitHeight: hide.implicitHeight + 18
                ColumnLayout {
                    id: hide
                    anchors.fill: parent
                    anchors.margins: 9
                    spacing: 4
                    RowLayout {
                        Caption { text: "Hide mode"; Layout.fillWidth: true }
                        Choice {
                            Layout.preferredWidth: 196
                            model: ["Instant", "Gather", "Custom transition"]
                            keys: ["instant", "gather", "custom"]
                            selection: window.settings.hide_mode
                            onChosen: key => window.update({hide_mode: key})
                        }
                    }
                    RowLayout {
                        visible: window.settings.hide_mode !== "instant"
                        Caption { text: "Gather at"; Layout.fillWidth: true }
                        Choice {
                            Layout.preferredWidth: 196
                            model: ["Primary display", "Each display", "Corner", "Positioner panel", "Custom point"]
                            keys: ["primary", "each", "corner", "window", "custom"]
                            selection: window.settings.gather
                            onChosen: key => window.update({gather: key})
                        }
                    }
                    RowLayout {
                        visible: window.customPoint
                        Caption { text: "X" }
                        EditField {
                            objectName: "gatherX"
                            Layout.fillWidth: true
                            text: String(window.settings.gather_x ?? 0)
                            validator: IntValidator {}
                            onEditingFinished: if (acceptableInput)
                                window.updateCoordinate("gather_x", Number.fromLocaleString(Qt.locale(), text))
                        }
                        Caption { text: "Y" }
                        EditField {
                            objectName: "gatherY"
                            Layout.fillWidth: true
                            text: String(window.settings.gather_y ?? 0)
                            validator: IntValidator {}
                            onEditingFinished: if (acceptableInput)
                                window.updateCoordinate("gather_y", Number.fromLocaleString(Qt.locale(), text))
                        }
                    }
                    Caption {
                        Layout.fillWidth: true
                        muted: true
                        font.pixelSize: 13
                        wrapMode: Text.Wrap
                        text: window.settings.hide_mode === "custom"
                            ? "Uses the transition selected in the quick panel."
                            : "The original layout is protected until icons are shown."
                    }
                }
            }
            Caption { text: "Notifications"; overline: true }
            Card {
                Layout.fillWidth: true
                enabled: !window.info.busy
                implicitHeight: missingIcons.implicitHeight + 18
                Option {
                    id: missingIcons
                    objectName: "notify_missing_icons"
                    anchors.fill: parent
                    anchors.margins: 9
                    text: "Notify when saved icons are missing"
                    value: window.settings.notify_missing_icons
                    onClicked: window.update({notify_missing_icons: !value})
                }
            }
        }
    }
}
