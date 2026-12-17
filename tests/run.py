import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import shlex
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from scenarios import SMOKE, load_trace


ROOT = Path(__file__).resolve().parents[1]
FIXED_SEEDS = (3, 17, 42, 137, 256, 511, 1024, 2027)
UNITS = ("python", "lyrics", "wallpaper-rotation", "greeter", "harness")
STRESS = ("stress-single", "stress-dual", "soak")


def arguments():
    parser = argparse.ArgumentParser(description="Run Illogical Impulse tests in an isolated session",
                                     epilog="Use ./test.sh --ci to boot a disposable QEMU guest.")
    parser.add_argument("--profile", choices=["visual", "ci"], default="visual",
                        help="visual checks or functional checks with compositor effects disabled")
    parser.add_argument("--suite", choices=["unit", "smoke", "stress", "render", "all"], default="all")
    parser.add_argument("--case", choices=(*UNITS, *SMOKE, *STRESS))
    parser.add_argument("--seed", type=int, help="run one stress seed")
    parser.add_argument("--replay", type=Path, help="replay an actions.jsonl artifact")
    parser.add_argument("--artifacts", type=Path, help="directory in which to create a private results folder")
    parser.add_argument("--soak-seconds", type=int, help="duration of the soak case (default 1800)")
    args = parser.parse_args()
    if args.suite == "render" and (args.case or args.seed is not None or args.soak_seconds is not None):
        parser.error("--suite render runs the fixed rendering cases")
    if args.replay and (args.case or args.seed is not None or args.soak_seconds is not None or args.suite != "all"):
        parser.error("--replay cannot be combined with suite, case, seed or soak options")
    if args.seed is not None and (not 0 <= args.seed < 2**64 or args.suite in ("unit", "smoke", "all") and not args.case):
        parser.error("--seed requires --suite stress or a stress case and an unsigned 64-bit seed")
    if args.seed is not None and args.case and args.case not in STRESS:
        parser.error("--seed requires a stress case")
    if args.soak_seconds is not None and (args.soak_seconds < 1 or args.case not in (None, "soak") or args.suite in ("unit", "smoke")):
        parser.error("--soak-seconds requires the soak case and a positive duration")
    return args


def cases(args):
    if args.suite == "render":
        return [(name, None, 0) for name in ("windows", "drawers", "wallpaper")]
    if args.replay:
        profile, _ = load_trace(args.replay)
        return [(f"stress-{profile}", None, 0)]
    if args.case and args.case not in STRESS:
        return [(args.case, None, 0)]
    selected = []
    if not args.case and args.suite in ("unit", "all"):
        selected.extend((case, None, 0) for case in UNITS)
    if not args.case and args.suite in ("smoke", "all"):
        selected.extend((case, None, 0) for case in SMOKE if args.profile == "visual" or case != "wallpaper-software")
    if args.case in STRESS or args.suite in ("stress", "all"):
        if args.case != "soak":
            seeds = FIXED_SEEDS if args.seed is None else (args.seed,)
            selected.extend((args.case or f"stress-{'dual' if index % 2 else 'single'}", seed, 0)
                            for index, seed in enumerate(seeds))
        if args.case == "soak" or (not args.case and args.seed is None):
            selected.append(("soak", args.seed if args.seed is not None else FIXED_SEEDS[0], args.soak_seconds or 1800))
    return selected


def stage(source):
    source.mkdir()
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--recurse-submodules", "--", "dots"], cwd=ROOT)
    probe = b"dots/.config/quickshell/ii/modules/common/TestProbe.qml"
    for item in dict.fromkeys([*tracked.split(b"\0"), probe]):
        if not item:
            continue
        path = Path(os.fsdecode(item))
        original = ROOT / path
        if original.is_dir() and not original.is_symlink():
            raise RuntimeError(f"Initialize the submodule at {path}")
        if original.is_file() or original.is_symlink():
            target = source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, target, follow_symlinks=False)
    shutil.copytree(ROOT / "tests", source / "tests", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))


