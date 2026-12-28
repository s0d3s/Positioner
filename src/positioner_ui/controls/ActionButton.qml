import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

Button {
    id: button
    property bool primary: false
    property bool quiet: false
    property bool selected: false
    property bool danger: false
    property string hint: ""
    property url asset
    property bool leading: false
    property bool outline: false
    property int iconSize: 19
    property int textSize: 13

    implicitHeight: 34
    implicitWidth: Math.max(34, contentItem.implicitWidth + (quiet ? 14 : 24))
    padding: 0
    opacity: enabled ? 1 : 0.46
    scale: down ? 0.975 : 1
    Behavior on scale { NumberAnimation { duration: Theme.motion ? 80 : 0 } }
    Accessible.name: text || hint
    ToolTip.visible: hovered && !!hint
    ToolTip.text: hint
    ToolTip.delay: 450
    background: Rectangle {
        radius: Theme.buttonRadius
        color: button.down ? "#23536a"
             : button.primary || button.outline ? (button.hovered ? "#115669" : "#093648")
             : button.danger && button.hovered ? "#572632"
             : button.hovered ? "#1c415e" : button.selected ? "#12364b"
             : button.quiet ? "transparent" : Theme.raised
        border.color: button.visualFocus ? "white" : button.primary ? Theme.accent
                      : button.outline ? "#2ec1d3" : button.selected ? "#398aa6"
                      : button.quiet ? "transparent" : Theme.frame
        Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
        Behavior on border.color { ColorAnimation { duration: Theme.hoverTime } }
    }
    contentItem: RowLayout {
        spacing: 0
        Item { Layout.fillWidth: true; visible: !button.leading }
        Image {
            visible: button.asset.toString() !== ""
            source: button.asset
            Layout.preferredWidth: button.iconSize
            Layout.preferredHeight: button.iconSize
            Layout.leftMargin: button.leading ? 12 : 0
            Layout.rightMargin: button.text ? 9 : 0
            sourceSize: Qt.size(button.iconSize, button.iconSize)
        }
        Caption {
            visible: !!button.text
            text: button.text
            color: button.danger ? Theme.error : button.selected || button.primary ? Theme.accent : Theme.text
            font.pixelSize: button.textSize
            font.weight: button.outline ? Font.Normal : Font.DemiBold
        }
        Item { Layout.fillWidth: true }
    }
}
