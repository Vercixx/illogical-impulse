import QtQuick
import qs.modules.common

Rectangle {
    id: root
    property color baseColor: "transparent"
    property real startRadius: Appearance.rounding.small
    property real endRadius: Appearance.rounding.small
    property real inset: 4

    readonly property bool vertical: BarOptions.vertical

    anchors {
        fill: parent
        topMargin: root.vertical ? 0 : root.inset
        bottomMargin: root.vertical ? 0 : root.inset
        leftMargin: root.vertical ? root.inset : 0
        rightMargin: root.vertical ? root.inset : 0
    }
    color: baseColor
    topLeftRadius: startRadius
    topRightRadius: vertical ? startRadius : endRadius
    bottomLeftRadius: vertical ? endRadius : startRadius
    bottomRightRadius: endRadius

    Behavior on color {
        animation: Appearance.animation.elementMoveFast.colorAnimation.createObject(this)
    }
    Behavior on topLeftRadius {
        animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
    }
    Behavior on topRightRadius {
        animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
    }
    Behavior on bottomLeftRadius {
        animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
    }
    Behavior on bottomRightRadius {
        animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
    }
}
