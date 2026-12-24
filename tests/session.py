from contextlib import contextmanager, ExitStack
import errno
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import socket
import subprocess
import sys
import time

from scenarios import SMOKE, load_trace, stress


ROOT = Path("/src")
ARTIFACTS = Path("/artifacts")
CONFIG = Path(os.environ["XDG_CONFIG_HOME"])
HOME = Path(os.environ["HOME"])
RUNTIME = Path(os.environ["XDG_RUNTIME_DIR"])
DOTFILES = ROOT / "dots/.config"
SHELL = CONFIG / "quickshell/ii"
CONFIG_FILE = CONFIG / "illogical-impulse/config.json"
HELPER = "/run/wayland-helper"
PRIMARY = "II-1"
SECONDARY = "II-2"
CI_HYPRLAND = """
hl.config({
    animations = { enabled = false },
    xwayland = { enabled = false },
    decoration = {
        blur = { enabled = false },
        shadow = { enabled = false },
        glow = { enabled = false },
        rounding = 0,
        dim_modal = false,
        dim_inactive = false,
        dim_strength = 0,
        dim_special = 0,
        dim_around = 0
    },
    misc = { disable_hyprland_logo = true, disable_splash_rendering = true },
    cursor = { no_hardware_cursors = 1 }
})
"""
LOG_LIMIT = 4 * 1024 * 1024
QML_ERROR = re.compile(
    r"TypeError|ReferenceError|SyntaxError|RangeError|URIError|EvalError|: Error:|Cannot assign|Unable to assign|"
    r"Binding loop detected|Cannot anchor|is not a type|failed to load configuration|Failed to deserialize json:", re.I)


def check_qml(case, directory):
    findings = set()
    for name in ("quickshell.log", "settings.log"):
        log = directory / name
        if name == "settings.log" and not log.exists():
            continue
        with log.open(errors="replace") as stream:
            for line in stream:
                if not QML_ERROR.search(line):
                    continue
                if case == "restart" and "Config.qml[" in line and "Failed to deserialize json: unterminated object" in line:
                    continue
                findings.add(f"{name}: {line.strip()}")
    if findings:
        (directory / "qml-errors.log").write_text("\n".join(sorted(findings)) + "\n")
        raise AssertionError("Unexpected QML errors:\n" + "\n".join(sorted(findings)[:8]))


def isolation():
    assert not Path(os.environ["II_TEST_HOST_SOCKET"]).exists(), "Host socket is visible"
    assert os.readlink("/proc/self/ns/pid") != os.environ["II_TEST_HOST_PID_NS"], "Host PID namespace is visible"
    assert os.readlink("/proc/self/ns/net") != os.environ["II_TEST_HOST_NET_NS"], "Host network namespace is visible"
    assert str(Path("/dev/pts").stat().st_dev) != os.environ["II_TEST_HOST_PTS"], "Host terminal devices are visible"
    assert not Path("/dev/input").exists() and not Path("/dev/uinput").exists(), "Host input devices are visible"
    assert not any(RUNTIME.glob("wayland-*")) and not (RUNTIME / "hypr").exists(), "Host compositor files are visible"

    with socket.socket(socket.AF_UNIX) as probe:
        try:
            probe.connect("\0" + os.environ["II_TEST_HOST_ABSTRACT"])
        except OSError as error:
            assert error.errno in (errno.ENOENT, errno.ECONNREFUSED), str(error)
        else:
            raise AssertionError("Host abstract socket is reachable")


def units(case):
    base = DOTFILES / "quickshell/ii/tests"
    commands = {
        "python": ("python3", "-B", "-m", "unittest", "discover", "-s", base, "-p", "test_*.py"),
        "lyrics": ("node", "--test", ROOT / "tests/unit.mjs"),
        "wallpaper-rotation": ("bash", base / "wallpaper-rotation.sh"),
        "greeter": ("bash", DOTFILES / "quickshell/ii-greeter/tests/autologin.sh"),
        "harness": ("python3", "-B", "-m", "unittest", "discover", "-s", ROOT / "tests", "-p", "test_*.py"),
    }
    if case not in commands:
        return False
    result = subprocess.run(commands[case], timeout=45)
    if result.returncode:
        raise AssertionError(f"{case} exited with {result.returncode}")
    return True


