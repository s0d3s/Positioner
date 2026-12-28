import QtQuick
import QtQuick.Controls.Basic
import "../theme"

AbstractButton {
    id: option
    required property bool value
    property color accent: Theme.accent
    implicitWidth: contentItem.implicitWidth + 46
    implicitHeight: 32
    rightPadding: 46
    opacity: enabled ? 1 : 0.5
    Accessible.role: Accessible.CheckBox
    Accessible.checked: value
    contentItem: Caption { text: option.text }
    background: Item {
        Rectangle {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: 36
            height: 20
            radius: 10
            color: option.value ? option.accent : "#3d5871"
            Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
            border.color: option.visualFocus || option.hovered ? "white" : "transparent"
            Rectangle {
                x: option.value ? 19 : 3
                Behavior on x { NumberAnimation { duration: Theme.hoverTime; easing.type: Easing.OutCubic } }
                y: 3
                radius: 7
                width: 14
                height: 14
                color: option.value ? "#0b1a2a" : "#edf6ff"
            }
        }
    }
}
