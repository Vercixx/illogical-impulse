// Run with qs -p bar_drawer_reopen.qml beside shell.qml in an isolated Wayland session.
import QtQuick
import Quickshell
import qs.modules.common
import qs.modules.ii.bar

PanelWindow {
    id: win
    implicitWidth: 480
    implicitHeight: 360
    property alias drawerCard: card
    property bool vertical: false
    property bool atEnd: false
    property Item activeDrawer: null
    property int thickness: 32
    property int depth: height
    property Item control: null
    property Item originalControl: null
    property real peakY: 0
    property real peakX: 0
    property real previousX: 0
    property real previousHeight: 0
    property real previousOvershoot: -1
    property var openingInterrupt: null
    property real resizeReference: 0
    Behavior on resizeReference {
        animation: Appearance.animation.elementResize.numberAnimation.createObject(this)
    }

    function check(condition, message) {
        if (!condition) {
            console.error(message);
            Qt.exit(1);
        }
        return condition;
    }

    FrameAnimation {
        running: win.openingInterrupt !== null || win.previousOvershoot >= 0
        onTriggered: {
            if (win.openingInterrupt && card.progress >= 0.4 && card.overshoot > 0) {
                win.previousOvershoot = card.overshoot;
                win.openingInterrupt();
                win.openingInterrupt = null;
                win.check(Math.abs(card.overshoot - win.previousOvershoot) <= 0.01, "Interrupting an opening jumped");
            } else if (win.previousOvershoot >= 0) {
                win.check(card.overshoot <= win.previousOvershoot + 0.01, "Interrupted overshoot grew");
                win.previousOvershoot = card.overshoot;
            }
        }
    }

    Item {
        anchors.fill: parent
        BarDrawerCard { id: card; barWindow: win }
    }
    MouseArea {
        id: button
        width: 64
        height: 32
        onClicked: drawer.toggle()
        BarDrawer {
            id: drawer
            hoverTarget: button
            hoverEnabled: false
            grabFocus: false
            controls: Component {
                Rectangle {
                    implicitWidth: 160
                    implicitHeight: 80
                    Component.onCompleted: win.control = this
                }
            }
        }
    }
    MouseArea {
        id: otherButton
        x: 350
        width: 64
        height: 32
        BarDrawer {
            id: other
            hoverTarget: otherButton
            grabFocus: false
            Rectangle { implicitWidth: 80; implicitHeight: 36 }
            controls: Component { Rectangle { implicitWidth: 140; implicitHeight: 160 } }
        }
    }

    FrameAnimation {
        running: card.open
        onTriggered: {
            win.peakY = Math.max(win.peakY, card.y);
            if (card.drawer !== other)
                return;
            win.peakX = Math.max(win.peakX, card.x);
            if (other.pinned) {
                win.check(card.height >= win.previousHeight - 0.01, "Pinned controls shrank during expansion");
                win.previousHeight = card.height;
            }
        }
    }

    SequentialAnimation {
        running: true
        PauseAnimation { duration: 50 }
        ScriptAction { script: drawer.toggle() }
        PauseAnimation { duration: 600 }
        ScriptAction { script: {
            win.check(card.y === win.thickness + card.gap && win.peakY >= card.y + 7 && win.peakY <= card.y + 9.01,
                `Unexpected drawer opening: peak=${win.peakY}, y=${card.y}, depth=${card.targetDepth}, progress=${card.progress}`);
            win.originalControl = win.control;
            drawer.toggle();
        } }
        PauseAnimation { duration: 100 }
        ScriptAction { script: {
            win.check(win.control && !drawer.open && card.progress > 0 && card.progress < 1,
                "Closing must retain the controls until the card collapses");
            const y = card.y;
            drawer.toggle();
            win.check(Math.abs(card.y - y) <= 0.01, "Reopening jumped from the current position");
        } }
        PauseAnimation { duration: 600 }
        ScriptAction { script: {
            win.check(drawer.open && card.progress === 1 && win.control && win.control === win.originalControl,
                "Reopening must reuse the controls");
            win.previousX = card.x;
            win.resizeReference = 1;
            other.hoverShown = true;
            win.check(other.cardItem === card && !drawer.cardItem && Math.abs(card.x - win.previousX) <= 0.01 && card.progress === 1,
                "Handoff must reuse the open card without jumping");
        } }
        PauseAnimation { duration: 100 }
        ScriptAction { script: {
            const targetX = otherButton.x + (otherButton.width - other.contentItem.implicitWidth) / 2 - card.pad;
            const fraction = (card.x - win.previousX) / (targetX - win.previousX);
            win.check(Math.abs(fraction - win.resizeReference) <= 0.03, "Handoff must follow the configured easing");
            win.previousX = card.x;
            const y = card.y;
            drawer.toggle();
            win.check(drawer.cardItem === card && !other.cardItem && Math.abs(card.x - win.previousX) <= 0.01 && Math.abs(card.y - y) <= 0.01,
                "Reversing a handoff jumped from the current position");
        } }
        PauseAnimation { duration: 60 }
        ScriptAction { script: {
            win.peakY = card.y;
            win.peakX = card.x;
            other.hoverShown = true;
        } }
        PauseAnimation { duration: 400 }
        ScriptAction { script: {
            win.check(card.y === win.thickness + card.gap && win.peakY <= card.y + 0.01 && win.peakX <= card.x + 0.01,
                "Handoff must reach its destination without overshooting");
            win.peakY = card.y;
            win.previousHeight = card.height;
            win.resizeReference = 0;
            other.toggle();
        } }
        PauseAnimation { duration: 100 }
        ScriptAction { script: {
            const previewHeight = other.contentItem.implicitHeight + 2 * card.pad;
            const fraction = (card.height - previewHeight) / (224 - previewHeight);
            win.check(Math.abs(fraction - (1 - win.resizeReference)) <= 0.03, "Pinning must follow the configured easing");
        } }
        PauseAnimation { duration: 300 }
        ScriptAction { script: {
            win.check(card.y === win.thickness + card.gap && win.peakY <= card.y + 0.01 && card.height === 224 && other.pinned,
                "Pinning must expand the controls without overshooting");
            other.dismiss();
        } }
        PauseAnimation { duration: 500 }
        ScriptAction { script: {
            other.hoverShown = true;
            win.openingInterrupt = () => {
                win.previousHeight = card.height;
                other.toggle();
            };
        } }
        PauseAnimation { duration: 1000 }
        ScriptAction { script: {
            win.check(win.openingInterrupt === null && card.overshoot === 0 && other.pinned,
                "Pinning during opening must settle the overshoot");
            win.previousOvershoot = -1;
            other.dismiss();
        } }
        PauseAnimation { duration: 100 }
        ScriptAction { script: {
            win.check(!other.open && card.progress > 0 && card.testControls, "Expected a closing drawer with controls");
            other.hoverShown = true;
        } }
        PauseAnimation { duration: 600 }
        ScriptAction { script: {
            win.check(other.open && !card.testControls && card.width === other.contentItem.implicitWidth + 2 * card.pad
                && card.height === other.contentItem.implicitHeight + 2 * card.pad,
                "Reopening on hover must size the drawer to the preview alone");
            other.dismiss();
        } }
        PauseAnimation { duration: 500 }
        ScriptAction { script: {
            drawer.hoverShown = true;
            win.openingInterrupt = () => { other.hoverShown = true; };
        } }
        PauseAnimation { duration: 1000 }
        ScriptAction { script: {
            win.check(win.openingInterrupt === null && card.overshoot === 0 && other.open,
                "Handoff during opening must settle the overshoot");
            win.previousOvershoot = -1;
            other.dismiss();
        } }
        PauseAnimation { duration: 500 }
        ScriptAction { script: {
            if (win.check(!win.activeDrawer && !card.visible && !win.control, "Closing must release the drawer and its controls"))
                Qt.quit();
        } }
    }
}
