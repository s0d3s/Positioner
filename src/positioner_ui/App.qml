import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "controls"
import "theme"

PositionerWindow {
    id: panel
    required property var updates
    readonly property var appSettings: studio
    property bool showAppSettingWindow: false
    property bool showSnaphotsSettingWindow: false
    property bool showDesktopFlagsWindow: false
    property alias studioPage: workspace.page
    readonly property bool compact: settings.compact_panel
    onCompactChanged: Qt.callLater(() => {
        x = Math.max(screen.virtualX, Math.min(x, screen.virtualX + screen.desktopAvailableWidth - width - 16))
        y = Math.max(screen.virtualY, Math.min(y, screen.virtualY + screen.desktopAvailableHeight - height - 16))
    })
    readonly property bool writable: !info.busy && !info.recovery
    title: "Positioner"
    quickPanel: true
    width: compact ? 568 : 680
    height: compact ? 212 : 284
    headerHeight: compact ? 44 : 48
    footerHeight: compact ? 48 : 58
    visible: studio.showMainWindow
    Binding { target: Theme; property: "motion"; value: !panel.settings.reduce_motion }
    besideTitle: UpdateBadge {
        id: badge
        release: panel.updates.release
        skipped: panel.settings.skipped_release === release.tag
        onClicked: releaseDialog.open()
    }
    ReleaseDialog {
        id: releaseDialog
        updates: panel.updates
        installed: panel.info.version
        busy: panel.info.busy
        skipped: badge.skipped
        onSkipRequested: tag => panel.studio.run("settings", {skipped_release: tag})
        onClosed: if (badge.visible) badge.forceActiveFocus()
    }
    onClosing: close => {
        close.accepted = false
        showAppSettingWindow = false
        showSnaphotsSettingWindow = false
        showDesktopFlagsWindow = false
        studio.showMainWindow = false
    }
    function openPage(page, key = "") {
        if (key) workspace.selectedId = key
        workspace.page = page
        showSnaphotsSettingWindow = true
        if (workspace.visibility === Window.Minimized) workspace.showNormal()
        workspace.raise()
        workspace.requestActivate()
    }
    Component.onCompleted: {
        x = screen.virtualX + screen.desktopAvailableWidth - width - 16
        y = screen.virtualY + screen.desktopAvailableHeight - height - 16
    }
    actions: [
        ActionButton {
            objectName: "toggleIcons"
            outline: true
            enabled: !panel.info.busy
            implicitHeight: 29
            text: panel.info.hidden ? "Show icons" : panel.info.recovery ? "Recover" : "Hide icons"
            asset: Qt.resolvedUrl(panel.info.hidden ? "assets/eye_close.svg" : "assets/eye_open.svg")
            iconSize: 22
            onClicked: panel.studio.run("toggle", {})
        },
        Rectangle {
            Layout.leftMargin: 11
            Layout.rightMargin: 5
            implicitWidth: 1
            implicitHeight: 21
            color: "#51718a"
        },
        ActionButton {
            objectName: "openFlags"
            asset: Qt.resolvedUrl("assets/desktop_flags.svg")
            hint: "Desktop features"
            iconSize: 22
            quiet: true
            onClicked: panel.showDesktopFlagsWindow = !panel.showDesktopFlagsWindow
        },
        ActionButton {
            objectName: "openSettings"
            asset: Qt.resolvedUrl("assets/app_settings.svg")
            hint: "Settings"
            iconSize: 23
            quiet: true
            onClicked: panel.showAppSettingWindow = !panel.showAppSettingWindow
        }
    ]
    AppSettingsWindow {
        id: preferences
        objectName: "app-settings"
        studio: panel.studio
        visible: panel.showAppSettingWindow
        onDismissed: panel.showAppSettingWindow = false
    }
    SnapshotSettingsWindow {
        id: workspace
        objectName: "snapshots"
        studio: panel.studio
        visible: panel.showSnaphotsSettingWindow
        onDismissed: panel.showSnaphotsSettingWindow = false
        onSettingsRequested: panel.showAppSettingWindow = true
        onFlagsRequested: panel.showDesktopFlagsWindow = true
    }
    DesktopFlagsWindow {
        objectName: "desktop-flags"
        studio: panel.studio
        visible: panel.showDesktopFlagsWindow
        onDismissed: panel.showDesktopFlagsWindow = false
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 10
        anchors.rightMargin: 10
        anchors.topMargin: panel.headerHeight + (panel.compact ? 10 : 16)
        anchors.bottomMargin: panel.footerHeight + (panel.compact ? 10 : 18)
        spacing: Theme.gap
        Repeater {
            model: panel.info.slots
            delegate: LayoutCard {
                required property var modelData
                required property int index
                Layout.fillHeight: true
                Layout.fillWidth: true
                Layout.preferredWidth: 180
                slotData: modelData
                slotIndex: index
                settings: panel.settings
                enabled: panel.writable
                onClicked: {
                    if (!filled) panel.studio.run("save", {slot: index})
                    else if (!current) panel.studio.run("restore", {id: modelData.id})
                }
                onMenuRequested: {
                    menu.slot = index
                    menu.key = modelData.id
                    menu.x = mapToItem(panel.contentItem, 0, 0).x
                    menu.open()
                }
            }
        }
        SaveTile {
            objectName: "quickSave"
            Layout.fillHeight: true
            Layout.preferredWidth: panel.compact ? 58 : 70
            enabled: panel.writable
            onClicked: editor.begin()
        }
    }
    StatusBar {
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        anchors.right: transition.left
        height: panel.footerHeight
        studio: panel.studio
        panel: true
        onDetailsRequested: panel.openPage(3)
    }
    Choice {
        id: transition
        objectName: "transitionSelector"
        featured: true
        readonly property real maximumWidth: 2 * (openStudio.x - Theme.gap - panel.width / 2
                                                  - anchors.horizontalCenterOffset)
        property real preferredWidth: Math.min(maximumWidth, Math.max(panel.compact ? 125 : 136,
                                              Math.ceil(contentItem.implicitWidth) + leftPadding + rightPadding + 4))
        Behavior on preferredWidth {
            enabled: panel.visible && Theme.motion
            NumberAnimation { duration: Theme.changeTime; easing.type: Easing.OutCubic }
        }
        width: Math.min(maximumWidth, preferredWidth)
        height: 32
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.horizontalCenterOffset: panel.compact ? 12 : 0
        y: panel.height - (panel.footerHeight + height) / 2
        model: panel.info.presets.map(p => p.name)
        keys: panel.info.presets.map(p => p.id)
        selection: panel.settings.preset
        enabled: !panel.info.busy
        onChosen: key => panel.studio.run("settings", {preset: key})
    }
    ActionButton {
        id: openStudio
        objectName: "openSnapshots"
        anchors.right: parent.right
        anchors.rightMargin: 11
        anchors.verticalCenter: transition.verticalCenter
        height: 32
        text: "Open Studio  ↗"
        textSize: 14
        primary: true
        onClicked: panel.openPage(0)
    }
    Popup {
        id: menu
        property int slot: -1
        property string key: ""
        y: (panel.height - height) / 2
        width: 202
        height: Math.min(panel.height - 10, entries.contentHeight + 12)
        padding: 6
        margins: 6
        focus: true
        background: Card { border.color: Theme.frame }
        contentItem: ListView {
            id: entries
            clip: true
            model: ["Restore", "Restore instantly", "Preview transition", "Update from desktop…",
                    "Rename…", "Change slot color…", "Assign transition…", "Detach from slot", "Open in Studio"]
            ScrollIndicator.vertical: ScrollIndicator {}
            delegate: ActionButton {
                required property int index
                required property string modelData
                objectName: "slotAction" + index
                text: modelData
                quiet: true
                leading: true
                width: entries.width
                height: 28
                enabled: panel.writable
                onClicked: {
                    menu.close()
                    const key = menu.key
                    switch (index) {
                    case 0: panel.studio.run("restore", {id: key}); break
                    case 1: panel.studio.run("restore", {id: key, transition: "instant"}); break
                    case 2: panel.openPage(1, key); break
                    case 3: editor.begin("update", menu.slot); break
                    case 4: editor.begin("rename", menu.slot); break
                    case 5:
                        preferences.appearanceSlot = menu.slot % 3
                        panel.showAppSettingWindow = true
                        preferences.openAppearance()
                        break
                    case 6: editor.begin("preset", menu.slot); break
                    case 7: panel.studio.run("detach", {id: key, slot: menu.slot}); break
                    case 8: panel.openPage(0, key); break
                    }
                }
            }
        }
    }
    Popup {
        id: editor
        anchors.centerIn: parent
        width: 360
        padding: 14
        modal: true
        focus: true
        property string mode
        property int slot
        property string key
        property string preset
        function begin(mode = "save", slot = -1) {
            editor.mode = mode
            editor.slot = slot
            const item = panel.info.slots[slot]
            key = item?.id || ""
            preset = item?.override || ""
            layoutName.text = item?.name || ""
            open()
            if (mode !== "preset") layoutName.forceActiveFocus()
        }
        function commit() {
            const name = layoutName.text.trim()
            if (!panel.writable || (mode === "rename" && !name)) return
            close()
            if (mode === "preset") panel.studio.run("layoutPreset", {id: key, preset: preset})
            else if (mode === "rename") panel.studio.run("rename", {id: key, name: name})
            else panel.studio.run("save", {name: name, slot: slot})
        }
        background: Card { border.color: Theme.frame }
        contentItem: ColumnLayout {
            spacing: 10
            Caption {
                heading: true
                text: editor.mode === "preset" ? "Layout transition" : editor.mode === "rename"
                    ? "Rename layout" : editor.mode === "update" ? "Replace slot with a new layout?" : "Save layout"
            }
            EditField {
                id: layoutName
                objectName: "layoutName"
                visible: editor.mode !== "preset"
                Layout.fillWidth: true
                maximumLength: 128
                placeholderText: "Name (defaults to date and time)"
                onAccepted: editor.commit()
            }
            Choice {
                visible: editor.mode === "save"
                Layout.fillWidth: true
                readonly property var freeSlots: panel.info.slots.map((s,i) => s.id ? -1 : i).filter(i => i >= 0)
                model: ["Library only"].concat(freeSlots.map(i => "Assign to slot " + (i + 1)))
                keys: [-1].concat(freeSlots)
                selection: editor.slot
                onChosen: key => editor.slot = key
            }
            Choice {
                visible: editor.mode === "preset"
                Layout.fillWidth: true
                model: ["Use panel selection"].concat(panel.info.presets.map(p => p.name))
                keys: [""].concat(panel.info.presets.map(p => p.id))
                selection: editor.preset
                onChosen: key => editor.preset = key
            }
            Caption {
                muted: true
                visible: editor.mode === "update"
                text: "The previous layout stays in your library."
            }
            RowLayout {
                Item { Layout.fillWidth: true }
                ActionButton { text: "Cancel"; onClicked: editor.close() }
                ActionButton {
                    objectName: "confirmLayout"
                    text: "Save"
                    primary: true
                    enabled: panel.writable && (editor.mode !== "rename" || !!layoutName.text.trim())
                    onClicked: editor.commit()
                }
            }
        }
    }
}
