import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../theme"

AbstractButton {
    id: tile
    required property var slotData
    required property int slotIndex
    required property var settings
    readonly property bool filled: !!slotData.id
    readonly property bool current: !!slotData.active
    readonly property color accent: slotData.color
    signal menuRequested()
    objectName: "slot" + slotIndex
    Accessible.name: filled ? (current ? "Active: " : "Restore ") + slotData.name + ", " + slotData.count + " icons"
                            : "Save to slot " + (slotIndex + 1)
    Keys.onReturnPressed: clicked()
    Keys.onEnterPressed: clicked()
    Keys.onMenuPressed: if (filled) menuRequested()
    ToolTip.visible: hovered && filled
    ToolTip.delay: 550
    ToolTip.text: slotData.name + " · " + (current ? "Active" : "Restore")
                  + (slotData.override ? " · " + slotData.override : "") + " · Right-click for options"
    scale: down ? 0.985 : 1
    opacity: enabled ? 1 : 0.58
    Behavior on scale { NumberAnimation { duration: Theme.motion ? 80 : 0 } }
    background: LayoutArtwork {
        accent: tile.accent
        highlighted: tile.current || tile.hovered || tile.visualFocus
        waves: tile.filled && tile.settings.show_waves
    }
    TapHandler {
        enabled: tile.filled
        acceptedButtons: Qt.RightButton
        onTapped: tile.menuRequested()
    }
    LayoutMiniature {
        visible: tile.filled && tile.settings.show_miniatures
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 15
        anchors.top: parent.top
        height: Math.min(54, tile.height * 0.45)
        points: tile.slotData.points || []
        accent: tile.accent
        dotSize: tile.height < 110 ? 6 : 9
    }
    Rectangle {
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 10
        height: 21
        width: 21
        radius: 11
        color: Theme.accent
        border.color: Theme.footer
        opacity: tile.current ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.changeTime } }
        Image { anchors.centerIn: parent; source: "../assets/check.svg"; sourceSize: Qt.size(17, 17) }
    }
    RowLayout {
        visible: tile.filled
        anchors.bottom: parent.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: tile.height < 110 ? 8 : 12
        spacing: 5
        Caption {
            Layout.fillWidth: true
            text: tile.slotData.name
            font.pixelSize: tile.width < 156 ? 14 : 16
            font.weight: Font.DemiBold
        }
        Caption {
            text: tile.slotData.count + (tile.width < 150 ? "" : tile.slotData.count === 1 ? " icon" : " icons")
            muted: true
            font.pixelSize: 12
        }
    }
    Caption {
        visible: !tile.filled
        anchors.centerIn: parent
        text: "+  Slot " + (tile.slotIndex + 1)
        color: tile.accent
    }
}
