pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import qs.modules.common

Item {
    id: root
    Component.onCompleted: if (TestProbe.enabled) TestProbe.drawers.push(root)
    Component.onDestruction: if (TestProbe.enabled) TestProbe.drawers = TestProbe.drawers.filter(drawer => drawer !== root)
    visible: false

    required property Item hoverTarget
    property Item pressTarget: host
    default property Item contentItem
    property Component controls: null
    property bool infoWhenPinned: true
    property bool hoverEnabled: !Config.options.bar.tooltips.clickToShow
    property bool grabFocus: true
    property bool acceptsKeyboard: false
    property bool forceOpen: false
    property bool pinned: false
    signal dismissed

    readonly property var barWindow: root.QsWindow?.window
    readonly property var host: {
        for (let p = root.parent; p; p = p.parent) {
            if (p.host !== undefined)
                return p.host;
        }
        return null;
    }
    readonly property bool hosted: !!barWindow?.drawerCard && hoverTarget !== null
    readonly property Item cardItem: barWindow?.activeDrawer === root ? barWindow.drawerCard : null

    property bool hoverShown: false
    property bool hoverSuppressed: false
    readonly property bool pointerInside: (hoverTarget?.containsMouse ?? false) || (cardItem?.hovered ?? false)
    readonly property bool shown: hosted && (forceOpen || pinned || hoverShown)
    readonly property bool open: shown && barWindow.activeDrawer === root
    property bool showControls: false
    property real pressScale: !cardItem && (hoverTarget?.down ?? hoverTarget?.pressed) ? 1.08 : 1
    Behavior on pressScale { NumberAnimation { duration: 85; easing.type: Easing.OutQuad } }
    Binding {
        target: root.pressTarget
        property: "scale"
        value: root.pressScale
        when: root.pressTarget !== null
    }

    function toggle() {
        if (pinned) {
            hoverSuppressed = pointerInside;
            dismiss();
        } else {
            pinned = true;
        }
    }

    function dismiss() {
        hoverShown = false;
        pinned = false;
        dismissed();
    }

    onPointerInsideChanged: {
        if (!pointerInside) {
            closeDelay.restart();
        } else {
            closeDelay.stop();
            if (hoverEnabled && !hoverSuppressed)
                hoverShown = true;
        }
    }
    onPinnedChanged: if (pinned) showControls = true
    onShownChanged: if (shown) {
        showControls = pinned;
        barWindow.activeDrawer = root;
    }
    Connections {
        target: root.barWindow ?? null
        ignoreUnknownSignals: true
        function onActiveDrawerChanged() {
            if (root.shown && root.barWindow.activeDrawer !== root)
                root.dismiss();
        }
    }
    Timer {
        id: closeDelay
        interval: 200
        onTriggered: {
            root.hoverSuppressed = false;
            root.hoverShown = false;
        }
    }
    readonly property Component body: Component {
        Item {
            id: bodyItem
            readonly property Item testControls: controlsSlot.item
            readonly property bool showInfo: root.infoWhenPinned || !root.showControls
            implicitWidth: Math.max(showInfo ? infoSlot.width : 0, controlsSlot.active ? controlsSlot.width : 0)
            implicitHeight: controlsSlot.active ? controlsSlot.y + controlsSlot.height : infoSlot.height

            Item {
                id: infoSlot
                visible: bodyItem.showInfo
                x: Math.round((bodyItem.width - width) / 2)
                implicitWidth: root.contentItem?.implicitWidth ?? 0
                implicitHeight: root.contentItem?.implicitHeight ?? 0
                Component.onCompleted: if (root.contentItem) root.contentItem.parent = infoSlot
                Component.onDestruction: if (root.contentItem?.parent === infoSlot) root.contentItem.parent = root
            }
            Loader {
                id: controlsSlot
                x: Math.round((bodyItem.width - width) / 2)
                y: bodyItem.showInfo ? infoSlot.height + (infoSlot.height > 0 && item ? 8 : 0) : 0
                active: root.showControls && root.controls !== null
                visible: active
                sourceComponent: root.controls
            }
        }
    }
}
