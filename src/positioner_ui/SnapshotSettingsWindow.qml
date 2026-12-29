import QtQuick
import QtQuick.Layouts
import "controls"
import "theme"

ChildWindowBase {
    id: workspace
    title: "Positioner Studio"
    heading: previewExpanded ? "/   " + (page === 0 ? layouts.layoutData?.name : transitions.previewTitle) : "/   Studio"
    maximizable: true
    width: 1160
    height: 760
    minimumWidth: 840
    minimumHeight: 558
    property int page: 0
    readonly property bool previewExpanded: page === 0 ? layouts.expanded : page === 1 && transitions.expanded
    footerHeight: previewExpanded ? 0 : Theme.footerHeight
    readonly property var pages: ["Layouts", "Transitions", "Displays", "Recovery"]
    property string selectedId: ""
    readonly property var layout: info.layouts.find(row => row.id === selectedId) || info.layouts[0] || null
    readonly property bool writable: !info.busy && !info.recovery
    signal settingsRequested()
    signal flagsRequested()
    showDetails: page !== 3
    onDetailsRequested: page = 3

    RowLayout {
        anchors.fill: parent
        anchors.topMargin: workspace.headerHeight + 1
        anchors.bottomMargin: workspace.footerHeight
        anchors.leftMargin: 1
        anchors.rightMargin: 1
        spacing: 0
        Rectangle {
            visible: !workspace.previewExpanded
            Layout.fillHeight: true
            implicitWidth: 176
            color: Theme.footer
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.divider }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 8
                Caption {
                    Layout.topMargin: 12
                    Layout.leftMargin: 10
                    Layout.bottomMargin: 10
                    text: "Workspace"
                    overline: true
                }
                Repeater {
                    model: workspace.pages
                    delegate: ActionButton {
                        required property int index
                        required property string modelData
                        objectName: "page" + modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: 40
                        selected: workspace.page === index
                        quiet: true
                        leading: true
                        asset: Qt.resolvedUrl("assets/" + ["layouts", "motion", "displays", "recovery"][index] + ".svg")
                        text: modelData + (index === 3 && workspace.info.recovery ? "  •" : "")
                        onClicked: workspace.page = index
                    }
                }
                Item { Layout.fillHeight: true }
                ActionButton {
                    Layout.fillWidth: true
                    text: "Desktop features"
                    asset: Qt.resolvedUrl("assets/desktop_flags.svg")
                    leading: true
                    quiet: true
                    onClicked: workspace.flagsRequested()
                }
                ActionButton {
                    Layout.fillWidth: true
                    text: "Settings"
                    asset: Qt.resolvedUrl("assets/app_settings.svg")
                    leading: true
                    quiet: true
                    onClicked: workspace.settingsRequested()
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: workspace.previewExpanded ? 8 : workspace.height < 630 ? 12 : 20
            spacing: workspace.height < 630 ? 8 : 16
            RowLayout {
                visible: !workspace.previewExpanded
                spacing: 10
                Caption {
                    text: workspace.pages[workspace.page]
                    heading: true
                    font.pixelSize: 24
                    Layout.fillWidth: true
                }
                Choice {
                    visible: workspace.page === 1 || workspace.page === 2
                    model: workspace.info.layouts.map(l => l.name)
                    keys: workspace.info.layouts.map(l => l.id)
                    selection: workspace.layout?.id || ""
                    displayText: workspace.layout?.name || "No layout"
                    onChosen: key => workspace.selectedId = key
                    Layout.preferredWidth: 214
                }
                ActionButton {
                    objectName: workspace.page === 1 ? "refreshPreview" : "refreshLayouts"
                    visible: workspace.page !== 3
                    text: "Refresh"
                    enabled: !workspace.info.busy
                    onClicked: workspace.studio.run("refresh", {})
                }
                ActionButton {
                    objectName: "openInspector"
                    visible: workspace.page === 1 && transitions.compact
                    text: "Inspector"
                    onClicked: transitions.openInspector()
                }
                ActionButton {
                    objectName: "addSnapshot"
                    visible: workspace.page === 0
                    text: "+  Save current"
                    primary: true
                    enabled: workspace.writable
                    onClicked: workspace.studio.run("save", {slot: -1})
                }
            }
            StackLayout {
                id: stack
                currentIndex: workspace.page
                onCurrentIndexChanged: if (Theme.motion && workspace.visible) reveal.restart()
                NumberAnimation {
                    id: reveal
                    target: stack
                    property: "opacity"
                    from: 0.65
                    to: 1
                    duration: 160
                }
                Layout.fillWidth: true
                Layout.fillHeight: true
                LayoutsPage { id: layouts; host: workspace }
                TransitionsPage { id: transitions; host: workspace }
                DisplaysPage { host: workspace }
                RecoveryPage { host: workspace }
            }
        }
    }
}
