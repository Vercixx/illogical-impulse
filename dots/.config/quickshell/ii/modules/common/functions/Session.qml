pragma Singleton
import Quickshell
import Quickshell.Io
import qs
import qs.services
import qs.modules.common

Singleton {
    id: root

    property string windowsBootEntryId: ""
    readonly property bool windowsBootEntryAvailable: windowsBootEntryId !== ""
    readonly property string windowsBootHelper: "/usr/local/libexec/ii-windows-boot"
    property bool windowsBootWithoutPassword: false

    function changePassword() {
        Quickshell.execDetached(["bash", "-c", `${Config.options.apps.changePassword}`]);
    }

    function lock(revealed = true) {
        if (Config.options.lock.useHyprlock) {
            Quickshell.execDetached(["bash", "-c", "pidof hyprlock || hyprlock"]);
            return;
        }
        GlobalStates.screenLockRevealed = revealed;
        GlobalStates.screenLocked = true;
    }

    function suspend() {
        Quickshell.execDetached(["bash", "-c", "systemctl suspend || loginctl suspend"]);
    }

    function logout() {
        const script = FileUtils.trimFileProtocol(Directories.config) + "/hypr/hyprland/scripts/power_fade.py";
        Quickshell.execDetached(["python3", script, "logout", "pkill", "-i", "Hyprland"]);
    }

    function launchTaskManager() {
        Quickshell.execDetached(["bash", "-c", `${Config.options.apps.taskManager}`]);
    }

    function hibernate() {
        Quickshell.execDetached(["bash", "-c", `systemctl hibernate || loginctl hibernate`]);
    }

    function poweroff() {
        Quickshell.execDetached(["bash", "-c", `systemctl poweroff || loginctl poweroff`]);
    }

    function reboot() {
        Quickshell.execDetached(["bash", "-c", `reboot || loginctl reboot`]);
    }

    function rebootToFirmware() {
        Quickshell.execDetached(["bash", "-c", `systemctl reboot --firmware-setup || loginctl reboot --firmware-setup`]);
    }

    function refreshWindowsBootEntry() {
        windowsBootEntryProc.running = true;
        windowsBootAccessProc.running = true;
    }

    function rebootToWindows() {
        if (!windowsBootEntryAvailable) return;
        setWindowsBootEntryProc.running = true;
    }

    Process {
        id: windowsBootEntryProc
        running: true // also check at shell reload
        command: ["bash", "-c", "command -v efibootmgr >/dev/null 2>&1 && efibootmgr 2>/dev/null"]
        stdout: StdioCollector {
            onStreamFinished: {
                const enabledEntry = text.match(/^Boot([0-9A-Fa-f]{4})\*[ \t]+Windows Boot Manager(?:\t|$)/mi);
                const disabledEntry = text.match(/^Boot([0-9A-Fa-f]{4})[ \t]+Windows Boot Manager(?:\t|$)/mi);
                root.windowsBootEntryId = enabledEntry ? enabledEntry[1] : (disabledEntry ? disabledEntry[1] : "");
            }
        }
    }

    Process {
        id: windowsBootAccessProc
        running: true
        command: ["sh", "-c", 'test -x "$1" && pkcheck --action-id org.illogical-impulse.windows-boot --process "$$"', "sh", root.windowsBootHelper]
        onExited: (exitCode, exitStatus) => {
            root.windowsBootWithoutPassword = exitStatus === 0 && exitCode === 0;
        }
    }

    Process {
        id: setWindowsBootEntryProc
        command: root.windowsBootWithoutPassword ? ["pkexec", root.windowsBootHelper, root.windowsBootEntryId]
                                                : ["pkexec", "efibootmgr", "--bootnext", root.windowsBootEntryId]
        onExited: (exitCode, exitStatus) => {
            if (exitStatus !== 0 || exitCode !== 0) return;
            root.reboot();
        }
    }
}
