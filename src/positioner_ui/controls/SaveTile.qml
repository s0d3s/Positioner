import QtQuick
import QtQuick.Controls.Basic
import "../theme"

AbstractButton {
    id: tile
    text: "Save"
    Accessible.name: "Save current layout"
    opacity: enabled ? 1 : 0.5
    background: Rectangle {
        color: tile.hovered || tile.visualFocus ? Theme.raised : Theme.footer
        radius: Theme.cardRadius
        Behavior on color { ColorAnimation { duration: Theme.hoverTime } }
        Canvas {
            anchors.fill: parent
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                c.strokeStyle = "#7297b5"
                c.setLineDash([4, 3])
                c.beginPath()
                c.roundedRect(1, 1, width - 2, height - 2, 11, 11)
                c.stroke()
            }
        }
    }
    contentItem: Column {
        topPadding: (height - 49) / 2
        Caption { anchors.horizontalCenter: parent.horizontalCenter; text: "+"; font.pixelSize: 31; height: 29 }
        Caption { anchors.horizontalCenter: parent.horizontalCenter; text: tile.text; font.pixelSize: 13 }
    }
}
