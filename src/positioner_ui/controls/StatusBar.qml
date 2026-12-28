import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../theme"

Item {
    id: bar
    required property var studio
    readonly property var info: studio.state
    property bool showDetails: true
    property bool panel: false
    signal detailsRequested()
    implicitHeight: Theme.footerHeight
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 17
        anchors.rightMargin: 10
        spacing: 8
        Rectangle {
            id: dot
            width: 9
            height: 9
            radius: 5
            color: bar.info.recovery && !bar.info.hidden ? Theme.warning
                 : bar.info.error ? Theme.error : bar.info.busy ? Theme.accent : Theme.success
            SequentialAnimation on scale {
                id: pulse
                running: false
                NumberAnimation { to: 1.4; duration: 130 }
                NumberAnimation { to: 1; duration: 220 }
            }
        }
        AbstractButton {
            id: details
            objectName: "operationDetails"
            Layout.fillWidth: true
            Layout.fillHeight: true
            enabled: bar.showDetails && !bar.info.busy
            text: bar.info.status
            Accessible.name: text + (bar.info.recovery ? ", Recovery" : ", Details")
            onTextChanged: if (!bar.info.busy && !bar.info.error && Theme.motion) pulse.restart()
            ToolTip.visible: hovered && message.truncated
            ToolTip.text: text
            onClicked: bar.detailsRequested()
            contentItem: RowLayout {
                spacing: 6
                Caption {
                    id: message
                    Layout.maximumWidth: Math.max(1, details.width - 20)
                    text: details.text
                    font.pixelSize: bar.panel ? 14 : 13
                    color: details.hovered || details.visualFocus ? Theme.accent :
                           bar.info.error ? dot.color : Theme.muted
                }
                Image {
                    visible: details.enabled
                    source: "../assets/chevron.svg"
                    sourceSize: Qt.size(12, 12)
                    rotation: -90
                }
                Item { Layout.fillWidth: true }
            }
        }
        Caption { visible: bar.info.busy; text: Math.round(bar.info.progress * 100) + "%" }
        ActionButton {
            visible: bar.info.canStop
            objectName: "stopOperation"
            text: "Stop"
            onClicked: bar.studio.run("stop", {})
        }
        ActionButton {
            visible: !bar.panel && details.enabled && bar.info.recovery
            text: "Recovery"
            onClicked: bar.detailsRequested()
        }
    }
}
