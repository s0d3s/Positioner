import QtQuick
import QtQuick.Controls.Basic
import "../theme"

Card {
    id: map
    required property var monitors
    property int selectedDisplay: -1
    readonly property var focusedDisplay: monitors[selectedDisplay] || null
    readonly property var extent: {
        if (focusedDisplay) return focusedDisplay.bounds
        if (!monitors.length) return [0, 0, 1, 1]
        return [Math.min(...monitors.map(m => m.bounds[0])), Math.min(...monitors.map(m => m.bounds[1])),
                Math.max(...monitors.map(m => m.bounds[2])), Math.max(...monitors.map(m => m.bounds[3]))]
    }
    readonly property real spanX: extent[2] - extent[0]
    readonly property real spanY: extent[3] - extent[1]
    readonly property real ratio: Math.max(0, Math.min((width - 32) / spanX, (height - 24) / spanY))
    color: Theme.window
    clip: true

    function displayAt(position) {
        for (let i = 0; i < screens.count; ++i) {
            const screen = screens.itemAt(i)
            if (screen.visible && screen.contains(screen.mapFromItem(map, position))) return i
        }
        return -1
    }

    Repeater {
        id: screens
        model: map.monitors
        delegate: Item {
            id: display
            required property var modelData
            required property int index
            readonly property var bounds: modelData.bounds
            readonly property bool snapshot: modelData.points !== undefined
            readonly property bool missing: !!modelData.missing
            readonly property color accent: missing ? Theme.warning
                : modelData.primary ? Theme.accent : "#5588a9"
            readonly property real scalePercent: modelData.scale * (modelData.scale <= 8 ? 100 : 1)
            objectName: (snapshot ? "savedDisplay" : "connectedDisplay") + index
            visible: !map.focusedDisplay || index === map.selectedDisplay
            x: (map.width - map.spanX * map.ratio) / 2 + (bounds[0] - map.extent[0]) * map.ratio
            y: (map.height - map.spanY * map.ratio) / 2 + (bounds[1] - map.extent[1]) * map.ratio
            width: (bounds[2] - bounds[0]) * map.ratio
            height: (bounds[3] - bounds[1]) * map.ratio
            MouseArea {
                id: hover
                anchors.fill: parent
                enabled: display.snapshot
                hoverEnabled: true
                acceptedButtons: Qt.NoButton
                cursorShape: map.monitors.length > 1 ? Qt.PointingHandCursor : Qt.ArrowCursor
            }
            ToolTip {
                id: details
                visible: hover.containsMouse
                delay: 400
                timeout: 3000
                background: Card { color: Theme.footer; border.color: display.accent; radius: 6 }
                contentItem: Caption { text: details.text; font.pixelSize: 12 }
                text: "Display " + (display.index + 1) + (display.modelData.primary ? " · Primary" : "")
                    + (display.missing ? " · Not connected" : "") + "\n"
                    + (display.bounds[2] - display.bounds[0]) + " × " + (display.bounds[3] - display.bounds[1])
                    + " · " + Math.round(display.scalePercent) + "% · " + (display.modelData.points?.length ?? 0) + " icons"
            }

            Rectangle {
                anchors.fill: parent
                anchors.margins: 2
                radius: 6
                color: hover.containsMouse ? Theme.raised : display.missing ? "#26252a"
                     : display.modelData.primary ? "#0d3043" : Theme.surface
                border.color: display.missing ? "transparent" : display.accent
                border.width: hover.containsMouse ? 2 : 1
            }
            Canvas {
                visible: display.missing
                anchors.fill: parent
                anchors.margins: 3
                onVisibleChanged: if (visible) requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.reset()
                    ctx.strokeStyle = Theme.warning
                    ctx.setLineDash([5, 4])
                    ctx.strokeRect(0.5, 0.5, width - 1, height - 1)
                }
            }
            Loader {
                active: display.snapshot && display.visible && width > 0 && height > 0
                anchors.fill: parent
                anchors.margins: 5
                sourceComponent: IconGrid {
                    points: display.modelData.points
                    cellSize: Math.min(...display.modelData.cell) * map.ratio
                }
            }
            Caption {
                visible: !display.snapshot
                anchors.centerIn: parent
                heading: true
                text: (display.index + 1) + (display.modelData.primary && display.width > 128 ? "  ·  Primary" : "")
            }
            Rectangle {
                readonly property bool occupied: display.snapshot && display.modelData.points.some(p =>
                    p[0] * display.width > x - 16 && p[1] * display.height < height + 16)
                visible: display.snapshot && display.width > 40 && display.height > 34
                anchors.right: parent.right
                anchors.rightMargin: 8
                y: occupied ? parent.height - height - 8 : 8
                opacity: hover.containsMouse && occupied && display.modelData.points.some(p =>
                    p[0] * display.width > x - 16 && p[1] * display.height > y - 16) ? 0 : 1
                width: badge.implicitWidth + 14
                height: 20
                radius: 6
                color: Qt.alpha(Theme.window, 0.9)
                Caption {
                    id: badge
                    anchors.centerIn: parent
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    color: display.missing || display.modelData.primary ? display.accent : Theme.muted
                    text: (display.index + 1) + (display.width < 156 ? ""
                        : display.missing ? " · Not connected" : display.modelData.primary ? " · Primary" : "")
                }
            }
        }
    }
}
