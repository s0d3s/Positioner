import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "controls"
import "theme"

ColumnLayout {
    id: page
    required property var host
    readonly property var info: host.info
    property bool confirming: false
    onVisibleChanged: confirming = false
    spacing: 14
    Card {
        Layout.fillWidth: true
        implicitHeight: actions.implicitHeight + 32
        ColumnLayout {
            id: actions
            anchors.fill: parent
            anchors.margins: 16
            spacing: 12
            Caption {
                text: page.info.recovery ? "Protected recovery layout" : "No pending recovery"
                color: page.info.recovery ? Theme.warning : Theme.success
                heading: true
            }
            Caption {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                muted: true
                text: page.info.recovery
                    ? "Recover the original desktop, or archive the recovery as a regular layout to allow changes without restoring."
                    : "A protected copy of the desktop is kept while icons are hidden."
            }
            RowLayout {
                enabled: !page.info.busy
                ActionButton {
                    objectName: "recoverDesktop"
                    text: "Recover desktop"
                    visible: page.info.recovery
                    primary: true
                    onClicked: page.host.studio.run("recover", {})
                }
                ActionButton {
                    objectName: "archiveRecovery"
                    text: page.confirming ? "Confirm archive" : "Archive as layout"
                    visible: page.info.recovery
                    onClicked: {
                        if (page.confirming) page.host.studio.run("archive", {})
                        page.confirming = !page.confirming
                    }
                }
                ActionButton {
                    visible: !page.info.recovery
                    enabled: page.info.undo
                    text: "Undo last restore"
                    onClicked: page.host.studio.run("undo", {})
                }
                ActionButton { visible: page.confirming; text: "Cancel"; onClicked: page.confirming = false }
            }
        }
    }
    RowLayout {
        Caption { text: "Operation details"; overline: true; Layout.fillWidth: true }
        ActionButton {
            text: "Refresh"
            enabled: !page.info.busy
            onClicked: page.host.studio.run("refresh", {})
        }
    }
    ListView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 8
        model: [page.info.status].concat(page.info.details)
        ScrollBar.vertical: ScrollBar {}
        delegate: Caption {
            required property string modelData
            required property int index
            width: ListView.view.width - 12
            wrapMode: Text.Wrap
            text: modelData
            muted: index > 0
        }
    }
}
