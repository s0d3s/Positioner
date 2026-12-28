import QtQuick
import QtQuick.Layouts
import "controls"
import "theme"

Window {
    id: frame
    required property var studio
    readonly property var info: studio.state
    readonly property var settings: info.settings
    property bool quickPanel: false
    property bool maximizable: false
    property string heading: title
    property url headingIcon
    property alias actions: tools.data
    property alias besideTitle: accessory.data
    property int headerHeight: Theme.titleHeight
    property int footerHeight: Theme.footerHeight
    readonly property bool maximized: visibility === Window.Maximized
    readonly property int rounding: maximized ? 0 : Theme.windowRadius
    flags: Qt.Window | Qt.FramelessWindowHint | (maximizable ? Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint : 0)
    color: "transparent"
    onVisibleChanged: if (visible && Theme.motion) fadeIn.restart()
    NumberAnimation {
        id: fadeIn
        target: frame.contentItem
        property: "opacity"
        from: 0.76
        to: 1
        duration: 150
    }
    function toggleMaximized() {
        if (!maximizable) return
        // Let Qt release the pointer grab before Windows resizes the native surface.
        Qt.callLater(() => {
            if (maximized) showNormal()
            else showMaximized()
        })
    }
    Rectangle {
        anchors.fill: parent
        radius: frame.rounding
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.header }
            GradientStop { position: frame.headerHeight / frame.height; color: Theme.footer }
            GradientStop { position: 0.5; color: Theme.window }
            GradientStop { position: 1; color: Theme.footer }
        }
        border.color: Theme.frame
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: frame.width * 0.78
            height: 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 0.5; color: "#983fc4ea" }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            radius: Math.max(0, frame.rounding - 1)
            border.color: "#28346b88"
            color: "transparent"
        }
    }
    Item {
        anchors.fill: parent
        Rectangle {
            x: 1
            y: frame.headerHeight
            height: 1
            width: frame.width - 2
            color: Theme.divider
        }
        Rectangle {
            x: 1
            y: frame.height - frame.footerHeight
            height: 1
            width: frame.width - 2
            color: Theme.divider
        }
        Rectangle {
            visible: frame.info.busy
            x: 1
            y: frame.height - frame.footerHeight
            height: 2
            width: (frame.width - 2) * frame.info.progress
            color: Theme.accent
            z: 1
        }
    }
    RowLayout {
        height: frame.headerHeight
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.leftMargin: frame.quickPanel ? 21 : 16
        anchors.rightMargin: frame.quickPanel ? 8 : 7
        spacing: 3
        Image {
            visible: frame.headingIcon.toString() !== ""
            source: frame.headingIcon
            sourceSize: Qt.size(22, 22)
            Layout.rightMargin: 6
        }
        Item {
            Layout.fillHeight: true
            Layout.fillWidth: true
            Item {
                anchors.fill: parent
                DragHandler {
                    target: null
                    onActiveChanged: if (active) frame.startSystemMove()
                }
                TapHandler { onDoubleTapped: frame.toggleMaximized() }
            }
            RowLayout {
                anchors.fill: parent
                spacing: 12
                Caption {
                    visible: frame.quickPanel || frame.maximizable
                    text: "Positioner"
                    font.family: Theme.brand
                    font.pixelSize: frame.quickPanel ? 22 : 19
                    font.letterSpacing: 1
                    color: Theme.accent
                }
                RowLayout { id: accessory; visible: frame.quickPanel }
                Caption {
                    Layout.fillWidth: true
                    visible: !frame.quickPanel
                    text: frame.heading
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                }
                Item { visible: frame.quickPanel; Layout.fillWidth: true }
            }
        }
        RowLayout { id: tools; spacing: 4 }
        ActionButton {
            objectName: "minimizeWindow"
            quiet: true
            text: "−"
            textSize: 19
            hint: frame.quickPanel ? "Hide to tray" : "Minimize"
            onClicked: frame.quickPanel ? frame.close() : frame.showMinimized()
        }
        ActionButton {
            visible: frame.maximizable
            objectName: "maximizeWindow"
            quiet: true
            text: frame.maximized ? "❐" : "□"
            textSize: 17
            hint: frame.maximized ? "Restore window" : "Maximize"
            onClicked: frame.toggleMaximized()
        }
        ActionButton {
            objectName: "closeWindow"
            visible: !frame.quickPanel
            quiet: true
            danger: hovered
            text: "×"
            textSize: 20
            hint: "Close"
            onClicked: frame.close()
        }
    }
    Item {
        anchors.fill: parent
        z: 10
        Repeater {
            model: frame.quickPanel || frame.maximized ? [] : [
                Qt.LeftEdge, Qt.RightEdge, Qt.TopEdge, Qt.BottomEdge,
                Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.TopEdge,
                Qt.LeftEdge | Qt.BottomEdge, Qt.RightEdge | Qt.BottomEdge
            ]
            MouseArea {
                required property int modelData
                readonly property bool horizontal: !!(modelData & (Qt.LeftEdge | Qt.RightEdge))
                readonly property bool vertical: !!(modelData & (Qt.TopEdge | Qt.BottomEdge))
                readonly property int grip: horizontal && vertical ? 11 : 5
                width: horizontal ? grip : frame.width - 22
                height: vertical ? grip : frame.height - 22
                x: !horizontal ? 11 : modelData & Qt.RightEdge ? frame.width - width : 0
                y: !vertical ? 11 : modelData & Qt.BottomEdge ? frame.height - height : 0
                cursorShape: !vertical ? Qt.SizeHorCursor : !horizontal ? Qt.SizeVerCursor
                           : !!(modelData & Qt.LeftEdge) === !!(modelData & Qt.TopEdge)
                             ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor
                onPressed: frame.startSystemResize(modelData)
            }
        }
    }
}
