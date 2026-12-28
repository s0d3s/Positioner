import QtQuick
import QtQuick.Controls.Basic
import "../theme"

Slider {
    id: slider
    implicitHeight: 30
    implicitWidth: 110
    leftPadding: 8
    rightPadding: 8
    background: Rectangle {
        x: slider.leftPadding
        y: (slider.height - height) / 2
        width: slider.availableWidth
        height: 4
        radius: 2
        color: Theme.frame
        Rectangle {
            width: parent.width * slider.visualPosition
            height: parent.height
            radius: 2
            color: Theme.accent
        }
    }
    handle: Rectangle {
        x: slider.leftPadding + slider.visualPosition * slider.availableWidth - width / 2
        y: (slider.height - height) / 2
        width: 14
        height: 14
        radius: 7
        color: slider.pressed ? "white" : Theme.accent
        border.color: slider.visualFocus ? "white" : Theme.footer
        Rectangle {
            anchors.fill: parent
            anchors.margins: -4
            color: Qt.alpha(Theme.accent, slider.hovered || slider.pressed ? 0.22 : 0.10)
            radius: 11
            Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
        }
    }
}
