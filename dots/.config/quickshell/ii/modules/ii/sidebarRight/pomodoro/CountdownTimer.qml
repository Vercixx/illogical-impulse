pragma ComponentBehavior: Bound
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import QtQuick
import QtQuick.Layouts

Item {
    id: root
    readonly property int duration: hours.value * 3600 + minutes.value * 60 + seconds.value

    ColumnLayout {
        anchors.centerIn: parent
        spacing: 12

        StyledText {
            Layout.alignment: Qt.AlignHCenter
            text: {
                const remaining = TimerService.countdownRunning ? TimerService.countdownSecondsLeft : root.duration;
                return [Math.floor(remaining / 3600), Math.floor(remaining / 60) % 60, remaining % 60]
                    .map(value => String(value).padStart(2, "0")).join(":");
            }
            font.family: Appearance.font.family.numbers
            font.pixelSize: 40
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            enabled: !TimerService.countdownRunning
            spacing: 8

            DurationField { id: hours; label: Translation.tr("Hours"); to: 23 }
            DurationField { id: minutes; label: Translation.tr("Minutes"); to: 59; value: 5 }
            DurationField { id: seconds; label: Translation.tr("Seconds"); to: 59 }
        }

        RippleButtonWithIcon {
            Layout.alignment: Qt.AlignHCenter
            mainText: TimerService.countdownRunning ? Translation.tr("Cancel") : Translation.tr("Start")
            materialIcon: TimerService.countdownRunning ? "close" : "play_arrow"
            enabled: TimerService.countdownReady && (TimerService.countdownRunning || root.duration > 0)
            onClicked: {
                if (TimerService.countdownRunning)
                    TimerService.cancelCountdown();
                else
                    TimerService.startCountdown(root.duration);
            }
        }
    }

    component DurationField: ColumnLayout {
        id: field
        required property string label
        property alias value: spinBox.value
        property alias to: spinBox.to

        StyledText {
            Layout.alignment: Qt.AlignHCenter
            text: field.label
            color: Appearance.colors.colSubtext
        }

        StyledSpinBox {
            id: spinBox
            Accessible.name: field.label
        }
    }
}
