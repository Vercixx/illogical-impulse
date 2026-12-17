import json
import math
from pathlib import Path
import random
import re
import stat
import struct
import subprocess
import time
from urllib.parse import unquote, urlsplit
import zlib


PRIMARY = "II-1"
SECONDARY = "II-2"
FIXTURE_LEFT = (36, 106, 131)
FIXTURE_RIGHT = (204, 87, 45)
ARTIFACTS = Path("/artifacts")
CONFIG_FILE = Path("/home/test/.config/illogical-impulse/config.json")
SUPER, ALT, SHIFT, CTRL, ESC = 125, 56, 42, 29, 1
LETTER = {"a": 30, "b": 48, "c": 46, "e": 18, "f": 33, "i": 23, "j": 36,
          "n": 49, "p": 25, "r": 19, "s": 31, "t": 20, "u": 22, "x": 45}


def onboarding(session):
    session.layer("onboarding")
    session.ipc("onboarding", "finish")
    session.layer("onboarding", False)
    state = Path(unquote(urlsplit(session.snapshot()["stateDirectory"]).path))
    session.wait(lambda: (state / "user/first_run.txt").is_file(), "onboarding completion marker")
    session.restart_shell()
    session.layer("onboarding", False)
    session.verify_input()


def panels(session):
    cases = (
        ("ii", "sidebarLeft", "sidebarRight", "overview"),
        ("waffle", "actionCenter", "wNotificationCenter", "wStartMenu"),
        ("classic", "sidebarLeft", "sidebarRight", "overview"),
    )
    for family, left, right, search in cases:
        session.wait(lambda: session.snapshot()["family"] == family, f"{family} panel family")
        session.layer("bar")
        for target, layer, key in (("sidebarLeft", left, "a"), ("sidebarRight", right, "n")):
            session.chord(SUPER, LETTER[key])
            session.layer(layer)
            session.ipc(target, "toggle")
            session.layer(layer, False)
        session.ipc("search", "open")
        session.layer(search)
        session.ipc("search", "close")
        session.layer(search, False)
        if family == "waffle":
            session.ipc("search", "workspacesToggle")
            session.layer("wTaskView")
            session.ipc("taskView", "close")
            session.layer("wTaskView", False)
            session.ipc("search", "clipboardToggle")
            session.layer("wStartMenu")
            session.wait(lambda: session.snapshot()["clipboardMode"], "Waffle clipboard search mode")
            session.ipc("search", "close")
            session.layer("wStartMenu", False)
        session.ipc("session", "open")
        session.layer("session")
        session.ipc("session", "close")
        session.layer("session", False)
        session.ipc("panelFamily", "cycle")
    session.wait(lambda: session.snapshot()["family"] == "ii", "initial panel family to return")


def drag(session, start, end):
    layout = session.monitors()
    session.input(session.move(*start, layout), "button 272 1")
    points = [tuple(round(a + (b - a) * step / 8) for a, b in zip(start, end)) for step in range(1, 9)]
    session.input(*(session.move(*point, layout) for point in points), "button 272 0")


