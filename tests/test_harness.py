import itertools
import json
from argparse import Namespace
from pathlib import Path
import os
import subprocess
import tempfile
import time
import unittest

from run import cases, execute, FIXED_SEEDS
from scenarios import generate, load_trace, rgba_png
from session import check_qml, ppm


class HarnessTests(unittest.TestCase):
    def test_ci_profile_keeps_functional_and_stress_cases(self):
        args = Namespace(suite="all", case=None, seed=None, replay=None, soak_seconds=None, profile="ci")
        selected = cases(args)
        self.assertIn(("wallpaper", None, 0), selected)
        self.assertIn(("drawers", None, 0), selected)
        self.assertNotIn(("wallpaper-software", None, 0), selected)
        self.assertEqual(tuple(seed for name, seed, _ in selected if name.startswith("stress-")), FIXED_SEEDS)
        self.assertIn(("soak", FIXED_SEEDS[0], 1800), selected)
        args.suite = "render"
        self.assertEqual([case for case, _, _ in cases(args)], ["windows", "drawers", "wallpaper"])

    def test_qml_errors_fail_the_case(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            log = path / "quickshell.log"
            log.write_text("Config.qml[78:9]: Failed to deserialize json: unterminated object\n")
            check_qml("restart", path)
            with self.assertRaisesRegex(AssertionError, "deserialize"):
                check_qml("panels", path)
            for message in ("Binding loop detected", "Unable to assign double to int", "ReferenceError: windowData",
                            "WARN scene: @modules/settings/system/InputConfig.qml[11:5]: KeyboardLayouts is not a type"):
                with self.subTest(message=message):
                    (path / "settings.log").write_text(message)
                    with self.assertRaisesRegex(AssertionError, "settings.log"):
                        check_qml("restart", path)
                    self.assertIn(message, (path / "qml-errors.log").read_text())

    def test_seed_and_trace_replay(self):
        actions = list(itertools.islice(generate("dual", 42), 2000))
        self.assertEqual(actions, list(itertools.islice(generate("dual", 42), 2000)))
        self.assertNotEqual(actions, list(itertools.islice(generate("dual", 17), 2000)))
        self.assertTrue(any(action[0] == "output" for action in actions))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.jsonl"
            path.write_text("\n".join(map(json.dumps, [{"version": 1, "profile": "dual"}, *actions])))
            self.assertEqual(load_trace(path), ("dual", actions))

    def test_invalid_trace_actions_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.jsonl"
            for record in (["bad-ipc", True, 0], ["pointer", 16, 0], ["output", 0, 0], ["notify", 0, 51], ["exec", 0, 0]):
                path.write_text('{"version":1,"profile":"single"}\n' + json.dumps(record))
                with self.subTest(record=record), self.assertRaises(ValueError):
                    load_trace(path)

    def test_ppm_preserves_leading_whitespace_valued_pixels(self):
        width, height, pixel = ppm(b"P6\n2 1\n255\n\x0a\x20\xff\xff\x00\x00")
        self.assertEqual((width, height), (2, 1))
        self.assertEqual(pixel(0, 0), (10, 32, 255))
        self.assertEqual(pixel(1, 0), (255, 0, 0))
        with self.assertRaises(RuntimeError):
            ppm(b"P6 1 1 255\n\0")

    def test_rgba_fixture_keeps_alpha(self):
        import zlib

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.png"
            rgba_png(path, 1, 1, lambda _x, _y: (255, 2, 3, 0))
            png = path.read_bytes()
            self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
            length = int.from_bytes(png[33:37], byteorder="big")
            self.assertEqual(zlib.decompress(png[41:41 + length]), b"\0\xff\x02\x03\0")

    def test_deadline_reaps_detached_process(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            script = """
import os, time
if os.fork() == 0:
    os.setsid()
    with open('/work/heartbeat', 'wb', buffering=0) as stream:
        while True:
            stream.write(b'.')
            time.sleep(0.02)
else:
    time.sleep(60)
"""
            command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
                       "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev",
                       "--bind", directory, "/work"]
            for name in ("/bin", "/lib", "/lib64"):
                if Path(name).is_symlink():
                    command.extend(("--symlink", os.readlink(name), name))
                elif Path(name).is_dir():
                    command.extend(("--ro-bind", name, name))
            command.extend(("/usr/bin/python3", "-B", "-c", script))
            with self.assertRaisesRegex(RuntimeError, "exceeded"):
                execute(command, 1, path / "runner.log")
            heartbeat = path / "heartbeat"
            finished_at = heartbeat.stat().st_size
            self.assertGreater(finished_at, 0)
            time.sleep(0.1)
            self.assertEqual(heartbeat.stat().st_size, finished_at)
