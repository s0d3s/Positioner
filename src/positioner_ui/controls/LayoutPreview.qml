import QtQuick
import "../theme"

Card {
    id: preview
    objectName: "layoutPreview"
    required property var layoutData
    property real fraction: 1
    property string frame: ""
    color: Theme.window
    clip: true
    Canvas {
        id: grid
        // Extend into the existing margin so edge icons also have four corners.
        readonly property int inset: 9
        anchors.fill: canvas
        anchors.margins: -inset
        readonly property var markers: canvas.markers
        onMarkersChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        function pitch(values) {
            values.sort((a, b) => a - b)
            let gap = Infinity
            for (let i = 1; i < values.length; ++i) {
                const delta = values[i] - values[i - 1]
                if (delta >= 12) gap = Math.min(gap, delta)
            }
            // Subdivide sparse rows and columns without losing their alignment.
            return isFinite(gap) ? gap / Math.round(gap / 16) : 16
        }

        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.fillStyle = Theme.divider
            const dx = pitch(markers.map(m => m.x))
            const dy = pitch(markers.map(m => m.y))
            const cx = inset + canvas.iconWidth / 2
            const cy = inset + canvas.iconHeight / 2
            const x0 = cx + (markers[0]?.x ?? 0) - dx / 2
            const y0 = cy + (markers[0]?.y ?? 0) - dy / 2
            const col = Math.ceil(-x0 / dx)
            const row = Math.ceil(-y0 / dy)
            for (let x = x0 + col * dx; x < width; x += dx)
                for (let y = y0 + row * dy; y < height; y += dy)
                    ctx.fillRect(x - 0.75, y - 0.75, 1.5, 1.5)

            // Free-positioned icons need local corners, not a snap to the nearest cell.
            for (const m of markers)
                ctx.clearRect(cx + m.x - dx, cy + m.y - dy, 2 * dx, 2 * dy)
            ctx.beginPath()
            ctx.fillRule = Qt.WindingFill
            for (const m of markers) {
                const left = cx + m.x - dx / 2 - 0.75
                const top = cy + m.y - dy / 2 - 0.75
                ctx.rect(left, top, 1.5, 1.5)
                ctx.rect(left + dx, top, 1.5, 1.5)
                ctx.rect(left, top + dy, 1.5, 1.5)
                ctx.rect(left + dx, top + dy, 1.5, 1.5)
            }
            ctx.fill()
        }
    }
    Canvas {
        id: canvas
        readonly property int iconWidth: 9
        readonly property int iconHeight: 8
        property var points: preview.layoutData?.points || []
        property real fraction: preview.fraction
        readonly property var markers: {
            if (preview.frame) return []
            const result = []
            const drawn = {}
            points.forEach((point, i) => {
                const x = (width - 10) * (0.5 + fraction * (point[0] - 0.5))
                const y = (height - 12) * (0.5 + fraction * (point[1] - 0.5))
                const cell = Math.floor(x / 12) + ":" + Math.floor(y / 14)
                if (drawn[cell]) return
                drawn[cell] = true
                result.push({x, y, i})
            })
            return result
        }
        onMarkersChanged: requestPaint()
        anchors.fill: parent
        anchors.margins: 12
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            for (const {x, y, i} of markers) {
                ctx.fillStyle = ["#56d9ec", "#9da8ff", "#77e2b2", "#f8c482"][i % 4]
                ctx.fillRect(x, y, iconWidth, iconHeight)
                ctx.fillStyle = "#67849e"
                ctx.fillRect(x, y + 10, iconWidth, 1)
            }
        }
    }
    Image {
        anchors.fill: parent
        anchors.margins: 6
        fillMode: Image.PreserveAspectFit
        source: preview.frame
        cache: false
    }
    Caption {
        visible: !preview.frame && !canvas.points.length
        anchors.centerIn: parent
        text: preview.layoutData ? "No saved icon positions" : "Save a layout to preview"
        muted: true
    }
}
