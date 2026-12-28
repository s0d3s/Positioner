pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import "../theme"

ComboBox {
    id: box
    property var keys: model
    property bool featured: false
    readonly property real menuWidthLimit: Window.width - 48
    readonly property real menuHeightLimit: featured ? Window.height - 64 : 232
    required property var selection
    signal chosen(var key)
    currentIndex: keys.indexOf(selection)
    onActivated: index => chosen(keys[index])
    implicitWidth: 160
    implicitHeight: 34
    opacity: enabled ? 1 : 0.5
    leftPadding: featured ? 40 : 11
    rightPadding: 28
    background: Rectangle {
        color: box.featured ? Theme.raised : Theme.footer
        border.color: box.activeFocus || box.hovered ? Theme.accent : Theme.frame
        radius: Theme.buttonRadius
        Behavior on border.color { ColorAnimation { duration: Theme.hoverTime } }
        Image {
            visible: box.featured
            anchors.left: parent.left
            anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            source: "../assets/motion.svg"
            sourceSize: Qt.size(18, 18)
        }
    }
    contentItem: Caption {
        id: label
        text: box.displayText
        font.pixelSize: box.featured ? 15 : 13
    }
    ToolTip.visible: featured && label.truncated && hovered && !popup.visible
    ToolTip.delay: 450
    ToolTip.text: displayText
    indicator: Image {
        source: "../assets/chevron.svg"
        sourceSize: Qt.size(16, 16)
        x: box.width - 25
        y: (box.height - height) / 2
        rotation: box.popup.visible ? 180 : 0
    }
    popup: Popup {
        readonly property real menuWidth: box.featured
            ? Math.ceil(box.model.reduce((w, name) => Math.max(w, rowFont.advanceWidth(name)), 0)) + 32
            : 0
        FontMetrics { id: rowFont; font.family: Theme.font; font.pixelSize: 13 }
        y: box.featured ? -height - 3 : box.height + 3
        x: (box.width - width) / 2
        width: box.featured ? Math.min(box.menuWidthLimit, Math.max(box.width, menuWidth)) : box.width
        padding: 4
        implicitHeight: Math.min(contentItem.implicitHeight + 8, box.menuHeightLimit)
        margins: 8
        background: Card { border.color: Theme.frame }
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: box.delegateModel
            currentIndex: box.highlightedIndex
            ScrollIndicator.vertical: ScrollIndicator {}
        }
    }
    delegate: ItemDelegate {
        id: row
        required property int index
        required property var modelData
        width: box.popup.availableWidth
        height: 32
        contentItem: Caption { text: row.modelData; font.pixelSize: 13 }
        background: Rectangle {
            radius: 4
            color: row.index === box.highlightedIndex ? Theme.raised : "transparent"
        }
    }
}
