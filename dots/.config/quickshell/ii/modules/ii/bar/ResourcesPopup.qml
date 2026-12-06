pragma ComponentBehavior: Bound
import qs.modules.common
import qs.modules.common.functions
import qs.modules.common.widgets
import qs.services
import QtQuick
import QtQuick.Layouts
import Quickshell.Io

BarDrawer {
    id: root
    infoWhenPinned: false

    function percentage(value) {
        return value == null ? "—" : Math.round(value) + "%";
    }

    function bytes(value) {
        if (value == null)
            return "—";
        const units = ["B", "KiB", "MiB", "GiB", "TiB"];
        const scale = value > 0 ? Math.min(units.length - 1, Math.max(0, Math.floor(Math.log(value) / Math.log(1024)))) : 0;
        return (value / Math.pow(1024, scale)).toLocaleString(Qt.locale(), "f", scale > 0 ? 1 : 0) + " " + units[scale];
    }

    function pair(used, total) {
        return used == null || total == null ? "—" : bytes(used) + " / " + bytes(total);
    }

    function temperature(value) {
        return value == null ? "—" : Math.round(value) + " °C";
    }

    ColumnLayout {
        spacing: 4
        StyledPopupValueRow {
            Layout.fillWidth: true
            icon: "developer_board"
            label: "CPU"
            value: root.percentage(ResourceUsage.cpuUsage * 100)
        }
        StyledPopupValueRow {
            Layout.fillWidth: true
            icon: "memory"
            label: "RAM"
            value: root.percentage(ResourceUsage.memoryUsedPercentage * 100)
        }
        StyledPopupValueRow {
            Layout.fillWidth: true
            visible: ResourceUsage.swapUsed > 0
            icon: "swap_horiz"
            label: Translation.tr("Swap")
            value: root.percentage(ResourceUsage.swapUsedPercentage * 100)
        }
    }

    controls: Component {
        ColumnLayout {
            id: details

            width: 440
            spacing: 8
            readonly property bool collecting: root.open && root.pinned
            property var sample: null
            property bool failed: false
            property int generation: 0

            function refresh() {
                if (!collecting || sampler.running || tabs.currentIndex < 0)
                    return;
                sampler.generation = generation;
                sampler.command = ["timeout", "-k", "1s", "4s", "python3", Directories.scriptPath + "/resources/sample.py",
                    ["hardware", "processes", "io"][tabs.currentIndex]];
                sampler.running = true;
            }

            onCollectingChanged: generation++
            onSampleChanged: Qt.callLater(details.ensurePolished)

            Timer {
                interval: Math.max(500, Config.options.resources.updateInterval)
                running: details.collecting
                repeat: true
                triggeredOnStart: true
                onTriggered: details.refresh()
            }

            Process {
                id: sampler
                property int generation: -1
                stdout: StdioCollector { id: output }

                onExited: exitCode => {
                    if (!details.collecting)
                        return;
                    if (generation !== details.generation) {
                        Qt.callLater(details.refresh);
                        return;
                    }
                    if (exitCode === 0) {
                        try {
                            details.sample = JSON.parse(output.text);
                            details.failed = false;
                            return;
                        } catch (error) {
                            console.warn("[Resources] " + error.message);
                        }
                    }
                    details.failed = true;
                }
            }

            SecondaryTabBar {
                id: tabs
                onCurrentIndexChanged: {
                    details.generation++;
                    details.sample = null;
                    details.failed = false;
                    Qt.callLater(details.refresh);
                }

                SecondaryTabButton { buttonText: Translation.tr("Hardware") }
                SecondaryTabButton { buttonText: Translation.tr("Processes") }
                SecondaryTabButton { buttonText: Translation.tr("Network and storage") }
            }

            StyledText {
                Layout.fillWidth: true
                visible: details.failed || details.sample === null
                text: details.failed ? Translation.tr("Resource readings unavailable") : Translation.tr("Collecting readings…")
                color: Appearance.colors.colSubtext
                horizontalAlignment: Text.AlignHCenter
            }

            MetricSection {
                visible: tabs.currentIndex === 0 && details.sample !== null
                icon: "developer_board"
                title: "CPU"
                rows: [
                    {label: Translation.tr("Temperature"), value: root.temperature(details.sample?.processor?.temperature)},
                    {label: Translation.tr("Frequency"), value: details.sample?.processor?.frequency == null
                        ? "—" : (details.sample.processor.frequency / 1000).toLocaleString(Qt.locale(), "f", 2) + " GHz"}
                ]
            }

            Repeater {
                model: tabs.currentIndex === 0 ? (details.sample?.gpus ?? []) : []
                MetricSection {
                    required property var modelData
                    icon: "videogame_asset"
                    title: modelData.name
                    rows: [
                        {label: Translation.tr("GPU utilization"), value: root.percentage(modelData.usage)},
                        {label: Translation.tr("Temperature"), value: root.temperature(modelData.temperature)},
                        {label: Translation.tr("VRAM"), value: root.pair(modelData.used, modelData.total)}
                    ]
                }
            }

            MetricSection {
                visible: tabs.currentIndex === 0 && details.sample !== null && (details.sample.gpus ?? []).length === 0
                icon: "videogame_asset"
                title: "GPU"
                rows: [{label: Translation.tr("Sensor readings unavailable"), value: ""}]
            }

            MetricSection {
                visible: tabs.currentIndex === 0 && details.sample !== null
                icon: "hard_drive"
                title: Translation.tr("SSD temperature")
                rows: (details.sample?.ssds ?? []).map(drive => ({label: drive.name, value: root.temperature(drive.value)}))
            }

            MetricSection {
                visible: tabs.currentIndex === 0 && (details.sample?.fans?.length ?? 0) > 0
                icon: "mode_fan"
                title: Translation.tr("Fans")
                rows: (details.sample?.fans ?? []).map(fan => ({label: fan.name, value: fan.value + " RPM"}))
            }

            MetricSection {
                visible: tabs.currentIndex === 1 && details.sample !== null
                icon: "developer_board"
                title: Translation.tr("Top CPU processes")
                rows: (details.sample?.cpu ?? []).map(process => ({
                    label: process.name, value: process.value.toLocaleString(Qt.locale(), "f", 1) + "%"
                }))
            }

            MetricSection {
                visible: tabs.currentIndex === 1 && details.sample !== null
                icon: "memory"
                title: Translation.tr("Top memory processes")
                rows: (details.sample?.memory ?? []).map(process => ({label: process.name, value: root.bytes(process.value)}))
            }

            RippleButtonWithIcon {
                visible: tabs.currentIndex === 1
                Layout.alignment: Qt.AlignRight
                mainText: Translation.tr("Open system monitor")
                materialIcon: "open_in_new"
                onClicked: Session.launchTaskManager()
            }

            MetricSection {
                visible: tabs.currentIndex === 2 && details.sample !== null
                icon: "swap_vert"
                title: Translation.tr("Network")
                rows: (details.sample?.network ?? []).map(link => ({
                    label: link.name, value: "↓ " + root.bytes(link.in) + "/s   ↑ " + root.bytes(link.out) + "/s"
                }))
            }

            MetricSection {
                visible: tabs.currentIndex === 2 && details.sample !== null
                icon: "hard_drive"
                title: Translation.tr("Disk activity")
                rows: (details.sample?.disks ?? []).map(disk => ({
                    label: disk.name, value: Translation.tr("Read %1/s · Write %2/s").arg(root.bytes(disk.in)).arg(root.bytes(disk.out))
                }))
            }

            MetricSection {
                visible: tabs.currentIndex === 2 && details.sample !== null
                icon: "storage"
                title: Translation.tr("Storage")
                rows: (details.sample?.mounts ?? []).map(mount => ({
                    label: mount.name, value: root.pair(mount.used, mount.total) + " · " + root.percentage(mount.used / mount.total * 100)
                }))
            }
        }
    }

    component MetricSection: ColumnLayout {
        id: section
        required property string title
        required property string icon
        required property var rows
        Layout.fillWidth: true
        spacing: 4

        StyledPopupHeaderRow {
            icon: section.icon
            label: section.title
        }

        Repeater {
            model: section.rows.length ? section.rows : [{label: Translation.tr("No readings available"), value: ""}]
            RowLayout {
                id: row
                required property var modelData
                Layout.fillWidth: true
                Layout.leftMargin: 8
                spacing: 8

                StyledText {
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    textFormat: Text.PlainText
                    text: row.modelData.label
                    color: Appearance.colors.colSubtext
                }

                StyledText {
                    text: row.modelData.value
                    visible: text.length > 0
                }
            }
        }
    }
}
