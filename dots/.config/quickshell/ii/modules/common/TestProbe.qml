pragma Singleton
import QtQuick
import Quickshell

Singleton {
    readonly property bool enabled: Quickshell.env("II_TEST_PROBE") === "1"
    property var drawers: []
    property var wallpapers: []
    property var identities: new WeakMap()
    property int nextIdentity: 0
    property var ipcMarkers: []

    function identity(object): int {
        if (!object)
            return 0;
        if (!identities.has(object))
            identities.set(object, ++nextIdentity);
        return identities.get(object);
    }

    function snapshot(): string {
        return JSON.stringify({
            family: Config.options.panelFamily,
            configReady: Config.ready,
            stateDirectory: Directories.state,
            ipcMarkers,
            drawers: drawers.filter(drawer => drawer?.barWindow?.drawerCard && drawer.hoverTarget).map(drawer => {
                const bar = drawer.barWindow;
                const target = drawer.hoverTarget;
                const trigger = target.mapToItem(null, 0, 0, target.width, target.height);
                const card = bar.drawerCard;
                const active = bar.activeDrawer === drawer;
                return {
                    id: identity(drawer), screen: bar.screen.name, vertical: bar.vertical, atEnd: bar.atEnd,
                    trigger: [trigger.x, trigger.y, trigger.width, trigger.height], controls: drawer.controls !== null,
                    active, pinned: drawer.pinned, progress: active ? card.progress : 0,
                    overshoot: active ? card.overshoot : 0, card: identity(card),
                    rect: [card.x, card.y, card.width, card.height],
                    destination: [card.destination.x, card.destination.y, card.destination.width, card.destination.height],
                    control: active ? identity(card.testControls) : 0
                };
            }),
            wallpapers: wallpapers.filter(item => item).map(item => ({
                source: item.currentImage?.source.toString() ?? "",
                incoming: item.incomingImage?.source.toString() ?? "",
                progress: item.progress, duration: item.duration, effect: item.activeEffect,
                direction: item.activeDirection, software: item.testSoftware,
                shader: item.testShaderActive, zoom: item.testZoom
            }))
        });
    }
}
