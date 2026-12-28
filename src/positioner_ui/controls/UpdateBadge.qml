import QtQuick
import QtQuick.Controls.Basic
import "../theme"

AbstractButton {
    id: badge
    objectName: "updateBadge"
    required property var release
    required property bool skipped
    visible: !!release.tag && !skipped
    text: "Update"
    implicitWidth: 80
    implicitHeight: 30
    Accessible.name: "Update available: " + (release.tag || "")
    ToolTip.visible: hovered || visualFocus
    ToolTip.delay: 350
    ToolTip.text: "View release " + (release.tag || "")
    background: Rectangle {
        anchors.fill: parent
        anchors.topMargin: 3
        anchors.bottomMargin: 3
        radius: height / 2
        color: Qt.alpha(Theme.success, badge.down ? 0.24 : badge.hovered ? 0.17 : 0.08)
        border.color: badge.visualFocus ? Theme.text : Qt.alpha(Theme.success, badge.hovered ? 0.7 : 0.32)
        Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
    }
    contentItem: Caption {
        text: "↑  " + badge.text
        color: Theme.success
        font.pixelSize: 12
        font.weight: Font.DemiBold
        horizontalAlignment: Text.AlignHCenter
    }
}
