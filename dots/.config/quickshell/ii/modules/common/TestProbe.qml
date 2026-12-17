pragma Singleton
import QtQuick
import Quickshell
import qs
import qs.services

Singleton {
    readonly property bool enabled: Quickshell.env("II_TEST_PROBE") === "1"
    property var drawers: []
    property var wallpapers: []
    property int brightnessMonitors: 0
    property var identities: []
    property int nextIdentity: 0
    property var ipcMarkers: []
    property string sessionFocus: ""

    function identity(object): int {
        if (!object)
            return 0;
        for (const entry of identities) {
            if (entry.object === object)
                return entry.id;
        }
        const id = ++nextIdentity;
        identities.push({ object, id });
        return id;
    }

    function snapshot(): string {
        return JSON.stringify({
            family: Config.options.panelFamily,
            windowOrder: HyprlandData.windowList.slice().sort((a, b) => a.focusHistoryID - b.focusHistoryID).map(w => w.address),
            clipboardMode: LauncherSearch.query.startsWith(Config.options.search.prefix.clipboard),
            configReady: Config.ready,
            stateDirectory: Directories.state,
            ipcMarkers,
            sessionFocus,
            brightnessMonitors,
            wallpaperVibrancy: Appearance.wallpaperVibrancy,
            drawers: drawers.filter(drawer => drawer?.barWindow?.drawerCard && drawer.hoverTarget).map(drawer => {
                const bar = drawer.barWindow;
                const target = drawer.hoverTarget;
                const trigger = target.mapToItem(null, 0, 0, target.width, target.height);
                const card = bar.drawerCard;
                const active = bar.activeDrawer === drawer;
                return {
                    id: identity(drawer), screen: bar.screen.name, vertical: bar.vertical, atEnd: bar.atEnd,
                    media: GlobalStates.mediaDrawers.includes(drawer),
                    trigger: [trigger.x, trigger.y, trigger.width, trigger.height], controls: drawer.controls !== null,
                    active, visible: card.visible, pinned: drawer.pinned, resizing: card.resizing, progress: active ? card.progress : 0,
                    overshoot: active ? card.overshoot : 0, card: identity(card),
                    rect: [card.x, card.y, card.width, card.height],
                    center: active ? card.mapToItem(null, card.width / 2, card.height / 2) : null,
                    destination: [card.destination.x, card.destination.y, card.destination.width, card.destination.height],
                    control: active ? identity(card.testControls) : 0
                };
            }),
            wallpapers: wallpapers.filter(item => item).map(item => ({
                source: item.currentImage?.source.toString() ?? "",
                incoming: item.incomingImage?.source.toString() ?? "",
                progress: item.progress, duration: item.duration, effect: item.activeEffect,
                direction: item.activeDirection, software: item.testSoftware,
                opengl: item.testOpenGL, shader: item.testShaderActive, zoom: item.testZoom
            }))
        });
    }
}
