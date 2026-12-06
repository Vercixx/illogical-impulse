pragma ComponentBehavior: Bound
import qs.services
import qs.modules.common
import qs.modules.common.widgets
import QtQuick
import QtQuick.Layouts

ColumnLayout {
    id: root

    spacing: 8
    readonly property var indexedTasks: Todo.list.map((task, index) => Object.assign({}, task, {originalIndex: index}))

    function addTask() {
        const description = taskInput.text.trim();
        if (description.length === 0)
            return;
        Todo.addTask(description);
        taskInput.clear();
    }

    RowLayout {
        Layout.fillWidth: true

        MaterialTextField {
            id: taskInput
            Layout.fillWidth: true
            placeholderText: Translation.tr("Add a task")
            Accessible.name: placeholderText
            onAccepted: root.addTask()
        }

        RippleButtonWithIcon {
            mainText: Translation.tr("Add")
            materialIcon: "add"
            enabled: taskInput.text.trim().length > 0
            onClicked: root.addTask()
        }
    }

    SecondaryTabBar {
        id: taskTabs
        SecondaryTabButton { buttonText: Translation.tr("Unfinished") }
        SecondaryTabButton { buttonText: Translation.tr("Done") }
    }

    TaskList {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredHeight: 210
        listBottomPadding: 0
        emptyPlaceholderIcon: "check_circle"
        emptyPlaceholderText: taskTabs.currentIndex === 0
            ? Translation.tr("No pending tasks") : Translation.tr("No completed tasks")
        taskList: root.indexedTasks.filter(task => Boolean(task.done) === (taskTabs.currentIndex === 1))
    }
}
