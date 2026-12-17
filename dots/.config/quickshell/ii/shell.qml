//@ pragma UseQApplication
//@ pragma AppId illogical-impulse
//@ pragma Env QS_NO_RELOAD_POPUP=1
//@ pragma Env QT_QUICK_CONTROLS_STYLE=Basic
//@ pragma Env QT_QUICK_FLICKABLE_WHEEL_DECELERATION=10000

// Remove two slashes below and adjust the value to change the UI scale
////@ pragma Env QT_SCALE_FACTOR=1

import "modules/common"
import "modules/onboarding"
import "services"
import "panelFamilies"

import QtQuick
import QtQuick.Window
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland

ShellRoot {
    id: root

    LazyLoader {
        active: TestProbe.enabled
        component: Scope {
            IpcHandler {
                target: "testProbe"
                function snapshot(): string { return TestProbe.snapshot(); }
            }
            Connections {
                target: Hyprland
                function onRawEvent(event) {
                    if (event.name === "custom" && event.data.startsWith("ii-test:"))
                        TestProbe.ipcMarkers = TestProbe.ipcMarkers.slice(-31).concat(event.data);
                }
            }
        }
    }

    // Stuff for every panel family
    ReloadPopup {}
    OnboardingOverlay {}

    Component.onCompleted: {
        MaterialThemeLoader.reapplyTheme()
        Hyprsunset.load()
        Onboarding.load()
        ConflictKiller.load()
        Cliphist.refresh()
        Wallpapers.load()
        Updates.load()
        DebugLog.load()
        TimerService.refreshCountdown()
    }


    // Panel families
    property list<string> families: ["ii", "waffle", "classic"]
    property string requestedFamily: Config.ready ? Config.options.panelFamily : ""
    property string loadedFamily: ""
    onRequestedFamilyChanged: {
        loadedFamily = ""
        Qt.callLater(() => loadedFamily = requestedFamily)
    }
    function cyclePanelFamily() {
        const currentIndex = families.indexOf(Config.options.panelFamily)
        const nextIndex = (currentIndex + 1) % families.length
        Config.options.panelFamily = families[nextIndex]
    }

    component PanelFamilyLoader: LazyLoader {
        required property string identifier
        property bool extraCondition: true
        active: loadedFamily === identifier && extraCondition
    }
    
    PanelFamilyLoader {
        identifier: "ii"
        component: IllogicalImpulseFamily {}
    }

    PanelFamilyLoader {
        identifier: "waffle"
        component: WaffleFamily {}
    }

    // The ii panels; BarOptions.taskbar turns the bar into a taskbar and the overview into a start menu
    PanelFamilyLoader {
        identifier: "classic"
        component: IllogicalImpulseFamily {}
    }


    // Shortcuts
    IpcHandler {
        target: "panelFamily"

        function cycle(): void {
            root.cyclePanelFamily()
        }
    }

    GlobalShortcut {
        name: "panelFamilyCycle"
        description: "Cycles panel family"

        onPressed: root.cyclePanelFamily()
    }
}

