import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hypr/hyprland/scripts"))
import power_fade


class PowerFadeTest(unittest.TestCase):
    @patch.object(power_fade.time, "sleep")
    def test_restores_original_gamma(self, sleep):
        values = []
        cursor_changes = []

        def hyprctl(*args):
            if args[0] == "-j":
                return '{"bool":false}'
            if args[0] == "eval":
                cursor_changes.append((args[1], len(values)))
                return "ok"
            if len(args) == 2:
                return "62.5"
            values.append(float(args[-1]))
            return "ok"

        with patch.object(power_fade, "hyprctl", hyprctl):
            display = power_fade.Display()
            display.darken()
            display.darken()
            self.assertEqual(values, sorted(values, reverse=True))
            self.assertEqual(values[-1], 0)
            values.clear()
            display.restore()
            self.assertEqual(values, sorted(values))
            self.assertEqual(values[-1], 62.5)
            self.assertEqual(cursor_changes, [
                ("hl.config({cursor = {invisible = true}})", 0),
                ("hl.config({cursor = {invisible = false}})", len(values)),
            ])

    def test_keeps_an_already_hidden_cursor_hidden(self):
        with patch.object(power_fade, "hyprctl", side_effect=["75", '{"bool":true}']), \
             patch.object(power_fade, "fade"), patch.object(power_fade, "set_cursor_hidden") as cursor:
            display = power_fade.Display()
            display.darken()
            display.restore()
            cursor.assert_not_called()

    def test_retries_cursor_restore_after_ipc_error(self):
        display = power_fade.Display()
        display.unhide_cursor = True
        with patch.object(power_fade, "set_cursor_hidden", side_effect=[OSError(), True]):
            display.restore()
            self.assertTrue(display.unhide_cursor)
            display.restore()
            self.assertFalse(display.unhide_cursor)

    def test_waits_for_a_powered_output(self):
        for output, expected in [
            ("[]", False),
            ('[{"dpmsStatus":false,"width":1920,"height":1080}]', False),
            ('[{"dpmsStatus":true,"width":1920,"height":1080}]', True),
        ]:
            with patch.object(power_fade, "hyprctl", return_value=output):
                self.assertEqual(power_fade.output_ready(), expected)

    def test_displayport_panel_can_still_be_asleep_with_dpms_on(self):
        monitor = '[{"name":"DP-2","dpmsStatus":true,"width":3440,"height":1440}]'
        with tempfile.TemporaryDirectory() as directory:
            connector = Path(directory, "card0-DP-2")
            connector.mkdir()
            (connector / "edid").write_bytes(bytes(128))
            with patch.object(power_fade, "Path", return_value=Path(directory)), \
                 patch.object(power_fade, "hyprctl", return_value=monitor), \
                 patch.object(power_fade.subprocess, "run") as probe:
                probe.return_value.returncode = 0
                probe.return_value.stdout = "VCP D6 SNC x04"
                self.assertFalse(power_fade.output_ready())
                probe.return_value.stdout = "VCP D6 SNC x01"
                self.assertTrue(power_fade.output_ready())

    def test_logout_closes_clients_before_exiting(self):
        with patch.object(power_fade, "hyprctl", return_value='[{"pid":-1},{"pid":123}]'), \
             patch.object(power_fade.os, "kill") as kill, patch.object(power_fade.time, "sleep"):
            self.assertEqual(power_fade.logout(["false"]), 1)
            kill.assert_called_once_with(123, power_fade.signal.SIGTERM)


if __name__ == "__main__":
    unittest.main()
