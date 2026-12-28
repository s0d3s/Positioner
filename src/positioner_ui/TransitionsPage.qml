import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "controls"
import "theme"

Item {
    id: tab
    objectName: "transitionsPage"
    required property var host
    readonly property var info: host.info
    readonly property var preview: host.studio.previewState || ({})
    readonly property string layoutId: host.layout?.id || ""
    readonly property string activePreset: info.settings.preset
    readonly property bool showing: host.visible && host.page === 1
    readonly property bool compact: width < 910 || height < 440
    readonly property bool hasScene: !!layoutId || mode === "showcase"
    readonly property string previewTitle: (mode === "showcase" ? "Showcase demo" : host.layout?.name || "Preview")
        + "   ·   " + (draft.name || "")
    readonly property int revision: preview.revision || 0
    readonly property bool desktopBusy: info.busy
    readonly property string shader: info.shader || ""
    readonly property int durationMs: Math.round((preview.duration || (draft.ms || 0) / 1000) * 1000)
    readonly property real dpr: Screen.devicePixelRatio
    property var draft: ({})
    property string mode: "fit"
    property string monitor: ""
    property string pattern: "slide"
    property string quality: "balanced"
    property string exportQuality: "export"
    property string detail: "auto"
    property string backdrop: "midnight"
    property color customColor: "#16334b"
    property real fraction: 0.5
    property bool expanded: false
    property bool reverse: false
    property bool playing: false

    function select(key) {
        const item = info.presets.find(p => p.id === key) || info.presets[0]
        if (!item) return
        playing = false
        draft = Object.assign({}, item)
        inspector.copyName = item.name + " copy"
        requestFrame()
    }
    function edit(values) {
        draft = Object.assign({}, draft, values)
        requestFrame()
    }
    function payload(quality) {
        return {
            id: layoutId, preset: draft, fraction, quality, mode, pattern, detail,
            monitor: mode === "desktop" ? monitor : "", zoom: viewport.zoom,
            width: Math.round(viewport.width), height: Math.round(viewport.height), dpr
        }
    }
    function render() {
        pendingFrame.stop()
        if (showing && hasScene && draft.id && !desktopBusy && !resizeDelay.running
                && viewport.width > 0 && viewport.height > 0)
            host.studio.run("preview", payload(quality))
    }
    function requestFrame() {
        // Throttle rather than debounce continuous scrubs and parameter edits.
        if (showing && !pendingFrame.running) pendingFrame.start()
    }
    function seek(position) {
        playing = false
        fraction = Math.max(0, Math.min(1, position))
        requestFrame()
    }
    function togglePlayback() {
        if (!hasScene || desktopBusy) return
        if (!playing) {
            if (reverse && fraction <= 0) fraction = 1
            if (!reverse && fraction >= 1) fraction = 0
            playback.last = Date.now()
        }
        playing = !playing
        render()
        viewport.forceActiveFocus()
    }
    function toggleExpanded() {
        expanded = !expanded
        viewport.forceActiveFocus()
    }
    function openInspector() { drawer.open() }
    function openEditor(advanced) {
        playing = false
        editor.show(advanced)
    }

    onShowingChanged: {
        playing = false
        if (showing) {
            select(host.layout?.override || activePreset)
            Qt.callLater(() => { if (showing) viewport.forceActiveFocus() })
        } else {
            expanded = false
            editor.close()
            drawer.close()
            pendingFrame.stop()
            resizeDelay.stop()
            host.studio.run("closePreview", {})
        }
    }
    onCompactChanged: if (!compact) drawer.close()
    onLayoutIdChanged: if (showing) {
        viewport.reset()
        select(host.layout?.override || activePreset)
    }
    onActivePresetChanged: if (showing && activePreset !== draft.id) select(activePreset)
    onModeChanged: { playing = false; viewport.reset(); requestFrame() }
    onMonitorChanged: { viewport.reset(); requestFrame() }
    onPatternChanged: { viewport.reset(); requestFrame() }
    onRevisionChanged: {
        if (monitor && !info.monitors.some(m => m.id === monitor)) monitor = ""
        requestFrame()
    }
    onQualityChanged: requestFrame()
    onDetailChanged: requestFrame()
    onShaderChanged: requestFrame()
    onDprChanged: if (showing) resizeDelay.restart()
    onDesktopBusyChanged: {
        if (desktopBusy) playing = false
        else requestFrame()
    }
    Timer { id: pendingFrame; interval: 32; onTriggered: tab.render() }
    Timer { id: resizeDelay; interval: 110; onTriggered: tab.render() }
    Timer {
        id: playback
        property real last
        running: tab.playing && tab.showing
        repeat: true
        interval: 33
        onTriggered: {
            const now = Date.now()
            const elapsed = Math.max(0, now - last)
            last = now
            if (tab.preview.preparing && !tab.preview.url) return
            const delta = elapsed / Math.max(1, tab.durationMs)
            tab.fraction = tab.reverse ? Math.max(0, tab.fraction - delta) : Math.min(1, tab.fraction + delta)
            if (tab.reverse ? tab.fraction <= 0 : tab.fraction >= 1) tab.playing = false
            tab.render()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: tab.compact ? 8 : 12
        PresetGallery {
            visible: !tab.expanded
            Layout.fillWidth: true
            compact: tab.compact
            enabled: !tab.desktopBusy
            presets: tab.info.presets
            selection: tab.draft.id || ""
            waves: tab.host.settings.show_waves
            onChosen: key => {
                tab.select(key)
                tab.host.studio.run("settings", {preset: key})
                viewport.forceActiveFocus()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            Card {
                Layout.fillHeight: true
                Layout.fillWidth: true
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 1
                    spacing: 0
                    RowLayout {
                        visible: !tab.expanded
                        Layout.fillWidth: true
                        Layout.margins: 7
                        spacing: 5
                        Choice {
                            objectName: "previewMode"
                            Accessible.name: "Preview mode"
                            Layout.preferredWidth: 152
                            keys: ["fit", "desktop", "showcase"]
                            model: ["Fit content", "Full desktop", "Effect showcase"]
                            selection: tab.mode
                            onChosen: key => { tab.mode = key; viewport.forceActiveFocus() }
                        }
                        Choice {
                            objectName: "previewMonitor"
                            Accessible.name: "Preview display"
                            visible: tab.mode === "desktop"
                            Layout.preferredWidth: 146
                            model: ["All displays"].concat(tab.info.monitors.map(m => m.id))
                            keys: [""].concat(tab.info.monitors.map(m => m.id))
                            selection: tab.monitor
                            onChosen: key => { tab.monitor = key; viewport.forceActiveFocus() }
                        }
                        Choice {
                            objectName: "showcasePattern"
                            Accessible.name: "Demonstration pattern"
                            visible: tab.mode === "showcase"
                            Layout.preferredWidth: 160
                            keys: ["slide", "circle", "gather", "cross", "wave", "spiral"]
                            model: ["Left to right", "Grid to circle", "Gather / scatter", "Crossing paths", "Wave", "Spiral"]
                            selection: tab.pattern
                            onChosen: key => { tab.pattern = key; viewport.forceActiveFocus() }
                        }
                        Caption {
                            Layout.fillWidth: true
                            Layout.leftMargin: 5
                            font.pixelSize: 12
                            color: tab.mode === "showcase" ? Theme.warning : Theme.muted
                            text: tab.mode === "showcase" ? "Demo"
                                  : tab.hasScene && tab.preview.url ? tab.preview.count + " icons" : ""
                        }
                        ActionButton {
                            objectName: "zoomOut"
                            quiet: true
                            text: "−"
                            textSize: 20
                            hint: "Zoom out"
                            enabled: viewport.zoom > 1
                            onClicked: viewport.zoomBy(0.8)
                        }
                        ActionButton {
                            objectName: "resetZoom"
                            Layout.preferredWidth: 54
                            text: Math.round(100 * viewport.zoom) + "%"
                            hint: "Reset view (Ctrl+0)"
                            onClicked: viewport.reset()
                        }
                        ActionButton {
                            objectName: "zoomIn"
                            quiet: true
                            text: "+"
                            textSize: 18
                            hint: "Zoom in"
                            enabled: viewport.zoom < viewport.maxZoom
                            onClicked: viewport.zoomBy(1.25)
                        }
                        ActionButton {
                            objectName: "expandPreview"
                            text: "Expand"
                            hint: "Expand preview (F)"
                            onClicked: tab.toggleExpanded()
                        }
                    }
                    TransitionViewport {
                        id: viewport
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        page: tab
                        onWidthChanged: if (tab.showing) resizeDelay.restart()
                        onHeightChanged: if (tab.showing) resizeDelay.restart()
                        onZoomChanged: if (tab.detail === "auto") tab.requestFrame()
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.margins: 8
                        spacing: 8
                        ActionButton {
                            objectName: "playPreview"
                            primary: true
                            enabled: tab.hasScene && !tab.desktopBusy
                            hint: (tab.playing ? "Pause" : "Play") + " (Space)"
                            asset: Qt.resolvedUrl(tab.playing ? "assets/pause.svg" : "assets/play.svg")
                            onClicked: tab.togglePlayback()
                        }
                        ActionButton {
                            objectName: "reversePreview"
                            text: "Reverse"
                            selected: tab.reverse
                            onClicked: { tab.reverse = !tab.reverse; viewport.forceActiveFocus() }
                        }
                        GlowSlider {
                            objectName: "previewTimeline"
                            Accessible.name: "Preview position"
                            Layout.fillWidth: true
                            enabled: tab.hasScene
                            value: tab.fraction
                            onMoved: tab.seek(value)
                            onPressedChanged: {
                                tab.playing = false
                                if (!pressed) {
                                    tab.render()
                                    viewport.forceActiveFocus()
                                }
                            }
                        }
                        Caption {
                            Layout.preferredWidth: 105
                            horizontalAlignment: Text.AlignHCenter
                            font.pixelSize: 13
                            text: (tab.fraction * tab.durationMs / 1000).toFixed(2) + " / "
                                + (tab.durationMs / 1000).toFixed(2) + " s"
                        }
                        Caption {
                            visible: tab.hasScene && tab.detail === "auto" && !!tab.preview.url
                                && ["icons", "schematic"].includes(tab.preview.detail)
                            text: tab.preview.detail === "icons" ? "Auto · Icons only" : "Auto · Schematic"
                            color: Theme.accent
                            font.pixelSize: 12
                        }
                        ActionButton {
                            objectName: "exitExpanded"
                            visible: tab.expanded
                            text: "Exit expanded"
                            hint: "Exit expanded preview (Esc)"
                            onClicked: tab.toggleExpanded()
                        }
                    }
                }
            }
            Item {
                id: dock
                visible: !tab.compact && !tab.expanded
                Layout.preferredWidth: 296
                Layout.fillHeight: true
                TransitionInspector {
                    id: inspector
                    page: tab
                    parent: tab.compact ? drawer.contentItem : dock
                    anchors.fill: parent
                    onDismissed: drawer.close()
                }
            }
        }
    }
    Drawer {
        id: drawer
        edge: Qt.RightEdge
        interactive: visible
        width: 312
        height: tab.host.height
        padding: 0
        background: Rectangle { color: Theme.window }
    }
    TransitionEditor {
        id: editor
        page: tab
    }
}
