import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path


def hyprctl(*args):
    return subprocess.check_output(["hyprctl", *args], text=True, timeout=0.3).strip()


def set_gamma(value):
    if hyprctl("hyprsunset", "gamma", f"{value:.6f}") != "ok":
        raise ValueError("hyprsunset rejected gamma")


def set_cursor_hidden(hidden):
    value = "true" if hidden else "false"
    return hyprctl("eval", f"hl.config({{cursor = {{invisible = {value}}}}})") == "ok"


def fade(start, end):
    steps = 12
    for step in range(1, steps + 1):
        set_gamma(start + (end - start) * step / steps)
        time.sleep(1 / 60)


class Display:
    def __init__(self):
        self.gamma = None
        self.unhide_cursor = False

    def darken(self):
        if self.gamma is not None:
            return
        try:
            self.gamma = float(hyprctl("hyprsunset", "gamma"))
            try:
                option = json.loads(hyprctl("-j", "getoption", "cursor:invisible"))
                if isinstance(option, dict) and option.get("bool") is False:
                    self.unhide_cursor = True
                    set_cursor_hidden(True)
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
            fade(self.gamma, 0)
        except (ValueError, OSError, subprocess.SubprocessError):
            self.restore()

    def restore_gamma(self):
        if self.gamma is None:
            return
        try:
            fade(0, self.gamma)
        except (ValueError, OSError, subprocess.SubprocessError):
            try:
                set_gamma(self.gamma)
            except (ValueError, OSError, subprocess.SubprocessError):
                return
        self.gamma = None

    def restore(self):
        self.restore_gamma()
        if self.unhide_cursor:
            try:
                self.unhide_cursor = not set_cursor_hidden(False)
            except (OSError, subprocess.SubprocessError):
                pass


def panel_awake(name):
    if not name or name.startswith(("eDP-", "LVDS-", "DSI-")):
        return True
    for connector in Path("/sys/class/drm").glob("card*-" + name):
        try:
            edid = (connector / "edid").read_bytes()[:128]
            if len(edid) != 128:
                return False
            result = subprocess.run(["ddcutil", "--edid", edid.hex(), "getvcp", "D6", "--brief"],
                                    capture_output=True, text=True, timeout=0.8)
        except (FileNotFoundError, PermissionError):
            return True
        except (OSError, subprocess.TimeoutExpired):
            return False
        if result.returncode:
            return "unsupported" in (result.stdout + result.stderr).lower()
        return result.stdout.strip().split()[-1:] == ["x01"]
    return True


def output_ready():
    try:
        outputs = json.loads(hyprctl("-j", "monitors"))
        active = [m for m in outputs if m["dpmsStatus"] and m["width"] > 0 and m["height"] > 0]
        return bool(active) and all(panel_awake(m.get("name")) for m in active)
    except (KeyError, ValueError, OSError, subprocess.SubprocessError):
        return False


def logout(command):
    try:
        clients = json.loads(hyprctl("-j", "clients"))
    except (ValueError, OSError, subprocess.SubprocessError):
        clients = []
    for client in clients:
        pid = client.get("pid", 0)
        if pid > 1:
            try:
                os.kill(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
    result = subprocess.run(command)
    time.sleep(0.3)
    return result.returncode


def watch(display):
    from gi.repository import Gio, GLib

    manager = Gio.DBusProxy.new_for_bus_sync(
        Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None, "org.freedesktop.login1",
        "/org/freedesktop/login1", "org.freedesktop.login1.Manager", None,
    )
    loop = GLib.MainLoop()
    inhibitor = None
    resume_timer = None
    deadline = 0

    def inhibit():
        nonlocal inhibitor
        args = GLib.Variant("(ssss)", ("sleep:shutdown", "illogical-impulse", "Fade the display", "delay"))
        result, fds = manager.call_with_unix_fd_list_sync("Inhibit", args, Gio.DBusCallFlags.NONE, 1500, None)
        inhibitor = fds.get(result.unpack()[0])

    def resume():
        nonlocal resume_timer
        if time.monotonic() < deadline and not output_ready():
            return True
        display.restore()
        if display.gamma is not None or display.unhide_cursor:
            resume_timer = GLib.timeout_add_seconds(1, resume)
            return False
        resume_timer = None
        return False

    def prepare(proxy, sender, name, args):
        nonlocal inhibitor, resume_timer, deadline
        if name not in ("PrepareForSleep", "PrepareForShutdown"):
            return
        if resume_timer is not None:
            GLib.source_remove(resume_timer)
            resume_timer = None
        if args.unpack()[0]:
            try:
                display.darken()
            finally:
                if inhibitor is not None:
                    os.close(inhibitor)
                    inhibitor = None
        else:
            deadline = time.monotonic() + 6 if name == "PrepareForSleep" else 0
            if display.gamma is not None or display.unhide_cursor:
                if deadline and display.gamma is not None:
                    try:
                        set_gamma(0)
                    except (ValueError, OSError, subprocess.SubprocessError):
                        pass
                resume_timer = GLib.timeout_add(100, resume)
            if inhibitor is None:
                inhibit()

    manager.connect("g-signal", prepare)
    compositor = socket.socket(socket.AF_UNIX)
    compositor.connect(str(Path(os.environ["XDG_RUNTIME_DIR"]) / os.environ["WAYLAND_DISPLAY"]))
    GLib.io_add_watch(compositor.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_HUP, lambda *_: loop.quit())
    if hasattr(GLib, "unix_signal_add"):
        signal_add = GLib.unix_signal_add
    else:
        from gi.repository import GLibUnix
        signal_add = GLibUnix.signal_add
    signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda *_: loop.quit())
    inhibit()
    loop.run()


if __name__ == "__main__":
    display = Display()
    try:
        if len(sys.argv) == 1:
            watch(display)
        elif sys.argv[1] == "logout" and len(sys.argv) > 2:
            display.darken()
            sys.exit(logout(sys.argv[2:]))
        else:
            sys.exit("Usage: power_fade.py [logout COMMAND ...]")
    finally:
        display.restore()