def command(*args, check=True, env=None, timeout=None):
    if timeout is None:
        timeout = 15 if os.environ.get("II_TEST_PROFILE") == "ci" else 5
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=timeout)
    if check and result.returncode:
        message = result.stderr.decode(errors="replace").strip() or result.stdout.decode(errors="replace").strip()
        raise RuntimeError(f"{' '.join(map(str, args))} exited {result.returncode}: {message[:1000]}")
    return result


@contextmanager
def process(args, log, *, env=None, driven=False):
    with log.open("ab", buffering=0) as logfile:
        proc = subprocess.Popen(args, env=env, stdin=subprocess.PIPE if driven else subprocess.DEVNULL,
                                stdout=subprocess.PIPE if driven else logfile, stderr=logfile)
        try:
            yield proc
        finally:
            if driven:
                try:
                    proc.stdin.close()
                except BrokenPipeError:
                    pass
                try:
                    proc.wait(1)
                except subprocess.TimeoutExpired:
                    pass
                proc.stdout.close()
            stop(proc)


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def ppm(data):
    match = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
    if not match:
        raise RuntimeError("The screencopy output is not an RGB PPM")
    width, height = map(int, match.groups())
    pixels = memoryview(data)[match.end():]
    if width <= 0 or height <= 0 or len(pixels) != width * height * 3:
        raise RuntimeError("Screencopy returned a truncated frame")

    def at(x, y):
        assert 0 <= x < width and 0 <= y < height, f"Pixel {(x, y)} outside frame {(width, height)}"
        offset = 3 * (width * y + x)
        return tuple(pixels[offset:offset + 3])

    return width, height, at


