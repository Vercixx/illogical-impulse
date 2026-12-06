pragma ComponentBehavior: Bound
import qs.services
import qs.modules.common.widgets
import qs.modules.ii.sidebarRight.calendar
import qs.modules.ii.sidebarRight.pomodoro
import qs.modules.ii.sidebarRight.todo
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    spacing: 8

    SecondaryTabBar {
        id: tabs

        SecondaryTabButton { buttonText: Translation.tr("Calendar") }
        SecondaryTabButton { buttonText: Translation.tr("Tasks") }
        SecondaryTabButton { buttonText: Translation.tr("Timer") }
    }

    Loader {
        Layout.fillWidth: true
        sourceComponent: [calendar, tasks, timers][tabs.currentIndex] ?? null
    }

    Component { id: calendar; CalendarWidget {} }
    Component { id: tasks; TodoWidget {} }
    Component { id: timers; PomodoroWidget { implicitHeight: 330 } }
}
