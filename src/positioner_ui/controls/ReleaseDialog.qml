import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

Popup {
    id: dialog
    objectName: "releaseDialog"
    required property var updates
    required property string installed
    readonly property var release: updates.release
    required property bool busy
    required property bool skipped
    signal skipRequested(string tag)
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(550, parent.width - 24)
    height: Math.min(260, parent.height - 18)
    padding: 14
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: "#b0000a14"; radius: Theme.windowRadius }
    background: Card { border.color: Theme.frame }
    onReleaseChanged: if (opened) close()
    onSkippedChanged: if (skipped && visible) close()
    onOpened: {
        feedback.text = ""
        notes.cursorPosition = 0
        scroll.contentItem.contentY = 0
        openButton.forceActiveFocus()
    }
    contentItem: ColumnLayout {
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 2
                Caption {
                    Layout.fillWidth: true
                    color: Theme.success
                    font.pixelSize: 12
                    text: "Positioner   ·   " + dialog.installed + "  →  " + (dialog.release.tag || "")
                          + (dialog.release.date ? "   ·   " + dialog.release.date : "")
                }
                Caption {
                    Layout.fillWidth: true
                    heading: true
                    text: dialog.release.title || ""
                }
            }
            ActionButton {
                objectName: "closeRelease"
                text: "×"
                textSize: 20
                quiet: true
                hint: "Close release notes"
                onClicked: dialog.close()
            }
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            TextArea {
                id: notes
                objectName: "releaseNotes"
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                text: dialog.release.notes || "No release notes were provided. See the release on GitHub for details."
                wrapMode: TextEdit.Wrap
                font.family: Theme.font
                font.pixelSize: 14
                color: Theme.text
                selectionColor: Theme.frame
                padding: 9
                rightPadding: 18
                background: Rectangle { color: Theme.footer; radius: Theme.buttonRadius }
            }
        }
        RowLayout {
            ActionButton {
                objectName: "skipRelease"
                text: "Skip this version"
                quiet: true
                enabled: !dialog.busy && !!dialog.release.tag
                hint: "Hide this update until a different release is available"
                onClicked: dialog.skipRequested(dialog.release.tag)
            }
            Caption {
                id: feedback
                objectName: "releaseFeedback"
                Layout.fillWidth: true
                font.pixelSize: 12
                color: Theme.warning
            }
            ActionButton {
                objectName: "copyReleaseUrl"
                text: "Copy URL"
                hint: dialog.release.url || ""
                onClicked: {
                    const copied = dialog.updates.copyReleaseUrl()
                    feedback.color = copied ? Theme.success : Theme.warning
                    feedback.text = copied ? "Link copied" : "Could not copy the link"
                }
            }
            ActionButton {
                id: openButton
                objectName: "openRelease"
                text: "Open on GitHub  ↗"
                hint: dialog.release.url || ""
                primary: true
                onClicked: {
                    if (dialog.updates.openRelease()) dialog.close()
                    else {
                        feedback.color = Theme.warning
                        feedback.text = "Could not open the browser"
                    }
                }
            }
        }
    }
}
