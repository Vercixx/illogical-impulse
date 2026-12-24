pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import qs.modules.common

Singleton {
    id: root

    property list<string> layoutCodes: []
    property string currentLayoutName: ""
    property string currentLayoutCode: ""

    function next() {
        if (layoutCodes.length > 1)
            Quickshell.execDetached(["hyprctl", "switchxkblayout", "all", "next"]);
    }

    function refresh() {
        if (devices.running) retry.restart();
        else devices.running = true;
    }

    Timer {
        id: retry
        property int failures: 0
        interval: failures ? 500 : 60
        onTriggered: root.refresh()
    }

    Process {
        id: devices
        running: true
        command: ["hyprctl", "-j", "devices"]
        stdout: StdioCollector {
            onStreamFinished: {
                const keyboard = text.trim().startsWith("{") && JSON.parse(text).keyboards?.find(k => k.main);
                if (!keyboard) {
                    if (++retry.failures <= 3) retry.restart();
                    return;
                }
                retry.failures = 0;
                const layouts = keyboard.layout.split(",");
                const index = keyboard.active_layout_index ?? 0;
                const variant = keyboard.variant.split(",")[index];
                const code = layouts[index] ?? "";
                root.layoutCodes = layouts;
                root.currentLayoutCode = variant ? code + ":" + variant : code;
                if (root.currentLayoutName && root.currentLayoutName !== keyboard.active_keymap)
                    Config.options.osk.layout = keyboard.active_keymap.split(" (")[0];
                root.currentLayoutName = keyboard.active_keymap;
            }
        }
    }

    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name === "activelayout" || event.name === "configreloaded") {
                retry.failures = 0;
                root.refresh();
            }
        }
    }
}
