pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets

ColumnLayout {
    id: root

    required property string script
    required property var entries
    required property var keyNames
    property var switchNames: ({})
    property bool mock: false
    property var rows: []
    property string switchKey: ""
    property var options: []
    property string error: ""
    readonly property bool busy: validate.running || record.toggled
    readonly property bool valid: !busy && rows.length > 0 && !error
    readonly property string shortcutLabel: labelFor(switchKey)
    property var replacedFirst: null

    spacing: 6
    Layout.fillWidth: true

    function load(current) {
        rows = current.rows;
        switchKey = current.switchKey;
        options = current.options ?? [];
        error = "";
    }

    function labelFor(key) {
        if (!key) return Translation.tr("Disabled");
        if (key.startsWith("grp:"))
            return key.split(",").map(k => switchNames[k] ?? k).join(", ");
        return key.replace(/code:(\d+)/, (match, code) => keyNames[code] ?? match);
    }

    function check() {
        error = "";
        validate.exec(["python3", "-B", script, "check", JSON.stringify({rows, switchKey, options, mock})]);
    }

    function setShortcut(value) {
        switchKey = value;
        check();
    }

    function move(from, to) {
        const next = rows.slice();
        next.splice(to, 0, next.splice(from, 1)[0]);
        rows = next;
        check();
    }

    function remove(index) {
        rows = rows.filter((item, i) => i !== index);
        if (rows.length === 1) switchKey = "";
        check();
    }

    function pick(code) {
        const next = rows.slice();
        const adding = picker.row === next.length;
        next[picker.row] = code;
        rows = next;
        if (adding && next.length === 2 && !switchKey) switchKey = "grp:alt_shift_toggle";
        if (!adding && !picker.row && next.length === 1 && replacedFirst) replacedFirst(code);
        else check();
    }

    Process {
        id: validate
        stdout: StdioCollector {
            onStreamFinished: {
                const result = text ? JSON.parse(text) : null;
                if (result?.error === "conflict")
                    root.error = result.detail ? Translation.tr("Shortcut already in use by %1").arg(result.detail)
                                               : Translation.tr("This shortcut is already in use.");
                else if (!result || result.error)
                    root.error = Translation.tr("Could not verify the keyboard settings.");
            }
        }
    }

    component Action: RippleButton {
        id: action
        required property string label
        Layout.preferredHeight: 36
        horizontalPadding: 12
        Accessible.name: label
        colBackground: Appearance.colors.colLayer1
        contentItem: StyledText {
            text: action.label
            textFormat: Text.PlainText
            elide: Text.ElideRight
            color: action.toggled ? Appearance.colors.colOnPrimary : Appearance.colors.colOnLayer1
            horizontalAlignment: Text.AlignHCenter
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        enabled: !root.busy
        spacing: 4

        Repeater {
            model: root.rows
            RowLayout {
                id: row
                required property int index
                required property string modelData
                readonly property string name: root.entries.find(item => item.path === modelData)?.label ?? modelData
                spacing: 4
                Action {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    label: row.name + "   ▾"
                    Accessible.name: row.name
                    onClicked: picker.show(row.index)
                }
                Action {
                    label: row.index ? Translation.tr("Make default") : Translation.tr("Default")
                    toggled: !row.index
                    onClicked: if (row.index) root.move(row.index, 0)
                }
                IconToolbarButton {
                    text: "arrow_upward"
                    Accessible.name: Translation.tr("Move up")
                    enabled: row.index > 0
                    onClicked: root.move(row.index, row.index - 1)
                }
                IconToolbarButton {
                    text: "arrow_downward"
                    Accessible.name: Translation.tr("Move down")
                    enabled: row.index < root.rows.length - 1
                    onClicked: root.move(row.index, row.index + 1)
                }
                IconToolbarButton {
                    text: "delete"
                    Accessible.name: Translation.tr("Remove layout")
                    enabled: root.rows.length > 1
                    onClicked: root.remove(row.index)
                }
            }
        }

        Action {
            Layout.fillWidth: true
            visible: root.rows.length < 4
            label: "+  " + Translation.tr("Add layout")
            onClicked: picker.show(root.rows.length)
        }
    }

    RowLayout {
        visible: root.rows.length > 1
        StyledText {
            text: Translation.tr("Switch layouts")
        }
        Action {
            id: record
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            enabled: !validate.running
            label: root.shortcutLabel + "   ✎"
            Accessible.name: Translation.tr("Record shortcut") + " " + label
            onClicked: toggled = true

            Loader {
                active: record.toggled
                source: "LayoutShortcutRecorder.qml"
                onLoaded: {
                    item.screen = Quickshell.screens.find(s => s.name === record.Window.window.screen.name) ?? null;
                    item.finished.connect((value, error) => {
                        record.toggled = false;
                        if (value) root.setShortcut(value);
                        if (error) root.error = error;
                    });
                }
                onStatusChanged: if (status === Loader.Error) {
                    root.error = Translation.tr("Shortcut recording is unavailable.");
                    record.toggled = false;
                }
            }
        }
        Action {
            label: Translation.tr("Reset")
            enabled: !root.busy
            onClicked: root.setShortcut("grp:alt_shift_toggle")
        }
        Action {
            label: Translation.tr("Disable")
            enabled: !root.busy
            onClicked: root.setShortcut("")
        }
    }

    StyledText {
        Layout.fillWidth: true
        visible: text.length > 0
        text: root.error
        textFormat: Text.PlainText
        color: Appearance.colors.colError
        wrapMode: Text.Wrap
    }

    Popup {
        id: picker
        property int row
        function show(index) {
            row = index;
            search.clear();
            open();
        }

        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(540, parent.width - 48)
        height: parent.height - 72
        modal: true
        focus: true
        padding: 16
        onOpened: search.forceActiveFocus()
        background: Rectangle {
            radius: Appearance.rounding.normal
            color: Appearance.m3colors.m3background
        }

        contentItem: ColumnLayout {
            spacing: 8
            RowLayout {
                Layout.fillHeight: false
                ToolbarTextField {
                    id: search
                    Layout.fillWidth: true
                    Layout.fillHeight: false
                    placeholderText: Translation.tr("Search layouts and variants")
                    Keys.onDownPressed: list.incrementCurrentIndex()
                    Keys.onUpPressed: list.decrementCurrentIndex()
                    onAccepted: if (list.currentItem) list.currentItem.click()
                }
                IconToolbarButton {
                    text: "close"
                    Accessible.name: Translation.tr("Close")
                    onClicked: picker.close()
                }
            }
            ListView {
                id: list
                Layout.fillWidth: true
                Layout.fillHeight: true
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                spacing: 3
                model: {
                    const query = search.text.trim().toLowerCase();
                    return root.entries.filter(item => !root.rows.includes(item.path) && item.search.toLowerCase().includes(query));
                }
                onModelChanged: currentIndex = 0
                delegate: Action {
                    required property var modelData
                    width: ListView.view.width
                    height: 40
                    label: modelData.label + "   ·   " + modelData.path
                    toggled: ListView.isCurrentItem
                    onClicked: {
                        picker.close();
                        root.pick(modelData.path);
                    }
                }
                StyledText {
                    visible: !list.count
                    anchors.centerIn: parent
                    text: Translation.tr("No results")
                }
                ScrollBar.vertical: ScrollBar {}
            }
        }
    }
}