def windows(session):
    first = session.fixture("WindowA")
    second = session.fixture("WindowB")
    session.event("openwindow", lambda line: "WindowB" in line)
    session.wait(lambda: session.snapshot()["windowOrder"] == [second["address"], first["address"]],
                 "shell sees both windows in focus order")
    session.chord(ALT, 15)
    session.wait(lambda: session.state("activewindow").get("title") == "WindowA", "Alt+Tab focus handoff")
    session.chord(SUPER, LETTER["f"])
    session.wait(lambda: session.state("activewindow").get("fullscreen") == 2, "client fullscreen")
    session.chord(SUPER, LETTER["f"])
    session.wait(lambda: session.state("activewindow").get("fullscreen") == 0, "fullscreen exit")
    session.request("dispatch", 'hl.dsp.window.float({action = "set"})')
    session.chord(SUPER, LETTER["p"])
    session.wait(lambda: session.state("activewindow").get("pinned"), "client pinned")
    session.chord(SUPER, LETTER["p"])
    session.wait(lambda: session.state("activewindow").get("pinned") is False, "client unpinned")
    session.request("dispatch", 'hl.dsp.focus({workspace = "2"})')
    session.wait(lambda: session.state("activeworkspace")["id"] == 2, "workspace 2")
    session.request("dispatch", 'hl.dsp.focus({workspace = "1"})')
    session.wait(lambda: session.state("activeworkspace")["id"] == 1, "workspace 1")
    session.close_fixture("WindowB")
    session.event("closewindow", lambda line: second["address"].removeprefix("0x") in line)
    if session.render:
        _, _, before = session.capture()
    session.ipc("search", "open")
    session.layer("overview")
    session.event("screencastv2", lambda line: line == "screencastv2>>1,window,WindowA")
    if session.render:
        def preview_visible():
            width, height, pixel = session.capture()
            return any(pixel(x, y) == FIXTURE_LEFT and pixel(x + 64, y) == FIXTURE_RIGHT
                       and before(x + 64, y) != FIXTURE_RIGHT
                       for y in range(height // 4, height // 2, 8) for x in range(0, width // 4 - 64, 8))

        session.wait(preview_visible, "both fixture colors inside the first workspace preview")
        session.capture(retain=True)
    session.close_fixture("WindowA")
    session.ipc("search", "close")
    session.layer("overview", False)
    session.verify_input()


def drift(session):
    session.request("eval", 'hl.config({general = {layout = "lua:drift"}})')
    session.wait(lambda: session.state("activeworkspace").get("tiledLayout") == "lua:drift"
                 or "lua:drift" in session.hyprctl("getoption", "general:layout"), "Drift layout")

    def camera():
        event = session.event("custom", lambda line: line.startswith("custom>>drift>>cam "))
        match = re.fullmatch(r"custom>>drift>>cam (\d+) (-?\d+) (-?\d+)", event)
        assert match, event
        workspace, x, y = map(int, match.groups())
        assert workspace == session.state("activeworkspace")["id"], event
        return x, y

    first = session.fixture("DriftWindowA")
    session.fixture("DriftWindowB")

    def position():
        return next(w["at"] for w in session.state("clients") if w["address"] == first["address"])

    before = position()
    x, y = camera()
    session.clear_events()
    session.chord(CTRL, SUPER, 106)
    after_x, after_y = camera()
    assert after_x > x and after_y == y, (x, y, after_x, after_y)
    session.wait(lambda: position() == [before[0] - (after_x - x), before[1]], "Drift pan matches camera motion")
    session.close_fixture("DriftWindowB")
    session.close_fixture("DriftWindowA")
    session.clear_events()
    session.request("reload")
    session.event("configreloaded")
    session.verify_input("PostDriftInput")


def drawer_items(session, vertical, at_end):
    source = session.snapshot()["drawers"]
    return [item for item in source if item["screen"] == PRIMARY and item["controls"]
            and item["vertical"] == vertical and item["atEnd"] == at_end
            and min(item["trigger"][2:]) >= 10]


def drawer_point(layer, item):
    x, y, width, height = item["trigger"]
    return round(layer["x"] + x + width / 2), round(layer["y"] + y + height / 2)


def drawers(session):
    session.fixture("OutsideDrawer")
    for vertical, at_end in ((False, False), (False, True), (True, False), (True, True)):
        session.config({"bar": {"vertical": vertical, "bottom": at_end}})

        def ready():
            layer = next((layer for screen, layer in session.layers("bar") if screen == PRIMARY), None)
            if not layer:
                return None
            items = drawer_items(session, vertical, at_end)
            if vertical:
                positioned = layer["h"] == 720 and layer["x"] == (1280 - layer["w"] if at_end else 0)
            else:
                positioned = layer["w"] == 1280 and layer["y"] == (720 - layer["h"] if at_end else 0)
            if positioned and len(items) == 2:
                return layer, items

        layer, (drawer, other) = session.wait(ready, f"clickable drawers for vertical={vertical}, far edge={at_end}")

        def state(item=drawer):
            return next((entry for entry in session.snapshot()["drawers"] if entry["id"] == item["id"]), {})

        def active(item=drawer, settled=False):
            current = state(item)
            if not current.get("active") or settled and (current["progress"] != 1 or current["resizing"]):
                return False
            return current

        def click_outside(card):
            x = layer["x"] + card["center"]["x"]
            y = layer["y"] + card["center"]["y"]
            target = (1120 if x < 640 else 160, 600 if y < 360 else 120)
            assert abs(target[0] - x) > card["rect"][2] / 2 or abs(target[1] - y) > card["rect"][3] / 2
            session.click(*target)

        point = drawer_point(layer, drawer)
        if session.render:
            _, _, before = session.capture()
        session.click(*point)
        if session.low_effects:
            opened = session.wait(lambda: active(settled=True), f"drawer opens at {point}")
            session.click(*drawer_point(layer, other))
            handoff = session.wait(lambda: active(other, settled=True), "drawer hands off")
            assert handoff["card"] == opened["card"]
            for card in (opened, handoff):
                assert card["visible"] and card["control"] and card["rect"] == card["destination"], card
            if session.render:
                x = round(layer["x"] + handoff["center"]["x"])
                y = round(layer["y"] + handoff["center"]["y"])
                session.wait(lambda: session.capture()[2](x, y) != before(x, y), "drawer paints over the fixture")
                session.capture(retain=True)
            click_outside(handoff)
            session.wait(lambda: not active(other), "outside click dismisses drawer")
            continue
        observed = session.wait(lambda: current if (current := active()) and current["overshoot"] > 0 else False,
                                "direct drawer opening overshoot")
        assert 0 < observed["progress"] < 1 and observed["rect"] != observed["destination"]
        opened = session.wait(lambda: current if (current := active(settled=True)) and current["control"] else False,
                              "drawer settles with controls")
        assert opened["rect"] == opened["destination"] and opened["overshoot"] == 0
        session.click(*point)
        closing = state()
        assert closing.get("control") == opened["control"] and closing["progress"] > 0, "Closing discarded controls early"
        session.click(*point)
        reopened = session.wait(lambda: active(settled=True), "interrupted drawer reopens")
        assert reopened["control"] == opened["control"] and reopened["card"] == opened["card"]
        session.click(*drawer_point(layer, other))
        handoff = session.wait(lambda: active(other, settled=True), "drawer hands off")
        assert handoff["card"] == opened["card"] and handoff["overshoot"] == 0
        session.capture(retain=True)
        click_outside(handoff)
        session.wait(lambda: not any(item["active"] for item in drawer_items(session, vertical, at_end)),
                     "outside click dismisses drawer")
        session.config({"bar": {"tooltips": {"clickToShow": False}}})
        session.input(session.move(*point))
        preview = session.wait(lambda: current if (current := active()) and 0 < current["progress"] < 1 else False,
                               "hover starts opening drawer")
        session.click(*point)
        pinned = session.wait(lambda: current if (current := active(settled=True)) and current["pinned"] else False,
                              "pin interrupts preview")
        assert pinned["card"] == preview["card"] and pinned["overshoot"] == 0
        click_outside(pinned)
        session.wait(lambda: not active(), "pinned hover drawer closes")
        session.config({"bar": {"tooltips": {"clickToShow": True}}})
    session.close_fixture("OutsideDrawer")
    session.verify_input()


def outputs(session):
    session.output(True)

    def bars():
        return sorted(screen for screen, _ in session.layers("bar"))

    session.wait(lambda: bars() == [PRIMARY, SECONDARY], "bar on both monitors")
    session.wait(lambda: session.snapshot()["brightnessMonitors"] == 2, "one brightness monitor per screen")
    secondary = next(m for m in session.monitors() if m["name"] == SECONDARY)
    assert math.isclose(secondary["scale"], 1.25)
    session.input(session.move(1600, 360), "key 42 1", "button 272 1", "scroll -2")
    session.ipc("sidebarRight", "toggle")
    session.output(False)
    session.input("key 42 0", "button 272 0")
    session.wait(lambda: bars() == [PRIMARY], "bar on remaining monitor")
    session.wait(lambda: session.snapshot()["brightnessMonitors"] == 1, "detached brightness monitor released")
    session.event("monitorremoved", lambda line: SECONDARY in line)
    session.ipc("sidebarRight", "close")
    session.click(640, 360)
    session.fixture("Hotplug")
    session.output(True)
    session.wait(lambda: bars() == [PRIMARY, SECONDARY], "bar on reattached monitor")
    session.capture(SECONDARY, retain=True)
    session.click(1600, 360)
    session.wait(lambda: any(m["name"] == SECONDARY and m["focused"] for m in session.monitors()), "secondary focused")
    session.ipc("search", "open")
    session.layer("overview")
    session.ipc("osdVolume", "trigger")
    session.layer("onScreenDisplay")
    session.output(False)
    session.ipc("search", "close")
    session.layer("overview", False)
    session.wait(lambda: bars() == [PRIMARY], "bar after focused monitor removal")
    session.close_fixture("Hotplug")
    session.verify_input()


def rgba_png(path, width, height, pixel):
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    data = b"".join(b"\0" + b"".join(bytes(pixel(x, y)) for x in range(width)) for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(data)) + chunk(b"IEND", b""))


def wallpaper(session, software=False):
    if software:
        session.restart_shell(software=True)
    files = {color: Path(f"/tmp/wallpaper # {color}.png") for color in ("red", "blue", "clear")}
    colors = {"red": (255, 0, 0, 255), "blue": (0, 0, 255, 255), "clear": (0, 0, 255, 0)}
    for name, path in files.items():
        rgba_png(path, 64, 36, lambda _x, _y: colors[name])
    session.config({"background": {"wallpaperPath": str(files["red"]), "transition": "none"}})

    def state():
        entries = session.snapshot()["wallpapers"]
        return entries[0] if entries else {}

    def shown(name):
        return name + ".png" in state().get("source", "") and not state().get("incoming")

    def samples(retain=False):
        width, height, pixel = session.capture(retain=retain)
        return [pixel(width * x // 16, height * y // 16) for y in range(2, 15) for x in range(1, 16)]

    def painted(name, retain=False):
        pixels = samples(retain)
        return pixels.count(colors[name][:3]) > len(pixels) // 2

    session.wait(lambda: shown("red"), "initial wallpaper")
    session.wait(lambda: math.isclose(session.snapshot()["wallpaperVibrancy"] or 0, 0.75, abs_tol=0.01),
                 "color quantizer reads the red wallpaper with a hash in its path")
    if session.low_effects:
        assert state()["software"] == (not session.render), "Unexpected Qt graphics backend"
        session.wait(lambda: painted("red"), "red wallpaper pixels")
        session.config({"background": {"wallpaperPath": str(files["blue"])}})
        session.wait(lambda: shown("blue"), "wallpaper changes")
        session.wait(lambda: painted("blue"), "blue wallpaper pixels")
        assert state()["progress"] == 0 and not state()["shader"]
        session.config({"background": {"wallpaperPath": "/tmp/missing.png"}})
        session.wait(lambda: "missing.png" in state().get("incoming", ""), "missing wallpaper attempted")
        assert "blue.png" in state()["source"], "Missing wallpaper replaced the current one"
        assert painted("blue", retain=True)
        session.config({"background": {"wallpaperPath": ""}})
        session.wait(lambda: not state().get("source") and not state().get("incoming"), "wallpaper cleared")
        return
    assert state()["software"] == software, "Unexpected Qt graphics backend"
    transitions = [("fade", ""), ("zoom", ""), ("wipe", "left"), ("wipe", "right"),
                   *(("slide", direction) for direction in ("left", "right", "up", "down")),
                   *((effect, "") for effect in ("disc", "stripes", "tiles", "pixelate", "ripple", "melt"))]
    for index, (effect, direction) in enumerate(transitions):
        before, after = ("red", "blue") if index % 2 == 0 else ("blue", "red")
        assert shown(before)
        session.config({"background": {"transition": effect, "transitionDuration": 1400,
                                       "slideDirection": direction, "wipeDirection": direction,
                                       "wallpaperPath": str(files[after])}})
        active = session.wait(lambda: value if 0.44 < (value := state()).get("progress", 0) < 0.7 else False,
                              f"{effect} intermediate frame")
        assert active["duration"] == 1400 and active["effect"] == effect
        shader = index >= 8
        assert active["shader"] == (shader and not software), f"{effect} shader state"
        if direction:
            assert active["direction"] == direction
        if effect == "zoom":
            assert active["zoom"] > 1
        pixels = samples(retain=True)
        for channel in (0, 2):
            assert sum(p[channel] - p[1] >= 15 for p in pixels) >= 3, (effect, direction, channel)
        session.wait(lambda: shown(after), f"{effect} settles")
        assert state()["progress"] == 0 and not state()["shader"]
        session.wait(lambda: painted(after), f"{effect} paints {after}")

    session.config({"background": {"transition": "wipe", "transitionDuration": 0, "wallpaperPath": str(files["clear"])}})
    session.wait(lambda: shown("clear"), "transparent wallpaper with zero-duration transition")
    assert state()["progress"] == 0
    _, _, pixel = session.capture(retain=True)
    assert pixel(100, 100)[0] < 200 and pixel(100, 100)[2] < 200, "Outgoing wallpaper leaked through alpha"
    session.config({"background": {"wallpaperPath": "/tmp/missing.png"}})
    session.wait(lambda: "missing.png" in state().get("incoming", ""), "failed wallpaper replacement attempted")
    assert "clear.png" in state()["source"], "Failed wallpaper replacement discarded the current image"
    session.config({"background": {"wallpaperPath": str(files["red"]), "transitionDuration": 600}})
    session.config({"background": {"wallpaperPath": str(files["blue"])}})
    session.wait(lambda: shown("blue"), "rapid replacement settles on the newest wallpaper")
    session.config({"background": {"wallpaperPath": ""}})
    session.wait(lambda: not state().get("source") and not state().get("incoming"), "wallpaper cleared")


def desktop(session):
    session.ipc("search", "open")
    session.layer("overview")
    from_search = "SearchFixture"
    for char in "ii test fixture":
        session.chord(57 if char == " " else LETTER[char])
    session.chord(28)
    session.wait(lambda: any(w["title"] == from_search for w in session.state("clients")), "fixture launches from search")
    session.wait(lambda: session.capture()[2](400, 360) == FIXTURE_LEFT, "fixture ready for screenshot")
    session.layer("overview", False)
    session.run("notify-send", "--app-name=II Test", "Fixture notification", "A test body")
    session.layer("notificationPopup")
    session.ipc("sidebarRight", "open")
    session.layer("sidebarRight")
    session.ipc("sidebarRight", "close")
    session.layer("sidebarRight", False)
    subprocess.run(["wl-copy", "II clipboard fixture"], env=session.env, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, check=True, timeout=5)
    session.wait(lambda: b"II clipboard fixture" in session.run("cliphist", "list").stdout,
                 "clipboard watcher records fixture")
    session.ipc("region", "screenshot")
    session.layer("regionSelector")
    drag(session, (320, 240), (640, 480))
    session.layer("regionSelector", False)
    session.wait(lambda: b"image/png" in session.run("wl-paste", "--list-types", check=False).stdout,
                 "screen selection copies PNG to clipboard")
    image = session.run("wl-paste", "-t", "image/png").stdout
    assert image.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack(">II", image[16:24]) == (320, 240)
    sample = subprocess.run(["magick", "png:-", "-crop", "1x1+80+120", "-depth", "8", "rgb:-"],
                            input=image, capture_output=True, check=True, timeout=5)
    assert sample.stdout == bytes(FIXTURE_LEFT), "Selection did not copy the fixture"
    session.request("dispatch", "hl.dsp.window.close()")

    def open_session_menu():
        session.ipc("session", "open")
        session.layer("session")
        session.wait(lambda: session.snapshot()["sessionFocus"] == "lock", "session menu has keyboard focus")

    open_session_menu()
    session.chord(ESC)
    session.layer("session", False)
    open_session_menu()
    session.chord(106)
    session.wait(lambda: session.snapshot()["sessionFocus"] == "sleep", "Right selects sleep")
    session.chord(28)
    session.layer("session", False)
    command_log = ARTIFACTS / "commands.log"
    session.wait(lambda: command_log.is_file() and "systemctl suspend" in command_log.read_text(),
                 "session suspend action reaches the sandbox command fixture")


def services(session):
    def tray():
        result = session.run("gdbus", "call", "--session", "--dest", "org.kde.StatusNotifierWatcher",
                             "--object-path", "/StatusNotifierWatcher", "--method", "org.freedesktop.DBus.Properties.Get",
                             "org.kde.StatusNotifierWatcher", "RegisteredStatusNotifierItems", check=False)
        return b"org.example.IITest" in result.stdout

    session.wait(tray, "D-Bus tray fixture registration")
    session.ipc("mediaControls", "toggle")
    session.wait(lambda: any(d["media"] and d["active"] and d["pinned"] and d["progress"] == 1 and d["control"]
                             for d in session.snapshot()["drawers"]), "media drawer shows player controls")
    session.ipc("mpris", "playPause")
    session.wait(lambda: b"'Paused'" in session.run(
        "gdbus", "call", "--session", "--dest", "org.mpris.MediaPlayer2.IITest",
        "--object-path", "/org/mpris/MediaPlayer2", "--method", "org.freedesktop.DBus.Properties.Get",
        "org.mpris.MediaPlayer2.Player", "PlaybackStatus").stdout, "MPRIS player pauses")
    session.stop_fixtures()
    session.wait(lambda: not tray(), "tray fixture disappears after bus disconnect")
    session.ipc("mpris", "playPause")
    session.start_fixtures()
    session.wait(tray, "tray fixture re-registers after recovery")
    session.layer("onScreenDisplay", False)
    session.run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.66")
    session.wait(lambda: b"0.66" in session.run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@").stdout,
                 "private sink volume")
    session.layer("onScreenDisplay")
    session.layer("onScreenDisplay", False)
    session.ipc("osdVolume", "trigger")
    session.layer("onScreenDisplay")
    session.layer("onScreenDisplay", False)


def restart(session):
    session.ipc("panelFamily", "cycle")
    session.wait(lambda: json.loads(CONFIG_FILE.read_text()).get("panelFamily") == "waffle", "config persists")
    session.restart_shell()
    assert session.snapshot()["family"] == "waffle"
    settings = session.spawn(["qs", "-p", CONFIG_FILE.parent.parent / "quickshell/ii/settings.qml"], "settings.log")
    session.wait(lambda: any(w["pid"] == settings.pid for w in session.state("clients")), "settings window")
    session.clear_events()
    session.request("reload")
    session.event("configreloaded")
    saved = CONFIG_FILE.read_text()
    before_errors = (ARTIFACTS / "quickshell.log").stat().st_size
    session.write_config("{invalid fixture")
    session.wait(lambda: b"Failed to deserialize json:" in (ARTIFACTS / "quickshell.log").read_bytes()[before_errors:],
                 "malformed config was read")
    assert session.snapshot()["family"] == "waffle"
    session.write_config(json.dumps({**json.loads(saved), "panelFamily": "ii"}))
    session.wait(lambda: session.snapshot()["family"] == "ii", "valid config reloads")
    session.write_config(saved)
    session.wait(lambda: session.snapshot()["family"] == "waffle", "saved config reloads")
    session.ipc("panelFamily", "cycle")
    session.wait(lambda: session.snapshot()["family"] == "classic", "valid writes recover")
    session.wait(lambda: json.loads(CONFIG_FILE.read_text()).get("panelFamily") == "classic", "recovered config persists")
    result = session.ipc("missing-test-target", "missing", check=False)
    assert b"Target not found." in result.stdout + result.stderr
    result = session.ipc("panelFamily", "cycle", "ignored-invalid-argument", check=False)
    assert b"Too many arguments" in result.stdout + result.stderr
    state = session.snapshot()
    assert state["configReady"] and state["family"] == "classic"
    original_mode = stat.S_IMODE(CONFIG_FILE.stat().st_mode)
    try:
        CONFIG_FILE.chmod(0o400)
        before_errors = (ARTIFACTS / "quickshell.log").stat().st_size
        session.ipc("panelFamily", "cycle")
        session.wait(lambda: b"Permission denied" in (ARTIFACTS / "quickshell.log").read_bytes()[before_errors:],
                     "unwritable config was handled")
        assert session.snapshot()["configReady"]
    finally:
        CONFIG_FILE.chmod(original_mode)
    session.wait(lambda: isinstance(json.loads(CONFIG_FILE.read_text()), dict), "config intact after failed write")
    before = session.env["HYPRLAND_INSTANCE_SIGNATURE"]
    session.close()
    session.start()
    assert session.env["HYPRLAND_INSTANCE_SIGNATURE"] != before
    assert session.snapshot()["family"] == "classic"
    session.layer("bar")
    session.verify_input("RestartInputCheck")


SMOKE = {
    "onboarding": onboarding,
    "panels": panels,
    "windows": windows,
    "drift": drift,
    "drawers": drawers,
    "outputs": outputs,
    "wallpaper": wallpaper,
    "wallpaper-software": lambda session: wallpaper(session, software=True),
    "desktop": desktop,
    "services": services,
    "restart": restart,
    "ipc-events": lambda session: session.replay_ipc(),
}

KINDS = {
    "pointer": 16, "chord": 3, "panel": 4, "notify": 4, "workspace": 4,
    "window": 2, "output": 1, "bad-ipc": 1,
}


def load_trace(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024 * 1024:
        raise ValueError("Replay trace must be a regular file of at most 16 MiB")
    with path.open() as stream:
        header = json.loads(stream.readline())
        if not isinstance(header, dict) or header.get("version") != 1 or header.get("profile") not in ("single", "dual"):
            raise ValueError("Invalid trace header")
        records = []
        for line in stream:
            action = json.loads(line)
            if not isinstance(action, list) or len(action) != 3:
                raise ValueError("Invalid trace action")
            kind, value, delay = action
            if (not isinstance(kind, str) or kind not in KINDS or type(value) is not int or
                    not 0 <= value < KINDS[kind] or type(delay) is not int or not 0 <= delay <= 50):
                raise ValueError(f"Invalid trace action {action!r}")
            if kind == "output" and header["profile"] == "single":
                raise ValueError("Single-output trace requests hotplug")
            records.append(action)
    if not records:
        raise ValueError("Trace contains no actions")
    return header["profile"], records


def generate(profile, seed):
    rng = random.Random(seed)
    choices = tuple(KINDS) if profile == "dual" else tuple(kind for kind in KINDS if kind != "output")
    weights = [dict(pointer=42, chord=13, panel=20, notify=7, workspace=10, window=5,
                    output=1, **{"bad-ipc": 2})[kind] for kind in choices]
    while True:
        kind = rng.choices(choices, weights)[0]
        yield [kind, rng.randrange(KINDS[kind]), rng.choice((0, 0, 0, 2, 8, 16, 33))]


def stress(session, profile, seed, duration, replay=None):
    if profile == "dual":
        session.output(True)
    monitors = session.monitors()
    dual = len(monitors) > 1
    windows = set()
    working = {"sidebarLeft": "sidebarLeft", "sidebarRight": "sidebarRight", "search": "overview", "session": "session"}

    def sanitize():
        for target in working:
            session.ipc(target, "close")
        session.request("dispatch", 'hl.dsp.focus({workspace = "1"})')
        session.input(session.move(640, 360))
        for name in sorted(windows):
            session.close_fixture(name)
        windows.clear()
        session.wait(lambda: all(not session.layers(layer) for layer in working.values()), "panels close after burst")
        session.layer("bar")
        assert session.snapshot()["configReady"]

    def action(kind, value):
        nonlocal dual, monitors
        if kind == "pointer":
            monitor = monitors[value % len(monitors)]
            width, height = (round(monitor[key] / monitor["scale"]) for key in ("width", "height"))
            x = monitor["x"] + [0, 1, width // 3, width - 1][value // 4]
            y = monitor["y"] + [0, 1, height // 2, height - 1][value % 4]
            move = session.move(x, y, monitors)
            shifted = session.move(x + 24, y + 24, monitors)
            session.input(move, "button 272 1", shifted, "button 272 0", f"scroll {1 if value % 2 else -1}")
        elif kind == "chord":
            session.chord(*((SUPER, LETTER["a"]), (SUPER, LETTER["n"]), (ESC,))[value])
        elif kind == "panel":
            session.ipc(tuple(working)[value], "toggle")
        elif kind == "notify":
            session.run("notify-send", "-r", str(100 + value), "-t", "500", "II stress fixture", str(value))
        elif kind == "workspace":
            session.request("dispatch", f'hl.dsp.focus({{workspace = "{value + 1}"}})')
        elif kind == "window":
            name = f"StressWindow{value}"
            if name in windows:
                session.close_fixture(name)
                windows.remove(name)
            else:
                session.fixture(name)
                windows.add(name)
        elif kind == "output":
            monitors = session.output(not dual)
            dual = not dual
        elif kind == "bad-ipc":
            result = session.ipc("missing-test-target", "missing", check=False)
            assert b"Target not found." in result.stdout + result.stderr

    def exercise_controls():
        session.request("dispatch", 'hl.dsp.focus({workspace = "2"})')
        session.wait(lambda: session.state("activeworkspace")["id"] == 2, "stress workspace switch")
        session.request("dispatch", 'hl.dsp.focus({workspace = "1"})')
        session.wait(lambda: session.state("activeworkspace")["id"] == 1, "stress workspace return")
        for target, layer in working.items():
            session.ipc(target, "toggle")
            session.layer(layer)
            session.ipc(target, "close")
            session.layer(layer, False)
        session.verify_input("StressInput")

    sanitize()
    exercise_controls()
    deadline = time.monotonic() + duration
    samples = []
    with (
        (ARTIFACTS / "actions.jsonl").open("w", buffering=1) as trace,
        (ARTIFACTS / "resources.jsonl").open("w", buffering=1) as metrics,
        (ARTIFACTS / "descriptors.jsonl").open("w", buffering=1) as descriptors,
    ):
        actions = 0
        trace.write(json.dumps({"version": 1, "profile": profile, "seed": seed}) + "\n")
        for i, record in enumerate(replay if replay is not None else generate(profile, seed)):
            if replay is None and (time.monotonic() >= deadline if duration else i >= 2000):
                break
            kind, value, delay = record
            trace.write(json.dumps(record) + "\n")
            time.sleep(delay / 1000)
            action(kind, value)
            actions = i + 1
            session.read_events()
            if i % 100 == 99:
                assert session.snapshot()["configReady"]
                if len(samples) < 3 or i % 500 == 499:
                    sanitize()
                    if actions % 2000 == 0:
                        exercise_controls()
                    sample = session.resources_snapshot()
                    metrics.write(json.dumps({"actions": i + 1, "rssKiB": sample[0], "fds": sample[1],
                                              "children": sample[2], "layers": sample[3]}) + "\n")
                    samples.append(sample)
                    descriptors.write(json.dumps({"actions": actions, "fds": session.descriptor_snapshot()}) + "\n")
        sanitize()
        samples.append(session.resources_snapshot())
        descriptors.write(json.dumps({"actions": actions, "final": True, "fds": session.descriptor_snapshot()}) + "\n")
    if len(samples) >= 4:
        warm = [max(values) for values in zip(*samples[:3])]
        last = samples[-1]
        limits = (max(96 * 1024, warm[0] // 2), 24, 4, 8)
        assert all(end <= baseline + margin for end, baseline, margin in zip(last, warm, limits)), (
            f"Resources grew after cleanup: warmup={warm}, final={last}, allowance={limits}"
        )
    session.verify_input("PostStressInput")
