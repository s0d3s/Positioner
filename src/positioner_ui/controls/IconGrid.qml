import QtQuick
import "../theme"

Item {
    id: field
    required property var points
    property real cellSize: 0
    property bool legacy: false
    readonly property real spacing: Math.min(cellSize || 16,
        Math.sqrt(width * height / Math.max(1, points.length)))
    readonly property int markerSize: legacy || spacing >= 14 ? 9 : spacing >= 8 ? 6 : 3
    clip: true
    Canvas {
        id: grid
        // Extend into the existing margin so edge icons also have four corners.
        readonly property int inset: field.legacy ? 9 : 0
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
            ctx.fillStyle = field.legacy ? Theme.divider : "#28506a"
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
        readonly property int iconWidth: field.markerSize
        readonly property int iconHeight: iconWidth === 9 ? 8 : iconWidth
        readonly property var markers: {
            const result = []
            const drawn = {}
            const spanX = Math.max(0, width - (field.legacy ? 10 : iconWidth))
            const spanY = Math.max(0, height - (field.legacy ? 12 : iconWidth === 9 ? 11 : iconHeight))
            field.points.forEach((point, i) => {
                const x = spanX * point[0]
                const y = spanY * point[1]
                const cell = Math.floor(x / 3) + ":" + Math.floor(y / 3)
                if (drawn[cell]) {
                    drawn[cell].count++
                    return
                }
                drawn[cell] = {x, y, i, count: 1}
                result.push(drawn[cell])
            })
            return result
        }
        onMarkersChanged: requestPaint()
        anchors.fill: parent
        anchors.margins: field.legacy ? 12 : 0
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            for (const {x, y, i, count} of markers) {
                ctx.fillStyle = ["#56d9ec", "#9da8ff", "#77e2b2", "#f8c482"][i % 4]
                if (iconWidth === 3) {
                    ctx.beginPath()
                    ctx.arc(x + 1.5, y + 1.5, 1.5, 0, 2 * Math.PI)
                    ctx.fill()
                } else {
                    ctx.fillRect(x, y, iconWidth, iconHeight)
                    if (iconWidth === 9) {
                        ctx.fillStyle = "#67849e"
                        ctx.fillRect(x, y + 10, iconWidth, 1)
                    }
                }
                if (count > 1) {
                    ctx.strokeStyle = Theme.text
                    ctx.strokeRect(x - 1, y - 1, iconWidth + 2, iconHeight + 2)
                }
            }
        }
    }
}
