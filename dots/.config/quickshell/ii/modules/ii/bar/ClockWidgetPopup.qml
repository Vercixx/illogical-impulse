pragma ComponentBehavior: Bound
import qs.modules.common
import qs.modules.common.widgets
import qs.modules.ii.sidebarRight
import qs.services
import QtQuick
import QtQuick.Layouts

BarDrawer {
    id: root

    readonly property date today: DateTime.clock.date
    readonly property int unfinishedCount: Todo.list.filter(task => !task.done).length
    readonly property int completedToday: {
        const start = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
        const end = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1).getTime();
        return Todo.list.filter(task => task.done && task.completedAt >= start && task.completedAt < end).length;
    }
    readonly property int weekNumber: {
        const thursday = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()));
        thursday.setUTCDate(thursday.getUTCDate() + 3 - (thursday.getUTCDay() + 6) % 7);
        const yearStart = Date.UTC(thursday.getUTCFullYear(), 0, 1);
        return Math.floor((thursday.getTime() - yearStart) / 604800000) + 1;
    }

    acceptsKeyboard: true
    infoWhenPinned: false

    ColumnLayout {
        spacing: 4

        StyledText {
            Layout.alignment: Qt.AlignHCenter
            text: DateTime.time
            font.family: Appearance.font.family.numbers
            font.pixelSize: 36
        }

        StyledText {
            Layout.alignment: Qt.AlignHCenter
            text: DateTime.longDate
            font.pixelSize: Appearance.font.pixelSize.large
        }

        StyledText {
            Layout.alignment: Qt.AlignHCenter
            color: Appearance.colors.colSubtext
            text: Translation.tr("Week %1").arg(root.weekNumber)
        }

        StyledPopupValueRow {
            Layout.fillWidth: true
            icon: "checklist"
            label: Translation.tr("Unfinished tasks")
            value: String(root.unfinishedCount)
        }

        StyledPopupValueRow {
            Layout.fillWidth: true
            icon: "today"
            label: Translation.tr("Today")
            value: Translation.tr("%1 completed · %2 remaining").arg(root.completedToday).arg(root.unfinishedCount)
        }
    }

    controls: ClockTools {
        width: 420
    }
}
