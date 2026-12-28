import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

Card {
    id: inspector
    objectName: "previewInspector"
    required property var page
    readonly property var draft: page.draft
    readonly property var curves: ["linear", "ease_in", "ease_out", "ease_in_out", "cubic",
                                   "spring", "bounce", "bezier", "keyframes"]
    readonly property var curveTitles: ["Linear", "Ease in", "Ease out", "Ease in / out",
                                        "Cubic", "Spring", "Bounce", "Bézier", "Keyframes"]
    readonly property bool distance: draft.duration === "distance"
    property alias copyName: presetName.text
    signal dismissed()

    component Section: AbstractButton {
        id: section
        Layout.fillWidth: true
        implicitHeight: 30
        checkable: true
        contentItem: RowLayout {
            Caption {
                Layout.fillWidth: true
                text: section.text
                overline: true
                color: section.hovered || section.visualFocus ? Theme.accent : Theme.muted
            }
            Image {
                source: "../assets/chevron.svg"
                sourceSize: Qt.size(16, 16)
                rotation: section.checked ? 0 : -90
            }
        }
    }
    component FieldLabel: Caption {
        Layout.preferredWidth: 86
        font.pixelSize: 13
    }
    component Divider: Rectangle {
        Layout.fillWidth: true
        implicitHeight: 1
        color: Theme.frame
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 7
        RowLayout {
            visible: inspector.page.compact
            Caption { Layout.fillWidth: true; text: "Inspector"; heading: true }
            ActionButton {
                objectName: "closeInspector"
                text: "Done"
                onClicked: inspector.dismissed()
            }
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.rightMargin: -9
            contentWidth: availableWidth
            clip: true
            ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded
            property real revealTop: -1
            onContentHeightChanged: {
                if (revealTop < 0) return
                const flick = contentItem as Flickable
                flick.contentY = Math.max(0, Math.min(revealTop, contentHeight - availableHeight))
                revealTop = -1
            }
            ColumnLayout {
                width: scroll.availableWidth - 12
                spacing: 5
                Section { id: movement; text: "Movement"; checked: true }
                GridLayout {
                    visible: movement.checked
                    Layout.fillWidth: true
                    columns: 2
                    rowSpacing: 6
                    FieldLabel { text: "Curve X" }
                    Choice {
                        Layout.fillWidth: true
                        model: inspector.curveTitles
                        keys: inspector.curves
                        selection: inspector.draft.curve || ""
                        onChosen: key => inspector.page.edit({curve: key})
                    }
                    FieldLabel { text: "Curve Y" }
                    Choice {
                        Layout.fillWidth: true
                        model: inspector.curveTitles
                        keys: inspector.curves
                        selection: inspector.draft.curveY || inspector.draft.curve || ""
                        onChosen: key => inspector.page.edit({curveY: key})
                    }
                    RowLayout {
                        Layout.columnSpan: 2
                        Layout.fillWidth: true
                        Choice {
                            Layout.preferredWidth: 135
                            model: ["Time (ms)", "Speed (px/s)"]
                            keys: ["fixed", "distance"]
                            selection: inspector.draft.duration || "fixed"
                            onChosen: key => inspector.page.edit({duration: key})
                        }
                        EditField {
                            id: timing
                            objectName: "previewTiming"
                            Layout.fillWidth: true
                            Accessible.name: inspector.distance ? "Speed in pixels per second" : "Time in milliseconds"
                            readonly property real current: inspector.distance
                                ? inspector.draft.speed || 1500 : inspector.draft.ms || 0
                            text: String(current)
                            validator: IntValidator {
                                bottom: inspector.distance ? 1 : 0
                                top: inspector.distance ? 100000 : 60000
                            }
                            // A plain JS Number reaches Python as a float, even for whole milliseconds.
                            function updateTiming(value: int) {
                                if (value !== current)
                                    inspector.page.edit(inspector.distance ? {speed: value} : {ms: value})
                            }
                            onTextEdited: if (acceptableInput) updateTiming(Number.fromLocaleString(Qt.locale(), text))
                            onActiveFocusChanged: if (!activeFocus && !acceptableInput) text = Qt.binding(() => String(current))
                        }
                    }
                }
                Divider {}
                Section { id: effect; text: "Effect"; checked: true }
                GridLayout {
                    visible: effect.checked
                    Layout.fillWidth: true
                    columns: 2
                    FieldLabel { text: "Style" }
                    Choice {
                        Layout.fillWidth: true
                        enabled: !inspector.page.shader
                        model: ["None", "Glitch", "Particle vortex", "Dust transfer", "Silk flow"]
                        keys: ["none", "glitch", "particle-vortex", "dust-transfer", "silk-flow"]
                        selection: inspector.draft.effect || "none"
                        onChosen: key => inspector.page.edit({effect: key})
                    }
                    FieldLabel { text: "Intensity" }
                    GlowSlider {
                        Accessible.name: "Effect intensity"
                        Layout.fillWidth: true
                        value: inspector.draft.intensity || 0
                        onMoved: inspector.page.edit({intensity: value})
                    }
                }
                ActionButton {
                    visible: !!inspector.page.shader
                    text: "Clear HLSL"
                    hint: inspector.page.shader
                    selected: true
                    enabled: !inspector.page.desktopBusy
                    onClicked: inspector.page.host.studio.run("shader", {})
                }
                Divider {}
                        Section {
                            id: rendering
                            text: "Animation rendering"
                            onToggled: if (checked) scroll.revealTop = y
                        }
                Option {
                    visible: rendering.checked
                    Layout.fillWidth: true
                    text: "Show labels"
                    value: !!inspector.draft.labels
                    onClicked: inspector.page.edit({labels: !value})
                }
                Option {
                    visible: rendering.checked
                    Layout.fillWidth: true
                    text: "Show shortcut badges"
                    value: !!inspector.draft.badges
                    onClicked: inspector.page.edit({badges: !value})
                }
                Section {
                    id: previewOptions
                    objectName: "previewOptions"
                    text: "Preview settings"
                    onToggled: if (checked) scroll.revealTop = y
                }
                GridLayout {
                    visible: previewOptions.checked
                    Layout.fillWidth: true
                    columns: 2
                    FieldLabel { text: "Detail" }
                    Choice {
                        objectName: "previewDetail"
                        Layout.fillWidth: true
                        model: ["Auto", "Icons only", "Full detail", "Schematic"]
                        keys: ["auto", "icons", "full", "schematic"]
                        selection: inspector.page.detail
                        onChosen: key => inspector.page.detail = key
                    }
                    FieldLabel { text: "Quality" }
                    Choice {
                        objectName: "previewQuality"
                        Layout.fillWidth: true
                        model: ["Performance", "Balanced", "High"]
                        keys: ["performance", "balanced", "high"]
                        selection: inspector.page.quality
                        onChosen: key => inspector.page.quality = key
                    }
                    FieldLabel { text: "Background" }
                    Choice {
                        objectName: "previewBackground"
                        Layout.fillWidth: true
                        model: ["Midnight", "Neutral gray", "Grid", "Checkerboard", "Custom color"]
                        keys: ["midnight", "neutral", "grid", "checkerboard", "custom"]
                        selection: inspector.page.backdrop
                        onChosen: key => {
                            inspector.page.backdrop = key
                            if (key === "custom") scroll.revealTop = previewOptions.y
                        }
                    }
                    FieldLabel {
                        visible: inspector.page.backdrop === "custom"
                        text: "Hex color"
                    }
                    EditField {
                        objectName: "customPreviewColor"
                        visible: inspector.page.backdrop === "custom"
                        Layout.fillWidth: true
                        text: inspector.page.customColor.toString()
                        placeholderText: "#16334b"
                        validator: RegularExpressionValidator { regularExpression: /#[0-9a-fA-F]{6}/ }
                        onTextEdited: if (acceptableInput) inspector.page.customColor = text
                        onActiveFocusChanged: if (!activeFocus) text = inspector.page.customColor.toString()
                    }
                }
                Section {
                    id: files
                    objectName: "previewFiles"
                    text: "Import & export"
                    onToggled: if (checked) scroll.revealTop = y
                }
                ColumnLayout {
                    visible: files.checked
                    enabled: !inspector.page.desktopBusy
                    Layout.fillWidth: true
                    RowLayout {
                        ActionButton {
                            Layout.fillWidth: true
                            text: "Import preset"
                            onClicked: inspector.page.host.studio.run("importPreset", {})
                        }
                        ActionButton {
                            Layout.fillWidth: true
                            text: "Export preset"
                            onClicked: inspector.page.host.studio.run("exportPreset", {preset: inspector.draft})
                        }
                    }
                    RowLayout {
                        FieldLabel { text: "PNG quality" }
                        Choice {
                            objectName: "exportQuality"
                            Layout.fillWidth: true
                            model: ["Performance", "Balanced", "High", "Export (8 MP)"]
                            keys: ["performance", "balanced", "high", "export"]
                            selection: inspector.page.exportQuality
                            onChosen: key => inspector.page.exportQuality = key
                        }
                    }
                    ActionButton {
                        objectName: "exportPng"
                        Layout.fillWidth: true
                        text: "Export PNG"
                        enabled: inspector.page.hasScene
                        onClicked: {
                            inspector.page.playing = false
                            inspector.page.host.studio.run("export", inspector.page.payload(inspector.page.exportQuality))
                        }
                    }
                }
            }
        }
        Divider {}
        RowLayout {
            ActionButton {
                objectName: "curveEditor"
                Layout.fillWidth: true
                text: "Edit curves"
                onClicked: inspector.page.openEditor(false)
            }
            ActionButton {
                objectName: "advancedEditor"
                Layout.fillWidth: true
                text: "Advanced"
                onClicked: inspector.page.openEditor(true)
            }
        }
        RowLayout {
            enabled: !inspector.page.desktopBusy
            EditField {
                id: presetName
                objectName: "presetName"
                Layout.fillWidth: true
                placeholderText: "New preset name"
                maximumLength: 128
            }
            ActionButton {
                objectName: "savePreset"
                primary: true
                text: "Save as preset"
                enabled: !!presetName.text.trim()
                onClicked: {
                    const preset = Object.assign({}, inspector.draft, {
                        id: "custom-" + Date.now(), name: presetName.text.trim()
                    })
                    inspector.page.host.studio.run("savePreset", {preset: preset})
                }
            }
        }
    }
}
