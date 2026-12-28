pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "controls"
import "theme"

ChildWindowBase {
    id: window
    title: "Positioner  ·  Desktop features"
    heading: "Desktop features"
    headingIcon: Qt.resolvedUrl("assets/desktop_flags.svg")
    width: 470
    height: expanded ? Math.min(684, screen.desktopAvailableHeight) : 452
    readonly property var interaction: flagsIn("Interaction")
    readonly property var advanced: flagsIn("Advanced")
    readonly property var experimental: interaction.concat(advanced)
    readonly property int activeCount: experimental.filter(f => f.active).length
    property bool revealActive: false
    readonly property bool expanded: experimental.length > 0 && (settings.expand_experimental_flags || revealActive)
    onVisibleChanged: revealActive = visible && activeCount > 0
    onActiveCountChanged: if (visible && activeCount > 0) revealActive = true
    onExpandedChanged: if (expanded && visible) Qt.callLater(() => {
        y = Math.max(screen.virtualY, Math.min(y, screen.virtualY + screen.desktopAvailableHeight - height))
    })
    actions: ActionButton {
        text: "Refresh"
        enabled: !window.info.busy
        onClicked: window.studio.run("refresh", {})
    }
    function group(mask) {
        if ([1, 4].includes(mask)) return "Arrangement"
        if ([0x1000, 0x20000].includes(mask)) return "Appearance"
        if ([0x40, 0x8000, 0x40000].includes(mask)) return "Interaction"
        return "Advanced"
    }
    function flagsIn(section) {
        return info.flags.filter(f => group(f.mask) === section)
    }

    component FlagGroup: ColumnLayout {
        id: section
        required property string heading
        required property var items
        property bool experimental: false
        Layout.fillWidth: true
        visible: items.length > 0
        spacing: 4
        Caption {
            text: section.heading
            overline: true
            color: section.experimental ? Theme.warning : Theme.muted
        }
        Card {
            Layout.fillWidth: true
            implicitHeight: options.implicitHeight + 2 * options.anchors.margins
            color: section.experimental ? "transparent" : Theme.surface
            border.color: section.experimental ? "transparent" : Theme.divider
            Rectangle {
                visible: section.experimental
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 2
                radius: 1
                color: Qt.alpha(Theme.warning, 0.42)
            }
            ColumnLayout {
                id: options
                anchors.fill: parent
                anchors.margins: section.experimental ? 3 : 6
                spacing: section.experimental ? 1 : 3
                Repeater {
                    model: section.items
                    delegate: Option {
                        required property var modelData
                        objectName: "desktopFlag" + modelData.mask
                        implicitHeight: section.experimental ? 28 : 32
                        Layout.fillWidth: true
                        Layout.leftMargin: section.experimental ? 9 : 6
                        Layout.rightMargin: section.experimental ? 1 : 6
                        text: modelData.title
                        accent: section.experimental ? Theme.warning : Theme.accent
                        enabled: !window.info.busy && (!window.info.recovery ||
                                 (modelData.mask === 0x1000 && window.info.hidden))
                        value: modelData.active
                        onClicked: window.studio.run("flag", {mask: modelData.mask, enabled: !value})
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 20
        anchors.topMargin: window.headerHeight + 16
        anchors.bottomMargin: window.footerHeight + 12
        spacing: 8
        Caption {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            muted: true
            font.pixelSize: 13
            text: "Windows controls grid alignment. Positioner’s grid planning reserves cells separately when restoring."
        }
        Caption {
            visible: window.info.flags.some(f => f.mask === 1 && f.active)
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: Theme.warning
            text: "Windows Auto Arrange is enabled. Restored icon positions may not persist."
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.rightMargin: -12
            contentWidth: availableWidth
            clip: true
            ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            ColumnLayout {
                width: scroll.availableWidth - 12
                spacing: 12
                Caption { visible: !window.info.flags.length; text: "No desktop settings available."; muted: true }
                FlagGroup { heading: "Arrangement"; items: window.flagsIn(heading) }
                FlagGroup { heading: "Appearance"; items: window.flagsIn(heading) }
                Card {
                    visible: window.experimental.length > 0
                    Layout.fillWidth: true
                    implicitHeight: content.implicitHeight + 16
                    color: "#19272d"
                    border.color: toggle.visualFocus || toggle.hovered ? Theme.warning : "#665135"
                    Behavior on border.color { ColorAnimation { duration: Theme.hoverTime } }
                    ColumnLayout {
                        id: content
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 5
                        ExperimentalHeader {
                            id: toggle
                            Layout.fillWidth: true
                            enabled: !window.info.busy
                            expanded: window.expanded
                            total: window.experimental.length
                            activeCount: window.activeCount
                            onClicked: {
                                window.studio.run("settings", {expand_experimental_flags: !window.expanded})
                                window.revealActive = false
                            }
                        }
                        Caption {
                            visible: window.expanded
                            Layout.fillWidth: true
                            Layout.leftMargin: 5
                            Layout.rightMargin: 5
                            Layout.bottomMargin: 2
                            wrapMode: Text.Wrap
                            font.pixelSize: 13
                            text: toggle.caution
                        }
                        FlagGroup {
                            heading: "Interaction"
                            items: window.expanded ? window.interaction : []
                            experimental: true
                        }
                        FlagGroup {
                            heading: "Advanced"
                            items: window.expanded ? window.advanced : []
                            experimental: true
                        }
                    }
                }
            }
        }
    }
}