class Session:
    def __init__(self, resources):
        self.resources = resources
        self.generation = None
        self.driver = None
        self.hypr = None
        self.shell = None
        self.env = os.environ.copy()
        self.low_effects = self.env.get("II_TEST_PROFILE") == "ci"
        self.render = self.env.get("QSG_RHI_BACKEND") == "opengl"
        if self.low_effects:
            self.env.update(LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="2", QSG_RENDER_LOOP="basic")
            if not self.render:
                self.env["QT_QUICK_BACKEND"] = "software"
        self.windows = {}
        self.event_stream = None
        self.event_buffer = b""
        self.events = []
        self.event_file = ARTIFACTS / "hypr-events.log"
        self.frame_count = 0

    def run(self, *args, **kwargs):
        return command(*args, env=self.env, **kwargs)

    def spawn(self, args, log):
        return self.generation.enter_context(process(args, ARTIFACTS / log, env=self.env))

    def install(self):
        shutil.copytree(DOTFILES, CONFIG, dirs_exist_ok=True, symlinks=True,
                        ignore=shutil.ignore_patterns("tests", "ii-greeter"))
        shims = HOME / "bin"
        shims.mkdir()
        shell = shims / "qs"
        shell.write_text(
            '#!/bin/sh\n'
            'if [ "$#" = 2 ] && [ "$1" = -c ] && [ "$2" = ii ]; then\n'
            '    exec /usr/bin/qs "$@" >> /artifacts/quickshell.log 2>&1\n'
            'fi\n'
            'exec /usr/bin/qs "$@"\n'
        )
        shell.chmod(0o755)
        shim = shims / "record"
        shim.write_text('#!/bin/sh\nprintf "%s\\n" "${0##*/} $*" >> /artifacts/commands.log\nexit 0\n')
        shim.chmod(0o755)
        for name in ("sudo", "pkexec", "systemctl", "loginctl", "reboot", "shutdown", "poweroff", "halt",
                     "ii-greeter-sync", "ddcutil", "brightnessctl", "nmcli", "hypridle", "easyeffects",
                     "gnome-keyring-daemon", "hyprlock", "xdg-open"):
            (shims / name).symlink_to(shim)
        data = Path(os.environ["XDG_DATA_HOME"]) / "applications"
        data.mkdir(parents=True)
        venv = Path("/usr/lib/ii/venv")
        if venv.is_dir():
            state = Path(os.environ["XDG_STATE_HOME"]) / "quickshell"
            state.mkdir(parents=True, exist_ok=True)
            (state / ".venv").symlink_to(venv)
        (data / "ii-test-fixture.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=II Test Fixture\n"
            "Exec=/run/wayland-helper fixture SearchFixture\nIcon=utilities-terminal\n"
        )
        self.config({"background": {"wallpaperTheming": {"enableAppsAndShell": False}},
                     "bar": {"autoHide": {"enable": False}}})
        if self.low_effects:
            self.config({"background": {"transition": "none", "transitionDuration": 0}})
            custom = CONFIG / "hypr/custom/general.lua"
            custom.parent.mkdir(exist_ok=True)
            custom.write_text(CI_HYPRLAND)
        (CONFIG / "hypr/monitors.lua").write_text(
            'hl.config({ecosystem = { no_update_news = true, no_donation_nag = true }})\n'
            'hl.monitor({output = "II-1", mode = "1280x720@60", position = "0x0", scale = 1})\n'
            'hl.monitor({output = "II-2", mode = "1280x720@60", position = "1280x0", scale = 1.25})\n'
            'hl.monitor({output = "", disabled = true})\n'
        )

    def config(self, changes):
        def merge(target, source):
            for key, value in source.items():
                if isinstance(value, dict) and isinstance(target.get(key), dict):
                    merge(target[key], value)
                else:
                    target[key] = value
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        value = json.loads(CONFIG_FILE.read_text()) if CONFIG_FILE.exists() else {}
        merge(value, changes)
        self.write_config(json.dumps(value))

    def write_config(self, value):
        path = CONFIG_FILE.with_suffix(".tmp")
        path.write_text(value)
        path.replace(CONFIG_FILE)

    def start_services(self):
        self.resources.enter_context(process(["pipewire"], ARTIFACTS / "pipewire.log"))
        self.wait(lambda: (RUNTIME / "pipewire-0").is_socket() and command("wpctl", "status").returncode == 0,
                  "private PipeWire server")
        for tool in ("wireplumber", "pipewire-pulse"):
            self.resources.enter_context(process([tool], ARTIFACTS / (tool + ".log")))
        self.wait(lambda: (RUNTIME / "pulse/native").is_socket(), "private Pulse socket")
        self.wait(lambda: command("pactl", "load-module", "module-null-sink", "sink_name=ii_test_speakers").stdout,
                  "private null sink module")
        self.wait(lambda: command("pactl", "set-default-sink", "ii_test_speakers").returncode == 0,
                  "private default sink")
        self.start_fixtures()

    def start_fixtures(self):
        logfile = ARTIFACTS / "dbus-fixtures.log"
        offset = logfile.stat().st_size if logfile.exists() else 0
        self.fixtures = self.resources.enter_context(ExitStack())
        self.fixtures.enter_context(process(["python3", ROOT / "tests/services.py"], logfile))
        self.wait(lambda: "ready" in logfile.read_text()[offset:], "D-Bus fixtures")

    def stop_fixtures(self):
        self.fixtures.close()

    def wait(self, predicate, description, timeout=5):
        deadline = time.monotonic() + timeout
        last_error = None
        while time.monotonic() < deadline:
            if self.hypr and self.hypr.poll() is not None:
                raise AssertionError(f"Hyprland exited with {self.hypr.returncode}")
            self.read_events()
            try:
                item = predicate()
                if item:
                    return item
            except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
                last_error = error
            time.sleep(0.025)
        raise AssertionError(f"Timed out waiting for {description}" + (f" ({last_error})" if last_error else ""))

    def hyprctl(self, *args, check=True):
        return command("hyprctl", *args, env=self.env, check=check).stdout.decode(errors="replace").strip()

    def state(self, name):
        return json.loads(self.hyprctl("-j", name))

    def request(self, *args):
        reply = self.hyprctl(*args)
        assert reply == "ok", f"Hyprland refused {args}: {reply}"

    def ipc(self, target, function, *args, check=True):
        result = command("qs", "ipc", "--pid", str(self.shell), "call", target, function, *args,
                         env=self.env, check=check)
        if not check:
            return result
        output = result.stdout.decode(errors="replace").strip()
        if result.stderr or (output and target != "testProbe"):
            raise RuntimeError(f"Unexpected IPC reply for {target}.{function}: {output} {result.stderr!r}")
        return output

    def snapshot(self):
        return json.loads(self.ipc("testProbe", "snapshot"))

    def start(self, primary=True):
        self.generation = self.resources.enter_context(ExitStack())
        launch = dict(self.env, II_TEST_PROBE="1")
        if Path("/run/parent-wayland").is_socket():
            launch["WAYLAND_DISPLAY"] = "/run/parent-wayland"
        else:
            launch.pop("WAYLAND_DISPLAY", None)
        launch.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        launch.pop("DISPLAY", None)
        self.hypr = self.generation.enter_context(process(
            ["Hyprland", "--config", CONFIG / "hypr/hyprland.lua"], ARTIFACTS / "hyprland.log", env=launch))

        def identify():
            instances = json.loads(command("hyprctl", "-j", "instances").stdout)
            assert all(item["pid"] == self.hypr.pid for item in instances), "Unexpected compositor instance"
            return next((item for item in instances if item["pid"] == self.hypr.pid), None)

        instance = self.wait(identify, "isolated compositor IPC", timeout=30 if self.low_effects else 15)
        self.env["HYPRLAND_INSTANCE_SIGNATURE"] = instance["instance"]
        self.env["WAYLAND_DISPLAY"] = instance["wl_socket"]
        ipc_path = RUNTIME / "hypr" / instance["instance"] / ".socket2.sock"
        self.wait(lambda: ipc_path.is_socket(), "Hyprland event socket")
        event_stream = self.generation.enter_context(socket.socket(socket.AF_UNIX))
        event_stream.connect(str(ipc_path))
        event_stream.setblocking(False)
        self.event_stream = event_stream
        self.event_buffer = b""
        self.events = []
        if primary:
            self.output(True, PRIMARY)
        self.wait_shell()
        errors = self.hyprctl("configerrors")
        assert not errors, f"Hyprland config errors: {errors}"
        if self.low_effects:
            options = ("animations:enabled", "decoration:blur:enabled", "decoration:shadow:enabled",
                       "decoration:glow:enabled", "decoration:rounding",
                       "decoration:dim_modal", "decoration:dim_inactive",
                       "decoration:dim_special", "decoration:dim_around")
            effective = {}
            for option in options:
                result = json.loads(self.hyprctl("-j", "getoption", option))
                effective[option] = result.get("bool", result.get("int", result.get("float")))
            (ARTIFACTS / "compositor-effects.json").write_text(json.dumps(effective, indent=2))
            assert all(value == 0 for value in effective.values()), f"CI effects are still enabled: {effective}"
        self.driver = self.generation.enter_context(process(
            [HELPER, "driver"], ARTIFACTS / "input.log", env=self.env, driven=True))
        self.ack("ready")
        self.capture(PRIMARY, retain=True)

    def wait_shell(self):
        def identify():
            entries = self.shell_instances()
            assert len(entries) <= 1, f"Unexpected shell instances: {entries}"
            if not entries:
                return False
            self.shell = int(entries[0]["pid"])
            return self.snapshot().get("configReady")
        self.wait(identify, "Quickshell IPC and config", timeout=45 if self.low_effects else 20)

    def shell_instances(self):
        output = self.run("qs", "list", "-j", "-c", "ii").stdout.strip()
        if not output or output.startswith(b"No running instances"):
            return []
        return json.loads(output)

    def stop_shell(self):
        if self.shell is not None:
            previous = self.shell
            os.kill(previous, signal.SIGTERM)
            self.wait(lambda: not self.shell_instances(), "previous Quickshell instance to stop")
            self.shell = None

    def start_shell(self, software=False, signature=None):
        env = dict(self.env, II_TEST_PROBE="1")
        if software:
            env["QT_QUICK_BACKEND"] = "software"
        if signature:
            env["HYPRLAND_INSTANCE_SIGNATURE"] = signature
        self.generation.enter_context(process(
            ["/usr/bin/qs", "-c", "ii"], ARTIFACTS / "quickshell.log", env=env))
        self.wait_shell()

    def restart_shell(self, software=False):
        self.stop_shell()
        self.start_shell(software)
        self.layer("bar")

    def replay_ipc(self):
        events = RUNTIME / "hypr" / "test-event-stream"
        events.mkdir()
        real = RUNTIME / "hypr" / self.env["HYPRLAND_INSTANCE_SIGNATURE"]
        (events / ".socket.sock").symlink_to(real / ".socket.sock")
        self.stop_shell()
        with socket.socket(socket.AF_UNIX) as server:
            server.bind(str(events / ".socket2.sock"))
            server.listen(1)
            server.settimeout(4)
            self.start_shell(signature=events.name)
            with server.accept()[0] as stream:
                stream.sendall(b"custom>>ii-test:frag")
                assert self.snapshot()["ipcMarkers"] == [], "Partial event was dispatched"
                stream.sendall(b"mented\ncustom>>ii-test:2\ncustom>>ii-test:2\n"
                               b"closewindow>>000000\nmonitorremoved>>II-missing\n"
                               b"fixture-unknown>>\ncustom>>ii-test:1\n")
                expected = ["ii-test:fragmented", "ii-test:2", "ii-test:2", "ii-test:1"]
                self.wait(lambda: self.snapshot()["ipcMarkers"] == expected, "fragmented and reordered IPC fixture events")
        assert self.snapshot()["configReady"], "Event stream disconnect disabled Quickshell IPC"
        shutil.rmtree(events)
        self.restart_shell()
        self.verify_input("PostIPCInput")

    def close(self):
        self.windows.clear()
        self.generation.close()
        self.event_stream = self.hypr = self.shell = self.driver = None

    def ack(self, expected):
        with selectors.DefaultSelector() as selector:
            selector.register(self.driver.stdout, selectors.EVENT_READ)
            if not selector.select(3):
                raise AssertionError(f"Virtual input did not acknowledge {expected}")
            reply = self.driver.stdout.readline().decode(errors="replace").strip()
        assert reply == expected, f"Virtual input returned {reply!r}, expected {expected!r}"

    def input(self, *lines):
        self.driver.stdin.write(("\n".join((*lines, "sync")) + "\n").encode())
        self.driver.stdin.flush()
        self.ack("ok")

    def monitors(self):
        return self.state("monitors")

    def output(self, attach, name=SECONDARY):
        operation = "create headless" if attach else "remove"
        request = f"/output {operation} {name}"
        path = RUNTIME / "hypr" / self.env["HYPRLAND_INSTANCE_SIGNATURE"] / ".socket.sock"
        with socket.socket(socket.AF_UNIX) as control:
            control.settimeout(20 if self.low_effects else 5)
            control.connect(str(path))
            control.sendall(request.encode())
            with control.makefile("rb") as response:
                reply = response.read().decode().strip()
        assert reply == "ok", f"Hyprland refused {request}: {reply}"

        def state():
            monitors = self.monitors()
            return monitors if any(item["name"] == name for item in monitors) == attach else None
        return self.wait(state, f"{name} attached={attach}")

    def move(self, x, y, monitors=None):
        outputs = monitors or self.monitors()
        left, top = min(m["x"] for m in outputs), min(m["y"] for m in outputs)
        width, height = max(m["x"] + round(m["width"] / m["scale"]) for m in outputs) - left, max(
            m["y"] + round(m["height"] / m["scale"]) for m in outputs) - top
        return f"move {max(0, min(width - 1, x - left))} {max(0, min(height - 1, y - top))} {width} {height}"

    def click(self, x, y):
        self.input(self.move(x, y), "button 272 1", "button 272 0")

    def chord(self, *keys):
        self.input(*(f"key {key} {pressed}" for pressed, codes in ((1, keys), (0, reversed(keys))) for key in codes))

    def layer_state(self):
        return dict(self.state("layers"))

    def layers(self, name):
        return [(output, item) for output, layers in self.layer_state().items() for level in layers["levels"].values()
                for item in level if item["namespace"] == f"quickshell:{name}"]

    def layer(self, name, visible=True):
        return self.wait(lambda: (self.layers(name) or False) if visible else not self.layers(name),
                         f"{name} layer visible={visible}")

    def read_events(self):
        if self.event_stream is None:
            return
        try:
            data = self.event_stream.recv(65536)
        except BlockingIOError:
            return
        if not data:
            return
        lines = (self.event_buffer + data).split(b"\n")
        self.event_buffer = lines.pop()
        self.events = (self.events + [line.decode(errors="replace") for line in lines])[-1000:]
        if not self.event_file.exists() or self.event_file.stat().st_size < LOG_LIMIT:
            with self.event_file.open("ab") as log:
                log.write(data)

    def clear_events(self):
        self.read_events()
        self.events.clear()

    def event(self, prefix, predicate=lambda _: True):
        return self.wait(lambda: next((line for line in reversed(self.events)
                                      if line.startswith(prefix + ">>") and predicate(line)), None),
                         f"Hyprland {prefix} event")

    def fixture(self, title):
        log = ARTIFACTS / f"client-{title}.log"
        context = self.generation.enter_context(ExitStack())
        context.enter_context(process([HELPER, "fixture", title], log, env=self.env))
        self.windows[title] = context
        return self.wait(lambda: next((client for client in self.state("clients") if client["title"] == title), None),
                         f"window {title}")

    def close_fixture(self, title):
        self.windows.pop(title).close()
        self.wait(lambda: all(client["title"] != title for client in self.state("clients")), f"{title} to close")

    def capture(self, output=PRIMARY, retain=False):
        data = command("grim", "-s", "1", "-t", "ppm", "-o", output, "-", env=self.env).stdout
        frame = ppm(data)
        if retain:
            (ARTIFACTS / f"frame-{self.frame_count % 12:02}.ppm").write_bytes(data)
            self.frame_count += 1
        return frame

    def verify_input(self, title="InputCheck"):
        log = ARTIFACTS / f"client-{title}.log"
        offset = log.stat().st_size if log.exists() else 0
        window = self.fixture(title)
        midpoint = [position + size // 2 for position, size in zip(window["at"], window["size"])]
        self.input(self.move(midpoint[0] - 20, midpoint[1]))
        self.wait(lambda: "pointer enter" in log.read_text()[offset:], "pointer enters fixture")
        self.click(*midpoint)
        self.chord(30)
        self.wait(lambda: all(event in log.read_text()[offset:] for event in ("key 30 1", "button 272 1", "keyboard enter")),
                  "fixture receives keyboard, pointer, and focus")
        self.close_fixture(title)

    def descriptor_snapshot(self):
        process = Path(f"/proc/{self.shell}")
        descriptors = {}
        for descriptor in (process / "fd").iterdir():
            try:
                target = str(descriptor.readlink())
                info = (process / "fdinfo" / descriptor.name).read_text()
            except FileNotFoundError:
                continue
            descriptors[descriptor.name] = {"target": target, "info": info}
        return descriptors

    def resources_snapshot(self):
        status = Path(f"/proc/{self.shell}/status").read_text()
        rss = int(re.search(r"^VmRSS:\s+(\d+)", status, re.M)[1])
        fds = sum(1 for _ in Path(f"/proc/{self.shell}/fd").iterdir())
        children = Path(f"/proc/{self.shell}/task/{self.shell}/children").read_text().split()
        layers = sum(len(items) for output in self.layer_state().values() for items in output["levels"].values())
        return rss, fds, len(children), layers

    def diagnostics(self):
        crashes = Path("/home/test/.cache/quickshell/crashes")
        if crashes.is_dir():
            shutil.copytree(crashes, ARTIFACTS / "quickshell-crashes", dirs_exist_ok=True)
        if not self.env.get("HYPRLAND_INSTANCE_SIGNATURE"):
            return
        try:
            summary = {name: self.state(name) for name in ("clients", "layers", "monitors", "workspaces")}
            (ARTIFACTS / "failure-state.json").write_text(json.dumps(summary, indent=2))
            self.capture(retain=True)
            (ARTIFACTS / "probe-state.json").write_text(json.dumps(self.snapshot(), indent=2))
        except Exception as error:
            print(f"Diagnostics unavailable: {error}", file=sys.stderr)


def interrupted(signum, _frame):
    raise SystemExit(128 + signum)


def main():
    case, seed, duration = sys.argv[1:]
    isolation()
    if units(case):
        return
    with ExitStack() as stack:
        session = Session(stack)
        try:
            session.install()
            if case not in SMOKE:
                session.config({"lock": {"useHyprlock": True}})
            if case == "drawers":
                session.config({"bar": {"layout": {"left": [["resources"]], "center": [["clock"]], "right": []},
                                        "tooltips": {"clickToShow": True}}})
            session.start_services()
            manifest = {
                name: command(name, "--version", check=False).stdout.decode(errors="replace").strip()
                for name in ("Hyprland", "qs", "pipewire")
            }
            manifest["kernel"] = os.uname().release
            manifest["renderNodes"] = [node.name for node in Path("/dev/dri").glob("renderD*")]
            (ARTIFACTS / "versions.json").write_text(json.dumps(manifest, indent=2))
            session.start()
            if case != "onboarding":
                session.layer("onboarding")
                session.ipc("onboarding", "finish")
                session.layer("onboarding", False)
                session.verify_input()
            if session.render:
                session.wait(lambda: any(w["opengl"] for w in session.snapshot()["wallpapers"]), "Qt OpenGL backend")
            if case in SMOKE:
                SMOKE[case](session)
                if session.render and case == "drawers":
                    fixture = SHELL / "bar_drawer_reopen.qml"
                    shutil.copyfile(DOTFILES / "quickshell/ii/tests" / fixture.name, fixture)
                    command("qs", "-p", fixture, env=dict(session.env, QSG_FIXED_ANIMATION_STEP="1"), timeout=30)
                if session.render and case == "wallpaper":
                    result = session.run("/usr/lib/qt6/bin/qmltestrunner", "-input",
                                         DOTFILES / "quickshell/ii/tests/tst_wallpapertransition.qml",
                                         check=False, timeout=60)
                    print(result.stdout.decode(errors="replace"))
                    assert result.returncode == 0, result.stderr.decode(errors="replace")
                    assert b", 0 skipped," in result.stdout, "Wallpaper transition tests were skipped"
            else:
                replay = ROOT / "replay.jsonl"
                if replay.exists():
                    profile, trace = load_trace(replay)
                else:
                    profile, trace = ("single" if case == "stress-single" else "dual"), None
                stress(session, profile, int(seed), int(duration), trace)
            session.snapshot()
            check_qml(case, ARTIFACTS)
            commands = ARTIFACTS / "commands.log"
            if commands.exists():
                assert "NaN%" not in commands.read_text(), "Invalid brightness command"
        except (Exception, SystemExit):
            session.diagnostics()
            raise


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        main()
    except AssertionError as error:
        (ARTIFACTS / "assertion.txt").write_text(str(error))
        raise
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Test harness error: {error}")
