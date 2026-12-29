import QtQuick
import "../theme"

DisplayMap {
    id: preview
    objectName: "layoutPreview"
    required property var layoutData
    readonly property string layoutId: layoutData?.id || ""
    property bool expanded: false
    monitors: layoutData?.displays || []
    onLayoutIdChanged: {
        selectedDisplay = -1
        expanded = false
    }
    onFocusedDisplayChanged: if (!focusedDisplay) selectedDisplay = -1
    onVisibleChanged: if (!visible) expanded = false
    activeFocusOnTab: true
    function toggleExpanded() {
        expanded = !expanded
        forceActiveFocus()
    }
    TapHandler {
        exclusiveSignals: TapHandler.SingleTap | TapHandler.DoubleTap
        onSingleTapped: point => {
            if (preview.monitors.length > 1) {
                preview.selectedDisplay = preview.focusedDisplay ? -1 : preview.displayAt(point.position)
                preview.forceActiveFocus()
            }
        }
        onDoubleTapped: preview.toggleExpanded()
    }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_F) toggleExpanded()
        else if (event.key === Qt.Key_Escape && expanded) toggleExpanded()
        else if (event.key === Qt.Key_Escape && focusedDisplay) selectedDisplay = -1
        else return
        event.accepted = true
    }
    Loader {
        anchors.fill: parent
        active: !preview.monitors.length
        sourceComponent: IconGrid {
            legacy: true
            points: preview.layoutData?.points || []
        }
    }
    Caption {
        visible: !preview.monitors.length && !preview.layoutData?.points.length
        anchors.centerIn: parent
        text: preview.layoutData ? "No saved icon positions" : "Save a layout to preview"
        muted: true
    }
}
