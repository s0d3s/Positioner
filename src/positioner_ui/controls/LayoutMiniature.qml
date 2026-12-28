import QtQuick

Canvas {
    id: miniature
    required property var points
    required property color accent
    property int dotSize: 9
    onPointsChanged: requestPaint()
    onAccentChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        if (!width || !height) return
        const cols = Math.max(1, Math.floor(width / (dotSize * 1.6)))
        const rows = Math.max(1, Math.round(height / (dotSize * 1.6)))
        const occupied = {}
        ctx.fillStyle = accent
        for (const p of points) {
            const col = Math.round(p[0] * (cols - 1)), row = Math.round(p[1] * (rows - 1))
            const cell = row * cols + col
            if (occupied[cell]) continue
            occupied[cell] = true
            const x = col * (width - dotSize) / Math.max(1, cols - 1)
            const y = row * (height - dotSize) / Math.max(1, rows - 1)
            ctx.beginPath()
            ctx.roundedRect(x, y, dotSize, dotSize, dotSize * 0.2, dotSize * 0.2)
            ctx.fill()
        }
    }
}
