import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.SystemTray
import qs.services
import qs.modules.common
import qs.modules.common.widgets

Item {
    id: root
    property var host: null
    readonly property bool available: (host?.shortenLevel ?? 0) === 0 && (pinnedItems.length > 0 || (showOverflowMenu && unpinnedItems.length > 0))
    implicitWidth: gridLayout.implicitWidth
    implicitHeight: gridLayout.implicitHeight
    property bool vertical: host ? BarOptions.vertical : false
    property bool invertSide: host ? BarOptions.bottom : false
    property bool showSeparator: false
    property bool showOverflowMenu: true
    property SystemTrayItem overflowMenuItem: null

    property list<var> pinnedItems: TrayService.pinnedItems
    property list<var> unpinnedItems: TrayService.unpinnedItems
    onUnpinnedItemsChanged: {
        if (unpinnedItems.length === 0 && overflowDrawer?.pinned)
            overflowDrawer.dismiss();
        if (!unpinnedItems.includes(overflowMenuItem))
            root.overflowMenuItem = null;
    }

    GridLayout {
        id: gridLayout
        columns: root.vertical ? 1 : -1
        anchors.fill: parent
        rowSpacing: 8
        columnSpacing: 15

        RippleButton {
            id: trayOverflowButton
            visible: root.showOverflowMenu && root.unpinnedItems.length > 0
            toggled: overflowDrawer.pinned
            property bool containsMouse: hovered

            downAction: () => overflowDrawer.toggle()

            Layout.fillHeight: !root.vertical
            Layout.fillWidth: root.vertical
            background.implicitWidth: 24
            background.implicitHeight: 24
            background.anchors.centerIn: this
            colBackgroundToggled: Appearance.colors.colSecondaryContainer
            colBackgroundToggledHover: Appearance.colors.colSecondaryContainerHover
            colRippleToggled: Appearance.colors.colSecondaryContainerActive

            contentItem: MaterialSymbol {
                anchors.centerIn: parent
                iconSize: Appearance.font.pixelSize.larger
                text: "expand_more"
                horizontalAlignment: Text.AlignHCenter
                color: overflowDrawer.pinned ? Appearance.colors.colOnSecondaryContainer : (root.host?.colForeground ?? Appearance.colors.colOnLayer2)
                rotation: (overflowDrawer.pinned ? 180 : 0) - (90 * root.vertical) + (180 * root.invertSide)
                Behavior on rotation {
                    animation: Appearance.animation.elementMoveFast.numberAnimation.createObject(this)
                }
            }

            BarDrawer {
                id: overflowDrawer
                hoverTarget: trayOverflowButton
                pressTarget: trayOverflowButton
                hoverEnabled: false
                acceptsKeyboard: true
                infoWhenPinned: false
                onCardItemChanged: if (!cardItem) root.overflowMenuItem = null

                controls: FocusScope {
                    implicitWidth: overflowPage.implicitWidth
                    implicitHeight: overflowPage.implicitHeight
                    Component.onCompleted: forceActiveFocus()
                    Keys.onEscapePressed: overflowDrawer.dismiss()

                    Loader {
                        id: overflowPage
                        sourceComponent: root.overflowMenuItem ? overflowMenu : overflowGrid
                    }

                    Component {
                        id: overflowGrid
                        GridLayout {
                            columns: Math.max(1, Math.ceil(Math.sqrt(root.unpinnedItems.length)))
                            columnSpacing: 10
                            rowSpacing: 10

                            Repeater {
                                model: root.unpinnedItems
                                delegate: SysTrayItem {
                                    required property SystemTrayItem modelData
                                    item: modelData
                                    Layout.fillHeight: !root.vertical
                                    Layout.fillWidth: root.vertical
                                    openOverflowMenu: item => root.overflowMenuItem = item
                                }
                            }
                        }
                    }

                    Component {
                        id: overflowMenu
                        SysTrayMenu {
                            trayItemMenuHandle: root.overflowMenuItem?.menu ?? null
                            trayItemId: root.overflowMenuItem?.id ?? ""
                            backAction: () => root.overflowMenuItem = null
                            onDismissed: overflowDrawer.dismiss()
                        }
                    }
                }
            }
        }

        Repeater {
            model: ScriptModel {
                values: root.pinnedItems
            }

            delegate: SysTrayItem {
                required property SystemTrayItem modelData
                item: modelData
                Layout.fillHeight: !root.vertical
                Layout.fillWidth: root.vertical
            }
        }

        StyledText {
            Layout.alignment: Qt.AlignVCenter | Qt.AlignHCenter
            font.pixelSize: Appearance.font.pixelSize.larger
            color: Appearance.colors.colSubtext
            text: "•"
            visible: root.showSeparator && SystemTray.items.values.length > 0
        }
    }
}