def build_helper(tests, output):
    protocols = tests / "protocols"
    xdg_root = subprocess.check_output(["pkg-config", "--variable=pkgdatadir", "wayland-protocols"], text=True).strip()
    schemas = [*sorted(protocols.glob("*.xml")), Path(xdg_root) / "stable/xdg-shell/xdg-shell.xml"]
    generated = []
    for schema in schemas:
        header, code = output.parent / (schema.stem + ".h"), output.parent / (schema.stem + ".c")
        for mode, dest in (("client-header", header), ("private-code", code)):
            subprocess.run(["wayland-scanner", mode, schema, dest], check=True, timeout=15)
        generated.append(code)
    flags = subprocess.check_output(["pkg-config", "--cflags", "--libs", "wayland-client", "xkbcommon"], text=True).split()
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-I", output.parent,
                    tests / "wayland.c", *generated, "-o", output, *flags], check=True, timeout=30)


def graphics(profile):
    required = ("Hyprland", "hyprctl", "qs", "grim", "wayland-scanner", "cc", "pkg-config", "dbus-run-session",
                "notify-send", "wl-copy", "wl-paste", "cliphist", "pipewire", "pipewire-pulse", "wireplumber", "wpctl",
                "ffmpeg", "gdbus", "pactl")
    missing = [command for command in required if shutil.which(command, path="/usr/bin:/bin") is None]
    if missing:
        raise RuntimeError("Missing graphics test commands: " + ", ".join(missing))
    seat = os.getenv("II_TEST_VM_SEAT")
    vkms_seat = os.getenv("II_TEST_VKMS_SEAT")
    if profile == "ci" and vkms_seat:
        seat = Path(vkms_seat).resolve(strict=True)
        cards = sorted(node for node in Path("/dev/dri").glob("card[0-9]*")
                       if "vkms" in {(Path("/sys/class/drm") / node.name / "device").resolve().name,
                                     (Path("/sys/class/drm") / node.name / "device/driver").resolve().name})
        if not seat.is_socket() or not cards or not all(stat.S_ISCHR(node.stat().st_mode) for node in cards):
            raise RuntimeError("The container must provide seatd and a VKMS DRM card")
        return None, cards, seat
    if profile == "ci" and seat:
        vm = subprocess.run(["systemd-detect-virt", "--vm"], capture_output=True, text=True, timeout=5)
        if vm.returncode or vm.stdout.strip() not in ("qemu", "kvm"):
            raise RuntimeError("Direct DRM tests require a QEMU guest")
        seat = Path(seat).resolve(strict=True)
        nodes = sorted(node for node in Path("/dev/dri").glob("*")
                       if any(driver.resolve().name == "virtio_gpu"
                              for driver in (Path("/sys/class/drm") / node.name / "device").glob("virtio*/driver")))
        cards = [node for node in nodes if node.name.startswith("card")]
        if not seat.is_socket() or not cards:
            raise RuntimeError("The QEMU guest must provide seatd and a virtio-gpu DRM card")
        if not all(stat.S_ISCHR(node.stat().st_mode) for node in nodes):
            raise RuntimeError("Invalid DRM device in the QEMU guest")
        return None, nodes, seat
    parent = os.getenv("II_TEST_PARENT_SOCKET")
    if not parent or not Path(parent).is_absolute():
        raise RuntimeError("Set II_TEST_PARENT_SOCKET to the absolute Wayland socket of a dedicated parent compositor")
    parent = Path(parent).resolve(strict=True)
    if not stat.S_ISSOCK(parent.stat().st_mode):
        raise RuntimeError("II_TEST_PARENT_SOCKET must be a Wayland socket")
    display = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
    current = Path(os.getenv("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / display
    if current.exists() and parent.samefile(current):
        raise RuntimeError("II_TEST_PARENT_SOCKET points to the current desktop; use a dedicated parent compositor")
    nodes = sorted(Path("/dev/dri").glob("renderD*"))
    if not nodes or not all(stat.S_ISCHR(node.stat().st_mode) for node in nodes):
        raise RuntimeError("A DRM render node is required for nested Hyprland")
    return parent, nodes, None


def sandbox(source, report, sentinel, abstract, parent=None, nodes=(), helper=None, seat=None, profile="visual"):
    uid = os.getuid()
    passwd = source.parent / "passwd"
    group = source.parent / "group"
    passwd.write_text(f"test:x:{uid}:{os.getgid()}:Test User:/home/test:/bin/bash\n")
    group.write_text(f"test:x:{os.getgid()}:\n")
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("Bubblewrap is required")
    cmd = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
           "--clearenv", "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--tmpfs", "/run", "--tmpfs", "/var", "--tmpfs", "/etc",
           "--ro-bind", str(passwd), "/etc/passwd", "--ro-bind", str(group), "/etc/group",
           "--dir", "/home/test", "--perms", "0700", "--dir", f"/run/user/{uid}",
           "--ro-bind", str(source), "/src", "--bind", str(report), "/artifacts", "--chdir", "/src"]
    for path in ("/bin", "/sbin", "/lib", "/lib64"):
        if Path(path).is_symlink():
            cmd.extend(("--symlink", os.readlink(path), path))
        elif Path(path).is_dir():
            cmd.extend(("--ro-bind", path, path))
    for path in ("/etc/fonts", "/etc/glvnd", "/etc/ld.so.cache", "/etc/ssl/certs", "/etc/pam.d",
                 "/etc/os-release", "/etc/mime.types", "/etc/OpenCL/vendors"):
        cmd.extend(("--ro-bind-try", path, path))
    if Path("/usr/share/applications").is_dir():
        cmd.extend(("--tmpfs", "/usr/share/applications"))
    env = {"HOME": "/home/test", "PATH": "/home/test/bin:/usr/bin:/bin", "LANG": "C.UTF-8",
           "USER": "test", "LOGNAME": "test", "XDG_RUNTIME_DIR": f"/run/user/{uid}", "XDG_CONFIG_HOME": "/home/test/.config",
           "XDG_DATA_HOME": "/home/test/.local/share", "XDG_STATE_HOME": "/home/test/.local/state",
           "XDG_CACHE_HOME": "/home/test/.cache", "XDG_CONFIG_DIRS": "/etc/xdg",
           "XDG_DATA_DIRS": "/home/test/.local/share", "PYTHONDONTWRITEBYTECODE": "1",
           "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/run/no-system-bus", "II_TEST_HOST_SOCKET": str(sentinel),
           "II_TEST_PROFILE": profile,
           "II_TEST_HOST_ABSTRACT": abstract, "II_TEST_HOST_PID_NS": os.readlink("/proc/self/ns/pid"),
           "II_TEST_HOST_NET_NS": os.readlink("/proc/self/ns/net"), "II_TEST_HOST_PTS": str(os.stat("/dev/pts").st_dev)}
    for key, value in env.items():
        cmd.extend(("--setenv", key, value))
    if helper:
        cmd.extend(("--ro-bind", str(helper), "/run/wayland-helper"))
        if parent:
            cmd.extend(("--ro-bind", str(parent), "/run/parent-wayland"))
        if seat:
            cmd.extend(("--ro-bind", str(seat), "/run/seatd.sock", "--setenv", "SEATD_SOCK", "/run/seatd.sock",
                        "--setenv", "LIBSEAT_BACKEND", "seatd", "--setenv", "AQ_DRM_DEVICES",
                        ":".join(str(node) for node in nodes if node.name.startswith("card"))))
        for node in nodes:
            cmd.extend(("--dev-bind", str(node), str(node)))
        cmd.extend(("--ro-bind-try", "/sys/dev/char", "/sys/dev/char",
                    "--ro-bind-try", "/sys/devices", "/sys/devices",
                    "--ro-bind-try", "/sys/class/drm", "/sys/class/drm"))
    return cmd


def execute(cmd, timeout, log):
    with log.open("wb") as stream:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            return proc.wait(timeout)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(f"Case exceeded {timeout} seconds") from error
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def main():
    args = arguments()
    selected = cases(args)
    if os.getuid() == 0:
        raise RuntimeError("Run as an unprivileged user")
    if args.artifacts:
        args.artifacts.mkdir(parents=True, exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix="ii-test-", dir=args.artifacts)).resolve()
    print(f"Artifacts: {results}", flush=True)
    report = ET.Element("testsuite", name="illogical-impulse")
    failed = False

    def save_report():
        report.set("tests", str(len(report)))
        for label in ("failure", "error"):
            report.set(label + "s", str(len(report.findall("testcase/" + label))))
        ET.ElementTree(report).write(results / "junit.xml", encoding="utf-8", xml_declaration=True)

    try:
        with ExitStack() as stack:
            work = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="ii-work-")))
            source = work / "source"
            stage(source)
            if args.replay:
                shutil.copyfile(args.replay, source / "replay.jsonl")
            sentinel = work / "host.sock"
            abstract = f"ii-test-{work.name}"
            for address in (str(sentinel), "\0" + abstract):
                sock = stack.enter_context(socket.socket(socket.AF_UNIX))
                sock.bind(address)
                sock.listen(1)
            parent = seat = helper = None
            nodes = ()
            for name, seed, duration in selected:
                label = name if seed is None else f"{name}-{seed}"
                case_report = ET.SubElement(report, "testcase", name=label)
                output = results / label
                output.mkdir()
                started = time.monotonic()
                print(f"Running {label}", flush=True)
                try:
                    if name not in UNITS and helper is None:
                        parent, nodes, seat = graphics(args.profile)
                        helper = work / "wayland"
                        build_helper(source / "tests", helper)
                    graphical = name not in UNITS
                    command = sandbox(source, output, sentinel, abstract, parent if graphical else None, nodes,
                                      helper if graphical else None, seat if graphical else None, args.profile)
                    if args.suite == "render":
                        command.extend(("--setenv", "QSG_RHI_BACKEND", "opengl"))
                    if graphical:
                        command.extend(("dbus-run-session", "--"))
                    command.extend(("python3", "-B", "/src/tests/session.py", name, str(seed or 0), str(duration)))
                    budget = 300 if args.profile == "ci" and name in STRESS else 120
                    result = execute(command, duration + budget, output / "runner.log")
                    if result:
                        kind = "failure" if result == 1 and (output / "assertion.txt").is_file() else "error"
                        ET.SubElement(case_report, kind, message=f"Exit {result}; see {label}/runner.log")
                        with (output / "runner.log").open("rb") as log:
                            size = log.seek(0, os.SEEK_END)
                            log.seek(max(0, size - 2048))
                            print(log.read().decode(errors="replace").rstrip(), file=sys.stderr)
                        failed = True
                except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                    ET.SubElement(case_report, "error", message=str(error))
                    print(str(error), file=sys.stderr)
                    failed = True
                    if name not in UNITS and (helper is None or not helper.is_file()):
                        break
                finally:
                    trace = output / "actions.jsonl"
                    replay_hint = output / "replay.txt"
                    if trace.is_file() and not trace.is_symlink() and not replay_hint.exists() and not replay_hint.is_symlink():
                        with replay_hint.open("x") as stream:
                            stream.write(f"./test.sh --replay {shlex.quote(str(trace))}\n")
                    for log in output.glob("*.log"):
                        info = log.lstat()
                        if stat.S_ISREG(info.st_mode) and info.st_size > 8 * 1024 * 1024:
                            descriptor = os.open(log, os.O_RDWR | os.O_NOFOLLOW)
                            with os.fdopen(descriptor, "r+b") as stream:
                                stream.seek(-4 * 1024 * 1024, os.SEEK_END)
                                tail = stream.read()
                                stream.seek(4 * 1024 * 1024)
                                stream.write(b"\n[Middle of log omitted]\n" + tail)
                                stream.truncate()
                    case_report.set("time", f"{time.monotonic() - started:.3f}")
                    save_report()
                print("  FAIL" if len(case_report) else "  PASS", flush=True)
    finally:
        save_report()
    return int(failed)


def interrupt(signum, _frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Test harness error: {error}")
