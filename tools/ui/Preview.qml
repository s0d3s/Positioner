import QtQuick
import "../../src/positioner_ui"

App {
    required property string scenario
    required property var mockStudio
    studio: mockStudio
    updates: mockStudio
    readonly property var targetSnapshotsListModel: mockStudio

    Component.onCompleted: {
        if (["transition-preview", "dense-preview"].includes(scenario)) studioPage = 1
        if (scenario === "monitor-mismatch") studioPage = 2
        if (["missing-icons", "partial-restore", "recovery-required", "locked-snapshot", "backend-unavailable"].includes(scenario))
            studioPage = 3
    }
}
