import QtQuick
import QtQuick.Controls.Basic
import "../theme"

Rectangle {
    id: viewport
    objectName: "previewViewport"
    required property var page
    readonly property var preview: page.preview
    readonly property real maxZoom: 8
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    activeFocusOnTab: true
    clip: true
    color: page.backdrop === "custom" ? page.customColor
           : page.backdrop === "neutral" ? "#676a70" : "#071a2b"
    gradient: page.backdrop === "midnight" ? midnight : null
    Gradient {
        id: midnight
        GradientStop { position: 0; color: "#071a2b" }
        GradientStop { position: 0.5; color: "#0c2337" }
        GradientStop { position: 1; color: "#06131f" }
    }
    function reset() {
        zoom = 1
        panX = panY = 0
        if (page.showing) forceActiveFocus()
    }
    function zoomBy(factor, x = width / 2, y = height / 2) {
        forceActiveFocus()
        const next = Math.min(maxZoom, Math.max(1, zoom * factor))
        const ratio = next / zoom
        zoom = next
        setPan(panX * ratio + (x - width / 2) * (1 - ratio),
               panY * ratio + (y - height / 2) * (1 - ratio))
    }
    function setPan(x, y) {
        const dx = Math.max(0, (frame.paintedWidth * zoom - width) / 2)
        const dy = Math.max(0, (frame.paintedHeight * zoom - height) / 2)
        panX = Math.max(-dx, Math.min(dx, x))
        panY = Math.max(-dy, Math.min(dy, y))
    }
    Keys.onPressed: event => {
        if (!page.showing) return
        if (event.modifiers === Qt.ControlModifier && event.key === Qt.Key_0) {
            reset()
        } else if (event.modifiers === Qt.NoModifier) {
            switch (event.key) {
            case Qt.Key_Space: if (!event.isAutoRepeat) page.togglePlayback(); break
            case Qt.Key_F: if (!event.isAutoRepeat) page.toggleExpanded(); break
            case Qt.Key_Escape: if (page.expanded) page.toggleExpanded(); break
            case Qt.Key_Home: page.seek(0); break
            case Qt.Key_End: page.seek(1); break
            case Qt.Key_Left:
            case Qt.Key_Right:
                const direction = event.key === Qt.Key_Right ? 1 : -1
                page.seek(page.fraction + direction * 1000 / (30 * Math.max(1, page.durationMs)))
                break
            default: return
            }
        } else return
        event.accepted = true
    }
    Canvas {
        anchors.fill: parent
        visible: viewport.page.backdrop === "grid" || checker
        readonly property bool checker: viewport.page.backdrop === "checkerboard"
        onCheckerChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            if (checker) {
                ctx.fillStyle = "#404955"
                ctx.fillRect(0, 0, width, height)
                ctx.fillStyle = "#545e69"
                for (let y = 0; y < height; y += 14)
                    for (let x = y % 28; x < width; x += 28) ctx.fillRect(x, y, 14, 14)
            } else {
                ctx.fillStyle = "#173247"
                for (let x = 0; x < width; x += 24) ctx.fillRect(x, 0, 1, height)
                for (let y = 0; y < height; y += 24) ctx.fillRect(0, y, width, 1)
            }
        }
    }
    Image {
        id: frame
        objectName: "previewImage"
        width: viewport.width
        height: viewport.height
        x: viewport.panX
        y: viewport.panY
        scale: viewport.zoom
        fillMode: Image.PreserveAspectFit
        cache: false
        retainWhileLoading: true
        source: viewport.page.hasScene ? viewport.preview.url || "" : ""
        onPaintedWidthChanged: if (paintedWidth > 0) viewport.setPan(x, y)
        onPaintedHeightChanged: if (paintedHeight > 0) viewport.setPan(x, y)
    }
    MouseArea {
        id: pointer
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: viewport.zoom > 1 ? pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor : Qt.ArrowCursor
        property real startX
        property real startY
        onPressed: mouse => {
            viewport.forceActiveFocus()
            startX = mouse.x - viewport.panX
            startY = mouse.y - viewport.panY
        }
        onPositionChanged: mouse => {
            if (pressed) viewport.setPan(mouse.x - startX, mouse.y - startY)
        }
        onDoubleClicked: viewport.reset()
        onWheel: wheel => {
            const delta = wheel.angleDelta.y || wheel.pixelDelta.y
            viewport.zoomBy(Math.pow(1.2, delta / 120), wheel.x, wheel.y)
        }
        readonly property string iconName: {
            if (!containsMouse || pressed || viewport.page.playing || !frame.paintedWidth || !frame.paintedHeight)
                return ""
            const pixel = frame.mapFromItem(pointer, mouseX, mouseY)
            const x = (pixel.x - (frame.width - frame.paintedWidth) / 2) / frame.paintedWidth
            const y = (pixel.y - (frame.height - frame.paintedHeight) / 2) / frame.paintedHeight
            const hit = viewport.preview.hits?.find(r =>
                x >= r[0] && y >= r[1] && x <= r[0] + r[2] && y <= r[1] + r[3])
            return hit ? hit[4] : ""
        }
        ToolTip {
            visible: !!pointer.iconName
            delay: 400
            width: Math.min(implicitWidth, pointer.width - 16)
            x: Math.min(pointer.mouseX + 12, pointer.width - width)
            y: Math.max(0, pointer.mouseY - height - 8)
            text: pointer.iconName
            contentItem: Caption {
                text: pointer.iconName
                font.pixelSize: 13
                wrapMode: Text.WrapAnywhere
            }
            background: Card {}
        }
    }
    Rectangle {
        anchors.fill: parent
        border.color: viewport.activeFocus ? "#356380" : "#264c68"
        color: "transparent"
    }
    Card {
        id: notice
        visible: !!message.text
        anchors.horizontalCenter: parent.horizontalCenter
        y: frame.source.toString() ? 10 : (parent.height - height) / 2
        width: Math.min(viewport.width - 24, message.implicitWidth + 24)
        height: message.height + 12
        Caption {
            id: message
            width: parent.width - 24
            anchors.centerIn: parent
            color: viewport.preview.error ? Theme.warning : Theme.text
            font.pixelSize: 13
            wrapMode: Text.Wrap
            maximumLineCount: 3
            text: !viewport.page.hasScene ? "Save a layout or select Effect showcase to preview"
                  : viewport.preview.error || (viewport.preview.preparing ? "Preparing preview…" : "")
        }
    }
}
