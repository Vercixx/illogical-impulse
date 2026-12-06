pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.services
import qs.modules.common
import qs.modules.common.widgets

PanelWindow {
    id: root
    required property bool opened
    required property bool atEnd
    required property real drawerWidth
    required property real drawerHeight
    readonly property real gap: Appearance.sizes.hyprlandGapsOut
    readonly property real shadowMargin: Appearance.sizes.elevationMargin
    readonly property alias contentParent: drawerContent
    readonly property bool readyForFocusGrab: backingWindowVisible && card.enabled && height > 0
    signal dismissed

    visible: opened || card.progress > 0
    implicitWidth: drawerWidth + gap + shadowMargin
    exclusiveZone: 0
    WlrLayershell.keyboardFocus: opened ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    color: "transparent"
    anchors {
        top: true
        left: !root.atEnd
        right: root.atEnd
    }

    mask: Region {
        item: root.opened ? card : null
        radius: card.radius
    }

    onReadyForFocusGrabChanged: {
        if (readyForFocusGrab)
            GlobalFocusGrab.addDismissable(root);
        else
            GlobalFocusGrab.removeDismissable(root);
    }
    Component.onDestruction: GlobalFocusGrab.removeDismissable(root)

    Connections {
        target: GlobalFocusGrab
        function onDismissed() {
            if (root.opened) root.dismissed();
        }
    }

    DrawerCard {
        id: card
        open: root.opened
        vertical: true
        atEnd: root.atEnd
        origin: Qt.rect(atEnd ? root.width - root.gap - 24 : root.gap, root.gap, 24, 24)
        destination: Qt.rect(atEnd ? root.width - root.gap - root.drawerWidth : root.gap,
            root.gap, root.drawerWidth, root.drawerHeight)
        Behavior on destination {
            enabled: card.progress > 0
            PropertyAnimation {
                id: resize
                duration: Appearance.animation.elementResize.duration
                easing.type: Appearance.animation.elementResize.type
                easing.bezierCurve: Appearance.animation.elementResize.bezierCurve
            }
        }
        resizing: resize.running
        overshootRoom: root.shadowMargin

        FocusScope {
            id: drawerContent
            x: card.atEnd ? parent.width - width : 0
            width: card.destination.width
            height: card.destination.height
            focus: root.opened
            Keys.onEscapePressed: root.dismissed()
        }
    }
}
