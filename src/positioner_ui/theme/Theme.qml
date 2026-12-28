pragma Singleton
import QtQuick

QtObject {
    readonly property color window: "#041321"
    readonly property color header: "#0a2033"
    readonly property color footer: "#071a2a"
    readonly property color surface: "#0d2539"
    readonly property color raised: "#16334b"
    readonly property color frame: "#285775"
    readonly property color divider: "#183b52"
    readonly property color accent: "#4debf3"
    readonly property color text: "#eaf4fc"
    readonly property color muted: "#a3bdd2"
    readonly property color success: "#51e9b8"
    readonly property color warning: "#ffbf69"
    readonly property color error: "#ff8296"
    readonly property var colors: ["#55f1e0", "#70b5ff", "#bb91ff", "#ffbd66", "#ff829c"]
    readonly property var colorNames: ["Aqua", "Blue", "Violet", "Amber", "Coral"]
    readonly property string font: "Segoe UI"
    readonly property string brand: "Orbitron"
    readonly property int windowRadius: 15
    readonly property int cardRadius: 12
    readonly property int buttonRadius: 8
    readonly property int titleHeight: 48
    readonly property int footerHeight: 44
    readonly property int gap: 8
    property bool motion: true
    readonly property int hoverTime: motion ? 120 : 0
    readonly property int changeTime: motion ? 180 : 0

    function wave(color) {
        let nearest = 0, distance = Infinity
        for (let i = 0; i < colors.length; i++) {
            const candidate = Qt.color(colors[i])
            const delta = Math.abs(candidate.hsvHue - color.hsvHue)
            const d = Math.min(delta, 1 - delta)
            if (d < distance) {
                nearest = i
                distance = d
            }
        }
        return Qt.resolvedUrl("../assets/waves/" + colorNames[nearest].toLowerCase() + ".png")
    }
}
