import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

AbstractButton {
    id: toggle
    objectName: "experimentalToggle"
    required property bool expanded
    required property int total
    required property int activeCount
    readonly property string caution: "Explorer may ignore these legacy settings or behave differently across Windows versions."
    implicitHeight: expanded ? 32 : 40
    text: "Experimental features"
    Accessible.name: text + ", " + activeCount + " active"
    Accessible.description: caution
    Accessible.expandable: true
    Accessible.expanded: expanded
    ToolTip.visible: (hovered || visualFocus) && !expanded
    ToolTip.delay: 600
    ToolTip.text: caution
    contentItem: RowLayout {
        spacing: 10
        Image {
            Layout.leftMargin: 4
            source: "../assets/flask.svg"
            sourceSize: Qt.size(23, 23)
        }
        ColumnLayout {
            Layout.fillWidth: false
            spacing: 1
            Caption {
                text: toggle.text
                font.weight: Font.DemiBold
                color: Theme.warning
            }
            Caption {
                visible: !toggle.expanded
                text: toggle.total + " legacy Windows settings"
                font.pixelSize: 12
                muted: true
            }
        }
        Item { Layout.fillWidth: true }
        Rectangle {
            visible: toggle.activeCount > 0
            implicitWidth: counter.implicitWidth + 18
            implicitHeight: 23
            radius: 12
            color: Qt.alpha(Theme.warning, 0.09)
            border.color: Qt.alpha(Theme.warning, 0.36)
            Caption {
                id: counter
                objectName: "experimentalCount"
                anchors.centerIn: parent
                text: toggle.activeCount + " active"
                font.pixelSize: 12
                color: Theme.warning
            }
        }
        Image {
            Layout.rightMargin: 5
            source: "../assets/chevron.svg"
            sourceSize: Qt.size(17, 17)
            rotation: toggle.expanded ? 0 : -90
            Behavior on rotation { NumberAnimation { duration: Theme.hoverTime } }
        }
    }
}
