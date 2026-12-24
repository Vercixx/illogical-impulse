pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.services
import qs.modules.common
import qs.modules.common.widgets

ContentSection {
    id: root
    icon: "keyboard"
    title: Translation.tr("Keyboard layouts")
    readonly property string script: Quickshell.shellPath("scripts/hyprland/keyboard.py")
    property var catalog: null
    property var current: null
    property string error: ""
    property bool loginPending: false
    readonly property string language: Translation.languageCode
    readonly property bool dirty: !!current && (editor.switchKey !== current.switchKey
        || JSON.stringify(editor.rows) !== JSON.stringify(current.rows))

    function run(action, args) {
        error = "";
        task.action = action;
        task.exec(["python3", "-B", script, action, JSON.stringify(args)]);
    }

    function read() {
        run("read", {language});
    }

    Component.onCompleted: read()
    onLanguageChanged: if (catalog && !task.running) run("catalog", {language})

    Process {
        id: task
        property string action
        onExited: {
            if (root.catalog && root.catalog.language !== root.language && !root.error)
                root.run("catalog", {language: root.language});
        }
        stdout: StdioCollector {
            onStreamFinished: {
                const result = text ? JSON.parse(text) : {error: "failed"};
                if (result.entries)
                    root.catalog = task.action === "read" ? result : Object.assign({}, root.catalog, result);
                if (result.current) {
                    root.current = result.current;
                    editor.load(result.current);
                }
                if (task.action !== "read" && (result.current || task.action === "sync"))
                    root.loginPending = !!result.error;
                switch (result.error) {
                case undefined: break;
                case "login": break;
                case "conflict":
                    root.error = result.detail ? Translation.tr("Shortcut already in use by %1").arg(result.detail)
                                               : Translation.tr("This shortcut is already in use.");
                    break;
                case "stale":
                    root.error = Translation.tr("Keyboard settings changed. Reload and try again.");
                    break;
                case "reload":
                    root.error = Translation.tr("Could not apply the layouts. Previous settings restored.");
                    break;
                case "rollback":
                    root.error = Translation.tr("Could not restore the previous keyboard settings.");
                    break;
                default:
                    root.error = Translation.tr("Could not verify the keyboard settings.");
                }
            }
        }
    }

    KeyboardEditor {
        id: editor
        visible: !!root.current
        enabled: !task.running
        script: root.script
        entries: root.catalog?.entries ?? []
        keyNames: root.catalog?.keys ?? ({})
        switchNames: root.catalog?.names ?? ({})
    }

    RowLayout {
        visible: !!root.current
        Layout.fillWidth: true
        ToolbarTextField {
            id: typing
            Layout.fillHeight: false
            Layout.fillWidth: true
            placeholderText: Translation.tr("Test your keyboard here")
        }
        RippleButtonWithIcon {
            materialIcon: "keyboard"
            mainText: HyprlandXkb.currentLayoutCode.toUpperCase()
            Accessible.name: HyprlandXkb.currentLayoutName
            enabled: HyprlandXkb.layoutCodes.length > 1
            onClicked: {
                HyprlandXkb.next();
                typing.forceActiveFocus();
            }
        }
    }

    StyledText {
        Layout.fillWidth: true
        visible: text.length > 0
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        color: root.error || root.loginPending ? Appearance.colors.colError : Appearance.colors.colSubtext
        text: root.error || (root.loginPending ? Translation.tr("Desktop settings saved. The login screen was not updated.")
              : root.catalog?.login && root.dirty ? Translation.tr("Apply also updates the login screen for all users. Authentication may be required.") : "")
    }

    RowLayout {
        Layout.fillWidth: true
        enabled: !task.running && !editor.busy
        RippleButtonWithIcon {
            visible: root.loginPending && !root.dirty
            materialIcon: "sync"
            mainText: Translation.tr("Retry login sync")
            onClicked: root.run("sync", {current: root.current})
        }
        Item { Layout.fillWidth: true }
        RippleButtonWithIcon {
            materialIcon: "refresh"
            mainText: root.error ? Translation.tr("Reload") : Translation.tr("Discard")
            enabled: root.dirty || !!root.error || !!editor.error
            onClicked: root.read()
        }
        RippleButtonWithIcon {
            materialIcon: "check"
            mainText: Translation.tr("Apply")
            enabled: root.dirty && editor.valid
            onClicked: root.run("apply", {previous: root.current, rows: editor.rows, switchKey: editor.switchKey})
        }
    }
}
