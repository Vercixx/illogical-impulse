import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "resource_sampler", Path(__file__).resolve().parents[1] / "scripts/resources/sample.py"
)
sampler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sampler)


class ResourceSamplerTest(unittest.TestCase):
    def test_cpu_uses_process_identity_and_memory_uses_resident_bytes(self):
        previous = {("104", "1"): ("Old process", 150, 1000), ("105", "4"): ("worker (2)", 10, 1000)}
        current = {("104", "8"): ("New process", 400, 4000), ("105", "4"): ("worker (2)", 160, 1000)}
        with (
            patch.object(sampler, "process_counters", side_effect=[previous, current]),
            patch.object(sampler.os, "sysconf", return_value=100),
            patch.object(sampler.time, "sleep"),
            patch.object(sampler.time, "monotonic", side_effect=[10, 11]),
        ):
            stats = sampler.processes()
        self.assertEqual(stats["cpu"], [{"name": "worker (2)", "value": 150.0}])
        self.assertEqual(stats["memory"][0], {"name": "New process", "value": 4000})

    def test_io_ignores_new_interfaces_and_reset_counters(self):
        previous = ({"wlan0": (120, 100), "vmnet1": (200, 200)}, {"nvme0n1": (512, 512)})
        current = ({"wlan0": (220, 110), "vmnet1": (50, 50), "tun0": (100, 100)}, {"nvme0n1": (512, 1024)})
        with (
            patch.object(sampler, "io_counters", side_effect=[previous, current]),
            patch.object(sampler, "mount_usage", return_value=[]),
            patch.object(sampler.time, "sleep"),
            patch.object(sampler.time, "monotonic", side_effect=[10, 10.5]),
        ):
            stats = sampler.io()
        self.assertEqual(stats["network"], [{"name": "wlan0", "in": 200.0, "out": 20.0}])
        self.assertEqual(stats["disks"], [{"name": "nvme0n1", "in": 0.0, "out": 1024.0}])

    def test_mount_paths_are_decoded_and_remote_mounts_are_skipped(self):
        mounts = (
            "1 0 8:1 / / rw - ext4 /dev/sda1 rw\n"
            "2 1 8:2 / /mount/a\\040b rw - ext4 /dev/sda2 rw\n"
            "3 1 0:42 / /remote rw - nfs host:/export rw"
        )
        disk = SimpleNamespace(f_blocks=10, f_bfree=4, f_frsize=1024)
        with patch.object(sampler, "read", return_value=mounts), patch.object(sampler.os, "statvfs", return_value=disk):
            self.assertEqual(sampler.mount_usage(), [
                {"name": "/", "used": 6144, "total": 10240},
                {"name": "/mount/a b", "used": 6144, "total": 10240},
            ])


if __name__ == "__main__":
    unittest.main()
