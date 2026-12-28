import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

Popup {
    id: editor
    required property var page
    property bool advanced: false
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(740, page.host.width - 60)
    height: Math.min(560, page.host.height - 70)
    padding: 18
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    background: Card { border.color: Theme.frame }
    function show(asJson) {
        advanced = asJson
        message.text = ""
        if (advanced) json.text = JSON.stringify(page.draft, null, 2)
        open()
    }
    function apply() {
        if (advanced) {
            try {
                const data = JSON.parse(json.text)
                if (!data || Array.isArray(data) || typeof data !== "object" || !data.id)
                    throw new Error("Expected a preset object with an ID")
                page.draft = data
                page.requestFrame()
            } catch (error) {
                message.text = String(error)
                return
            }
        }
        close()
    }
    contentItem: ColumnLayout {
        spacing: 12
        Caption { text: editor.advanced ? "Advanced preset settings" : "Edit curves"; heading: true }
        CurveEditor {
            visible: !editor.advanced
            Layout.fillWidth: true
            Layout.fillHeight: true
            preset: editor.page.draft
            onEdited: changes => editor.page.edit(changes)
        }
        ScrollView {
            visible: editor.advanced
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            TextArea {
                id: json
                font.family: "Consolas"
                font.pixelSize: 14
                color: Theme.text
                selectionColor: "#31758a"
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                background: Card { color: Theme.footer }
            }
        }
        RowLayout {
            ActionButton {
                visible: editor.advanced
                text: editor.page.shader ? "Clear HLSL" : "Load HLSL"
                hint: editor.page.shader || "Load a reviewed shader for this session only"
                selected: !!editor.page.shader
                enabled: !editor.page.desktopBusy
                onClicked: editor.page.host.studio.run("shader", {})
            }
            Caption {
                id: message
                color: Theme.warning
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                maximumLineCount: 2
            }
            ActionButton {
                visible: editor.advanced
                text: "Cancel"
                onClicked: editor.close()
            }
            ActionButton {
                text: editor.advanced ? "Apply JSON" : "Done"
                primary: true
                onClicked: editor.apply()
            }
        }
    }
}
