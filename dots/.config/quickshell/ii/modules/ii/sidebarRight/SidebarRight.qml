import qs
import qs.modules.common
import qs.modules.ii
import QtQuick
import Quickshell.Io
import Quickshell
import Quickshell.Wayland
import Quickshell.Hyprland

Scope {
    SidebarDrawer {
        id: panelWindow
        readonly property int maximumDrawerHeight: Math.round((screen?.height ?? 720) * 0.75)
        opened: GlobalStates.sidebarRightOpen
        atEnd: true
        drawerWidth: Math.min(Appearance.sizes.sidebarWidth * 2, screen?.width ?? Infinity) - gap - shadowMargin
        drawerHeight: Math.min(maximumDrawerHeight, Math.max(360, sidebarContentLoader.implicitHeight))
        implicitHeight: maximumDrawerHeight + gap + shadowMargin
        WlrLayershell.namespace: "quickshell:sidebarRight"
        onDismissed: GlobalStates.sidebarRightOpen = false

        Loader {
            id: sidebarContentLoader
            parent: panelWindow.contentParent
            active: panelWindow.visible || Config.options.sidebar.keepRightSidebarLoaded
            anchors.fill: parent
            focus: panelWindow.opened
            sourceComponent: SidebarRightContent {}
        }
    }

    IpcHandler {
        target: "sidebarRight"

        function toggle(): void {
            GlobalStates.sidebarRightOpen = !GlobalStates.sidebarRightOpen;
        }

        function close(): void {
            GlobalStates.sidebarRightOpen = false;
        }

        function open(): void {
            GlobalStates.sidebarRightOpen = true;
        }
    }

    GlobalShortcut {
        name: "sidebarRightToggle"
        description: "Toggles right sidebar on press"

        onPressed: {
            GlobalStates.sidebarRightOpen = !GlobalStates.sidebarRightOpen;
        }
    }
    GlobalShortcut {
        name: "sidebarRightOpen"
        description: "Opens right sidebar on press"

        onPressed: {
            GlobalStates.sidebarRightOpen = true;
        }
    }
    GlobalShortcut {
        name: "sidebarRightClose"
        description: "Closes right sidebar on press"

        onPressed: {
            GlobalStates.sidebarRightOpen = false;
        }
    }
}
