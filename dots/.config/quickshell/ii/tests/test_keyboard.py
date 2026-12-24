import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/hyprland"))
import keyboard


class KeyboardTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = directory / "shell.lua"
        self.login = directory / "keyboard.conf"
        self.enterContext(patch.multiple(keyboard, SETTINGS=self.file, LOGIN=self.login, HELPERS=()))
        self.enterContext(patch.object(keyboard.time, "sleep"))
        self.device = dict(layout="us,ru", variant=",", options="compose:ralt,grp:caps_toggle", active_layout_index=1)
        self.previous = keyboard.state(self.device)
        self.binds = []
        self.enterContext(patch.object(keyboard, "hypr", self.hypr))

    def hypr(self, *args):
        if args == ("-j", "devices"):
            return json.dumps({"keyboards": [dict(main=True, **self.device)]})
        if args == ("-j", "binds"):
            return json.dumps(self.binds)
        if args[:2] == ("switchxkblayout", "all"):
            self.device["active_layout_index"] = int(args[2])
        elif args not in (("reload",), ("configerrors",)):
            self.fail(args)
        return ""

    def test_variants_and_options(self):
        self.assertEqual(self.previous, dict(rows=["us", "ru"], switchKey="grp:caps_toggle", options=["compose:ralt"]))
        rows = ["de:nodeadkeys", "us", "us:dvorak", "ru"]
        params, key = keyboard.parameters(rows, "grp:alt_shift_toggle", self.previous["options"])
        self.assertEqual(params, dict(layout="de,us,us,ru", variant="nodeadkeys,,dvorak,", options="compose:ralt,grp:alt_shift_toggle"))
        self.assertEqual(key, "")
        self.assertEqual(keyboard.state(params)["rows"], rows)
        self.assertEqual(keyboard.key_names()[45], "K")
        self.assertEqual(keyboard.check(rows, "Ctrl+Alt+code:45"), {})

    def test_reject_invalid_settings_before_writing(self):
        for rows, key in [([], ""), (["us", "us"], ""), (["de:phonetic"], ""),
                          (["us", "ru", "de", "fr", "it"], ""), (["us"], "grp:fake"),
                          (["us"], "code:55"), (["us"], "Alt+code:0"), (["us"], 'Ctrl+code:55"')]:
            with self.subTest(rows=rows, key=key), self.assertRaises(ValueError):
                keyboard.apply(self.previous, rows, key)
        self.assertFalse(self.file.exists())

    def test_symbol_and_keycode_conflicts(self):
        for key, mask, symbol, code in [("Super+code:55", 64, "V", 0), ("Ctrl+Alt+code:45", 12, "", 45),
                                        ("grp:ctrl_shift_toggle", 4, "Shift_L", 0), ("grp:caps_toggle", 0, "Caps_Lock", 0)]:
            with self.subTest(key=key):
                self.binds = [dict(key=symbol, keycode=code, modmask=mask, description="Other")]
                self.assertEqual(keyboard.apply(self.previous, ["ru", "us"], key), dict(error="conflict", detail="Other"))
                self.binds[0]["description"] = "Keyboard: Switch layout"
                self.assertEqual(keyboard.check(["ru", "us"], key), {})
        self.assertFalse(self.file.exists())

    def test_replace_only_managed_settings(self):
        other = 'hl.config({input={repeat_rate=35}})\nhl.bind("Super+X", action)'
        self.file.write_text(other)
        with patch.object(keyboard, "verify") as verify:
            result = keyboard.apply(self.previous, ["ru:phonetic", "us"], "Ctrl+Alt+code:45")
            verify.assert_called_once_with(dict(layout="ru,us", variant="phonetic,", options="compose:ralt"), "Ctrl+Alt+code:45")
            self.assertIn("locked = true", self.file.read_text())
            self.device.update(verify.call_args.args[0])
            self.assertEqual(keyboard.state(), result["current"])
            keyboard.apply(result["current"], ["us", "de"], "grp:alt_shift_toggle")
            self.assertEqual(self.file.read_text(), other + '\n'
                             'hl.config({input={kb_layout="us,de"}})\n'
                             'hl.config({input={kb_variant=","}})\n'
                             'hl.config({input={kb_options="compose:ralt,grp:alt_shift_toggle"}})\n')

    def test_lock_binding_must_be_effective(self):
        params, key = keyboard.parameters(["us", "ru"], "Ctrl+Alt+code:45", [])
        self.device.update(params)
        self.binds = [dict(description="Keyboard: Switch layout", keycode=45, modmask=12, locked=False)]
        with self.assertRaisesRegex(ValueError, "reload"):
            keyboard.verify(params, key)
        self.binds[0]["locked"] = True
        keyboard.verify(params, key)
        self.assertEqual(self.device["active_layout_index"], 0)

    def test_failed_reload_restores_file_and_active_layout(self):
        for before in (None, "other()\n"):
            if before is not None:
                self.file.write_text(before)
            self.assertEqual(keyboard.apply(self.previous, ["de"], ""), dict(error="reload"))
            self.assertEqual(self.file.read_text() if self.file.exists() else None, before)
            self.assertEqual(self.device["active_layout_index"], 1)

    def test_incomplete_reload_response_restores_symlink_target(self):
        target = self.file.with_name("dotfiles.lua")
        target.write_text("other()\n")
        self.file.symlink_to(target)
        with patch.object(keyboard, "verify", side_effect=[KeyError("locked"), None]) as verify:
            self.assertEqual(keyboard.apply(self.previous, ["de"], ""), dict(error="reload"))
            self.assertEqual(verify.call_args.args[-1], 1)
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(target.read_text(), "other()\n")

    def test_do_not_overwrite_concurrent_edits(self):
        def changed(*args):
            self.file.write_text("external()\n")
            raise ValueError("reload")

        stale = dict(self.previous, rows=["de"])
        self.assertEqual(keyboard.apply(stale, ["us"], ""), dict(error="stale"))
        self.assertFalse(self.file.exists())
        with patch.object(keyboard, "verify", changed):
            self.assertEqual(keyboard.apply(self.previous, ["us"], ""), dict(error="stale"))
        self.assertEqual(self.file.read_text(), "external()\n")

    def test_cancelled_login_sync_is_retryable(self):
        helper = self.login.with_name("helper")
        helper.touch()
        with patch.object(keyboard, "HELPERS", (helper,)), patch.object(keyboard.subprocess, "run") as run:
            run.side_effect = keyboard.subprocess.CalledProcessError(126, "pkexec")
            self.assertEqual(keyboard.sync(self.previous), dict(error="login"))
            run.side_effect = None
            self.assertEqual(keyboard.sync(self.previous), {})
            self.assertEqual(run.call_args.args[0], ["pkexec", str(helper), json.dumps([["us", "ru"], self.device["options"], ""])])
            self.login.write_text('"XkbLayout" "us,ru"\n"XkbVariant" ","\n"XkbOptions" "compose:ralt,grp:caps_toggle"\n"Shortcut" ""\n')
            self.assertEqual(keyboard.sync(self.previous), {})
            self.assertEqual(run.call_count, 2)
