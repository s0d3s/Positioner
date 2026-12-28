import QtQuick
import QtQuick.Controls.Basic
import "../theme"

TextField {
    id: field
    color: Theme.text
    placeholderTextColor: Theme.muted
    selectionColor: "#31758a"
    font.family: Theme.font
    font.pixelSize: 14
    implicitWidth: 130
    implicitHeight: 34
    leftPadding: 10
    selectByMouse: true
    background: Rectangle {
        radius: Theme.buttonRadius
        color: Theme.footer
        border.color: field.activeFocus ? Theme.accent : Theme.frame
    }
}
