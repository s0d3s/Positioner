import QtQuick
import "controls"

PositionerWindow {
    id: window
    signal dismissed()
    signal detailsRequested()
    property bool showDetails: false
    // Tray shortcuts can open these windows even while the panel is hidden.
    transientParent: null
    minimumWidth: 420
    minimumHeight: 400
    onClosing: event => {
        event.accepted = false
        dismissed()
    }
    StatusBar {
        visible: window.footerHeight > 0
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: window.footerHeight
        studio: window.studio
        showDetails: window.showDetails
        onDetailsRequested: window.detailsRequested()
    }
}
