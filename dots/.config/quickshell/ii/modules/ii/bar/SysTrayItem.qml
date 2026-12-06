pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Services.SystemTray
import Quickshell.Widgets
import Qt5Compat.GraphicalEffects
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.common.functions

MouseArea {
    id: root
    required property SystemTrayItem item
    property var openOverflowMenu: null

    hoverEnabled: true
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    implicitWidth: 20
    implicitHeight: 20
    onPressed: (event) => {
        switch (event.button) {
        case Qt.LeftButton:
            item.activate();
            break;
        case Qt.RightButton:
            if (item.hasMenu) {
                if (root.openOverflowMenu)
                    root.openOverflowMenu(item);
                else if (menuDrawer.hosted)
                    menuDrawer.toggle();
                else
                    lockMenu.active = !lockMenu.active;
            }
            break;
        }
        event.accepted = true;
    }
    onEntered: {
        tooltip.text = TrayService.getTooltipForItem(root.item);
    }

    BarDrawer {
        id: menuDrawer
        hoverTarget: root
        pressTarget: null
        hoverEnabled: false
        acceptsKeyboard: true
        infoWhenPinned: false
        controls: SysTrayMenu {
            trayItemMenuHandle: root.item.menu
            trayItemId: root.item.id
            onDismissed: menuDrawer.dismiss()
        }
    }

    Loader {
        id: lockMenu
        active: false
        sourceComponent: PopupWindow {
            id: popup
            visible: true
            color: "transparent"
            implicitWidth: menu.implicitWidth + 20
            implicitHeight: menu.implicitHeight + 20
            anchor {
                window: root.QsWindow.window
                item: root
                gravity: Edges.Top
                edges: Edges.Top
            }
            HyprlandFocusGrab {
                active: true
                windows: [root.QsWindow.window, popup]
                onCleared: lockMenu.active = false
            }
            Rectangle {
                anchors.fill: parent
                radius: Appearance.rounding.normal
                color: Appearance.m3colors.m3surfaceContainer
                SysTrayMenu {
                    id: menu
                    anchors.centerIn: parent
                    trayItemMenuHandle: root.item.menu
                    trayItemId: root.item.id
                    onDismissed: lockMenu.active = false
                }
            }
        }
    }

    IconImage {
        id: trayIcon
        visible: !Config.options.tray.monochromeIcons
        source: root.item.icon
        anchors.centerIn: parent
        width: parent.width
        height: parent.height
    }

    Loader {
        active: Config.options.tray.monochromeIcons
        anchors.fill: trayIcon
        sourceComponent: Item {
            Desaturate {
                id: desaturatedIcon
                visible: false // There's already color overlay
                anchors.fill: parent
                source: trayIcon
                desaturation: 0.8 // 1.0 means fully grayscale
            }
            ColorOverlay {
                anchors.fill: desaturatedIcon
                source: desaturatedIcon
                color: ColorUtils.transparentize(Appearance.colors.colOnLayer0, 0.9)
            }
        }
    }

    PopupToolTip {
        id: tooltip
        extraVisibleCondition: root.containsMouse && !menuDrawer.pinned && !lockMenu.active
        alternativeVisibleCondition: extraVisibleCondition
        anchorEdges: (!BarOptions.bottom && !BarOptions.vertical) ? Edges.Bottom : Edges.Top
    }

}
