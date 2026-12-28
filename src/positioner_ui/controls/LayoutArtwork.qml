import QtQuick
import "../theme"

Rectangle {
    id: art
    required property color accent
    property bool waves: true
    property bool highlighted: false
    radius: Theme.cardRadius
    gradient: Gradient {
        GradientStop { position: 0; color: Qt.tint(Theme.window, Qt.alpha(art.accent, 0.06)) }
        GradientStop { position: 0.48; color: Qt.tint(Theme.window, Qt.alpha(art.accent, 0.13)) }
        GradientStop { position: 1; color: Theme.window }
    }
    Image {
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: -parent.height * 0.055
        anchors.margins: 1
        height: Math.min(parent.height - 2 * art.radius, parent.width * 0.59)
        source: art.waves ? Theme.wave(art.accent) : ""
        opacity: art.highlighted ? 1 : 0.88
        Behavior on opacity { NumberAnimation { duration: Theme.changeTime } }
    }
    Rectangle {
        anchors.fill: parent
        color: "transparent"
        radius: art.radius
        border.color: art.highlighted ? art.accent : Qt.tint(Theme.frame, Qt.alpha(art.accent, 0.18))
        border.width: art.highlighted ? 2 : 1
        Behavior on border.color { ColorAnimation { duration: Theme.changeTime } }
    }
}
