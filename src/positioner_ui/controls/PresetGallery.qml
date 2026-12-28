pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../theme"

RowLayout {
    id: root
    required property var presets
    required property string selection
    required property bool compact
    required property bool waves
    signal chosen(string key)
    spacing: Theme.gap
    Caption { visible: root.compact; text: "Preset"; muted: true }
    Choice {
        objectName: "presetDropdown"
        visible: root.compact
        Layout.fillWidth: true
        model: root.presets.map(p => p.name)
        keys: root.presets.map(p => p.id)
        selection: root.selection
        onChosen: key => root.chosen(key)
    }
    ActionButton {
        visible: !root.compact && root.presets.length * 134 > root.width
        enabled: !gallery.atXBeginning
        text: "‹"
        textSize: 20
        hint: "Previous presets"
        onClicked: gallery.flick(970, 0)
    }
    ListView {
        id: gallery
        objectName: "presetGallery"
        visible: !root.compact
        Layout.fillWidth: true
        Layout.preferredHeight: 68
        orientation: ListView.Horizontal
        spacing: Theme.gap
        readonly property int visibleCount: Math.max(1, Math.min(count, Math.floor((width + spacing) / 134)))
        snapMode: ListView.SnapToItem
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        model: root.presets
        currentIndex: root.presets.findIndex(p => p.id === root.selection)
        delegate: AbstractButton {
            id: preset
            required property int index
            required property var modelData
            width: (gallery.width + gallery.spacing) / gallery.visibleCount - gallery.spacing
            height: gallery.height
            text: modelData.name
            onClicked: root.chosen(modelData.id)
            ToolTip.visible: hovered && nameLabel.truncated
            ToolTip.text: text
            background: LayoutArtwork {
                radius: 9
                accent: Theme.colors[preset.index % Theme.colors.length]
                waves: root.waves && preset.modelData.ms > 0
                highlighted: preset.hovered || preset.visualFocus || preset.modelData.id === root.selection
            }
            contentItem: Caption {
                id: nameLabel
                leftPadding: 8
                rightPadding: 8
                bottomPadding: 5
                text: preset.text
                font.pixelSize: 13
                font.weight: Font.DemiBold
                verticalAlignment: Text.AlignBottom
                style: Text.Outline
                styleColor: Theme.window
            }
        }
    }
    ActionButton {
        visible: !root.compact && root.presets.length * 134 > root.width
        enabled: !gallery.atXEnd
        text: "›"
        textSize: 20
        hint: "Next presets"
        onClicked: gallery.flick(-970, 0)
    }
}
