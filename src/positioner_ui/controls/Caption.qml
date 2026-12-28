import QtQuick
import "../theme"

Text {
    property bool heading: false
    property bool muted: false
    property bool overline: false
    color: muted || overline ? Theme.muted : Theme.text
    font.family: Theme.font
    font.pixelSize: heading ? 19 : overline ? 11 : 14
    font.weight: heading || overline ? Font.DemiBold : Font.Normal
    font.letterSpacing: overline ? 1.2 : 0
    font.capitalization: overline ? Font.AllUppercase : Font.MixedCase
    textFormat: Text.PlainText
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
}
