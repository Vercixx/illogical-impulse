import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import qs
import qs.services
import qs.modules.common
import qs.modules.common.widgets

PanelWindow {
    id: capture
    signal finished(string value, string error)
    implicitWidth: 420
    implicitHeight: 140
    color: "transparent"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    ShortcutInhibitor {
        id: inhibitor
        window: capture
        enabled: true
        onCancelled: capture.finished("", "")
    }
    Timer {
        interval: 3000
        running: !inhibitor.active
        onTriggered: capture.finished("", Translation.tr("Shortcut recording is unavailable."))
    }
    Rectangle {
        anchors.fill: parent
        radius: Appearance.rounding.normal
        color: Appearance.m3colors.m3surfaceContainerHigh
        border.color: Appearance.colors.colPrimary
        ColumnLayout {
            anchors.centerIn: parent
            spacing: 16
            StyledText {
                Layout.alignment: Qt.AlignHCenter
                text: inhibitor.active ? Translation.tr("Press shortcut…") : Translation.tr("Waiting…")
            }
            RippleButton {
                Layout.alignment: Qt.AlignHCenter
                buttonText: Translation.tr("Cancel")
                Accessible.name: buttonText
                horizontalPadding: 18
                colBackground: Appearance.colors.colLayer2
                focusPolicy: Qt.NoFocus
                onClicked: capture.finished("", "")
            }
        }
        property var heldKeys: []
        property int modifiers: 0
        property int code: 0

        function finish() {
            const mask = modifiers;
            const scan = code;
            const native = {
                "9:0": "grp:alt_shift_toggle", "5:0": "grp:ctrl_shift_toggle",
                "12:0": "grp:ctrl_alt_toggle", "0:66": "grp:caps_toggle", "1:66": "grp:shift_caps_toggle",
                "8:66": "grp:alt_caps_toggle", "8:65": "grp:alt_space_toggle", "4:65": "grp:ctrl_space_toggle",
                "64:65": "grp:win_space_toggle"
            }[mask + ":" + scan];
            if (native) {
                capture.finished(native, "");
            } else if (mask && scan >= 9 && scan <= 255) {
                const parts = [];
                if (mask & 4) parts.push("Ctrl");
                if (mask & 8) parts.push("Alt");
                if (mask & 64) parts.push("Super");
                if (mask & 1) parts.push("Shift");
                capture.finished(parts.join("+") + "+code:" + scan, "");
            } else {
                capture.finished("", Translation.tr("Use a modifier and a key, Alt+Shift or Caps Lock."));
            }
        }

        focus: true
        Keys.onShortcutOverride: event => event.accepted = true
        Keys.onPressed: event => {
            event.accepted = true;
            if (event.key === Qt.Key_Escape) return capture.finished("", "");
            if (event.isAutoRepeat || !inhibitor.active) return;
            const scan = event.nativeScanCode;
            const mod = ({37: 4, 105: 4, 64: 8, 108: 8, 133: 64, 134: 64, 50: 1, 62: 1})[scan];
            if (mod) modifiers |= mod;
            else code = code ? -1 : scan;
            heldKeys.push(scan);
        }
        Keys.onReleased: event => {
            event.accepted = true;
            if (event.isAutoRepeat || !heldKeys.includes(event.nativeScanCode)) return;
            heldKeys = heldKeys.filter(n => n !== event.nativeScanCode);
            if (!heldKeys.length) finish();
        }
    }
}
