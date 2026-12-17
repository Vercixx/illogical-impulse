pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Hyprland
import qs.modules.common
import qs.modules.common.widgets

DrawerCard {
    id: card
    required property var barWindow
    readonly property Item drawer: barWindow.activeDrawer
    open: drawer?.open ?? false
    readonly property bool pinned: drawer?.pinned ?? false
    readonly property Item testControls: body.item?.testControls ?? null
    readonly property bool hovered: cardHover.hovered || bridgeHover.hovered
    readonly property Item hoverBridge: open && drawer?.hoverEnabled ? bridge : null
    vertical: barWindow.vertical
    atEnd: barWindow.atEnd
    readonly property real pad: 10
    readonly property real gap: 6
    readonly property real margin: Appearance.sizes.elevationMargin
    onClosed: Qt.callLater(releaseDrawer)
    function releaseDrawer() {
        if (!open && progress === 0) barWindow.activeDrawer = null;
    }
    function measureTrigger() {
        const target = drawer?.hoverTarget;
        if (target)
            trigger = target.mapToItem(card.parent, 0, 0, target.width, target.height);
    }
    property rect trigger
    onPinnedChanged: if (pinned && drawer.hoverShown) settleOvershoot()
    onDrawerChanged: {
        measureTrigger();
        if (drawer && progress > 0) {
            revealBody.restart();
            settleOvershoot();
        }
        scroll.contentX = 0;
        scroll.contentY = 0;
    }
    FrameAnimation {
        running: card.drawer !== null
        onTriggered: card.measureTrigger()
    }
    component DrawerMove: PropertyAnimation {
        duration: Appearance.animation.elementResize.duration
        easing.type: Appearance.animation.elementResize.type
        easing.bezierCurve: Appearance.animation.elementResize.bezierCurve
    }

    origin: trigger
    Behavior on origin {
        enabled: card.progress > 0 && card.progress < 1
        DrawerMove {}
    }
    readonly property real availableDepth: barWindow.depth - inset - margin
    readonly property real bodyWidth: Math.min(body.implicitWidth + 2 * pad, vertical ? availableDepth : parent.width - 2 * margin)
    readonly property real bodyHeight: Math.min(body.implicitHeight + 2 * pad, vertical ? parent.height - 2 * margin : availableDepth)
    readonly property real inset: barWindow.thickness + gap
    function alignedStart(center, size, limit) {
        return Math.round(Math.max(margin, Math.min(center - size / 2, limit - size - margin)));
    }
    destination: {
        const w = Math.ceil(bodyWidth);
        const h = Math.ceil(bodyHeight);
        const x = vertical ? (atEnd ? parent.width - inset - w : inset) : alignedStart(trigger.x + trigger.width / 2, w, parent.width);
        const y = vertical ? alignedStart(trigger.y + trigger.height / 2, h, parent.height) : (atEnd ? parent.height - inset - h : inset);
        return Qt.rect(x, y, w, h);
    }
    Behavior on destination {
        enabled: card.progress > 0
        DrawerMove { id: resize }
    }
    resizing: resize.running
    overshootRoom: Math.max(0, barWindow.depth - inset - targetDepth)
    visible: drawer !== null && progress > 0

    HyprlandFocusGrab {
        active: card.open && card.drawer.grabFocus && card.pinned
        windows: [card.barWindow]
        onCleared: if (card.open && card.pinned) card.drawer.dismiss()
    }

    HoverHandler { id: cardHover; parent: card }
    property Item bridge: Item {
        id: bridge
        parent: card
        x: card.vertical ? (card.atEnd ? card.width : -width) : 0
        y: card.vertical ? 0 : (card.atEnd ? card.height : -height)
        width: card.vertical ? card.gap + card.overshoot : card.width
        height: card.vertical ? card.height : card.gap + card.overshoot
        HoverHandler { id: bridgeHover; enabled: card.drawer?.hoverEnabled ?? false }
    }
    Flickable {
        id: scroll
        width: Math.max(0, card.bodyWidth - 2 * card.pad)
        height: Math.max(0, card.bodyHeight - 2 * card.pad)
        x: Math.round((parent.width - width) / 2)
        y: card.pad
        scale: 0.9 + 0.1 * card.reveal
        contentWidth: body.implicitWidth
        contentHeight: body.implicitHeight
        interactive: contentWidth > width || contentHeight > height
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds
        Loader {
            id: body
            sourceComponent: card.drawer?.body ?? null
            NumberAnimation on opacity {
                id: revealBody
                running: false
                from: 0
                to: 1
                duration: 180
                easing.type: Easing.OutQuad
            }
        }
    }
}
