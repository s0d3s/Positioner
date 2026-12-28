import QtQuick
import QtQuick.Layouts
import "../theme"

ColumnLayout {
    id: editor
    required property var preset
    signal edited(var change)
    property string kind: "bezier"
    readonly property var points: {
        if (kind === "bezier") {
            const b = preset.bezier || [0.25, 0.1, 0.25, 1]
            return [[0, 0], [b[0], b[1]], [b[2], b[3]], [1, 1]]
        }
        return preset[kind] || [[0, 0], [0.5, 1], [1, kind === "envelope" ? 0 : 1]]
    }
    function commit(values) {
        if (kind === "bezier")
            edited({bezier: values[1].concat(values[2])})
        else if (kind === "keyframes")
            edited({keyframes: values})
        else
            edited({envelope: values})
    }
    onPointsChanged: plot.requestPaint()
    RowLayout {
        Choice {
            keys: ["bezier", "keyframes", "envelope"]
            model: ["Bézier", "Keyframes", "Effect envelope"]
            selection: editor.kind
            onChosen: key => editor.kind = key
        }
        ActionButton {
            visible: editor.kind !== "envelope"
            text: "Use for X"
            onClicked: editor.edited({curve: editor.kind})
        }
        ActionButton {
            visible: editor.kind !== "envelope"
            text: "Use for Y"
            onClicked: editor.edited({curveY: editor.kind})
        }
        Item { Layout.fillWidth: true }
        ActionButton {
            text: "Reset"
            onClicked: editor.commit(editor.kind === "bezier" ? [[0, 0], [0.25, 0.1], [0.25, 1], [1, 1]]
                : [[0, 0], [0.5, 1], [1, editor.kind === "envelope" ? 0 : 1]])
        }
    }
    Card {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Canvas {
            id: plot
            anchors.fill: parent
            anchors.margins: 14
            function px(i) { return editor.points[i][0] * width }
            function py(i) { return (1 - editor.points[i][1]) * height }
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                c.strokeStyle = Theme.frame
                for (let i = 0; i <= 10; ++i) {
                    c.beginPath()
                    c.moveTo(i * width / 10, 0)
                    c.lineTo(i * width / 10, height)
                    c.moveTo(0, i * height / 10)
                    c.lineTo(width, i * height / 10)
                    c.stroke()
                }
                c.lineWidth = 2
                c.beginPath()
                c.moveTo(px(0), py(0))
                if (editor.kind === "bezier") {
                    c.lineTo(px(1), py(1))
                    c.moveTo(px(2), py(2))
                    c.lineTo(px(3), py(3))
                    c.stroke()
                    c.beginPath()
                    c.moveTo(px(0), py(0))
                    c.bezierCurveTo(px(1), py(1), px(2), py(2), px(3), py(3))
                } else {
                    for (let i = 1; i < editor.points.length; i++) c.lineTo(px(i), py(i))
                }
                c.strokeStyle = Theme.accent
                c.stroke()
            }
            Repeater {
                model: editor.points.length
                Rectangle {
                    required property int index
                    x: plot.px(index) - 6
                    y: plot.py(index) - 6
                    width: 12
                    height: 12
                    radius: 6
                    color: Theme.text
                }
            }
            MouseArea {
                anchors.fill: parent
                anchors.margins: -10
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                property int selected: -1
                onPressed: mouse => {
                    const x = mouse.x - 10, y = mouse.y - 10
                    const points = editor.points.slice()
                    selected = points.findIndex((p, i) =>
                        Math.abs(plot.px(i) - x) < 10 && Math.abs(plot.py(i) - y) < 10)
                    if (editor.kind === "bezier") {
                        if (selected === 0 || selected === 3) selected = -1
                        return
                    }
                    if (mouse.button === Qt.RightButton) {
                        if (selected > 0 && selected < points.length - 1) {
                            points.splice(selected, 1)
                            editor.commit(points)
                        }
                        selected = -1
                    } else if (selected < 0 && x > 0 && x < plot.width && points.length < 256) {
                        selected = points.findIndex(p => p[0] > x / plot.width)
                        if (selected > 0 && points[selected - 1][0] !== x / plot.width) {
                            points.splice(selected, 0, [x / plot.width, Math.max(0, Math.min(1, 1 - y / plot.height))])
                            editor.commit(points)
                        }
                    }
                }
                onPositionChanged: mouse => {
                    if (selected < 0 || !pressed) return
                    const points = editor.points.slice()
                    let x = Math.max(0, Math.min(1, (mouse.x - 10) / plot.width))
                    if (editor.kind !== "bezier") {
                        if (selected === 0 || selected === points.length - 1) x = points[selected][0]
                        else if (x <= points[selected - 1][0] || x >= points[selected + 1][0]) return
                    }
                    points[selected] = [x, Math.max(0, Math.min(1, 1 - (mouse.y - 10) / plot.height))]
                    editor.commit(points)
                }
            }
        }
    }
    Caption {
        text: editor.kind === "bezier" ? "Drag the two control points. Time runs left to right."
              : "Click to add a point, drag to adjust or right-click to remove."
        muted: true
        font.pixelSize: 13
    }
}
