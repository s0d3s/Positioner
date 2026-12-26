import QtQuick
import "../../src/positioner_ui"

App {
    required property string scenario

    Component.onCompleted: {
        const slots = targetSnapshotsListModel
        slots.hideShowIsActive = scenario === "icons-hidden"
        slots.enableSlotControls = scenario !== "disabled-controls"
        slots.isFirstSlotActive = scenario === "all-slots-filled"

        switch (scenario) {
        case "empty-snapshots":
            slots.selectedSnapshotIndex = -1
            slots.clear()
            break
        case "all-slots-filled":
            slots.indexAttachedToFirstSlot = 0
            slots.indexAttachedToSecondSlot = 1
            slots.indexAttachedToThirdSlot = 2
            break
        case "locked-snapshot":
            slots.setProperty(0, "snapshotLocked", true)
            slots.setProperty(0, "snapshotName", "RestorePoint")
            break
        case "long-names":
            slots.setProperty(0, "snapshotName", "Ultrawide workstation before docking")
            break
        case "many-snapshots":
            while (slots.count < 50) {
                slots.append({ snapshotName: "Snapshot " + (slots.count + 1),
                               snapshotDate: "2024-01-01 10:00:00", snapshotLocked: false })
            }
            break
        case "startup-restore":
            appSettings.restoreFromSnapshotOnSystemStartup = 1
            break
        }
    }
}
