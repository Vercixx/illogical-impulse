import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def read(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def number(value):
    try:
        return int(value)
    except ValueError:
        return None


def sensors(device, kind):
    for path in sorted(device.glob(f"{kind}[0-9]*_input")):
        value = number(read(path))
        if value is not None:
            label = read(path.with_name(path.name.replace("_input", "_label")))
            yield label or path.name.split("_")[0], value


def nvidia_gpus():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=pci.bus_id,name,utilization.gpu,temperature.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=1.5, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    gpus = {}
    for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True):
        if len(row) == 6:
            address, name, usage, temp, used, total = row
            used, total = number(used), number(total)
            gpus[address.lower()[-12:]] = {
                "name": name, "usage": number(usage), "temperature": number(temp),
                "used": used * 1048576 if used is not None else None,
                "total": total * 1048576 if total is not None else None,
            }
    return gpus


def hardware():
    monitors = sorted(Path("/sys/class/hwmon").glob("hwmon*"))
    cpu_temps, ssds, fans = [], [], []
    for monitor in monitors:
        driver = read(monitor / "name")
        temps = list(sensors(monitor, "temp"))
        if driver in {"coretemp", "k10temp", "zenpower", "cpu_thermal"}:
            preferred = [value for label, value in temps if label == "Tdie" or label.startswith("Package")]
            cpu_temps.extend(preferred or [value for _, value in temps])
        ssd = driver == "nvme" or (
            driver == "drivetemp"
            and any(read(disk / "queue/rotational") == "0" for disk in monitor.glob("device/block/*"))
        )
        if ssd and temps:
            parent = monitor.resolve().parent
            label = parent.parent.name if parent.name == "hwmon" else parent.name
            ssds.append({"name": f"{label} · {temps[0][0]}", "value": temps[0][1] / 1000})
        fans.extend({"name": f"{driver} · {label}", "value": value} for label, value in sensors(monitor, "fan"))

    if not cpu_temps:
        for zone in Path("/sys/class/thermal").glob("thermal_zone*"):
            if read(zone / "type") in {"x86_pkg_temp", "cpu-thermal", "cpu_thermal"}:
                temperature = number(read(zone / "temp"))
                if temperature is not None:
                    cpu_temps.append(temperature)

    frequencies = [number(read(path)) for path in
                   Path("/sys/devices/system/cpu/cpufreq").glob("policy*/scaling_cur_freq")]
    mhz = [value / 1000 for value in frequencies if value is not None]
    if not mhz:
        mhz = [float(value) for value in re.findall(r"^cpu MHz\s*:\s*([\d.]+)", read(Path("/proc/cpuinfo")), re.M)]

    gpus = {}
    has_nvidia = Path("/proc/driver/nvidia/gpus").is_dir()
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        dev = card / "device"
        vendor = read(dev / "vendor")
        if not vendor or not card.name[4:].isdigit():
            continue
        has_nvidia = has_nvidia or vendor == "0x10de"
        address = dev.resolve().name
        name = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}.get(vendor, card.name)
        temperatures = [value for monitor in dev.glob("hwmon/hwmon*") for _, value in sensors(monitor, "temp")]
        gpus[address] = {
            "name": f"{name} · {address}", "usage": number(read(dev / "gpu_busy_percent")),
            "temperature": temperatures[0] / 1000 if temperatures else None,
            "used": number(read(dev / "mem_info_vram_used")), "total": number(read(dev / "mem_info_vram_total")),
        }
    for address, gpu in (nvidia_gpus() if has_nvidia else {}).items():
        gpus[address] = {**gpus.get(address, {}), **{key: value for key, value in gpu.items() if value is not None}}
    return {
        "processor": {"temperature": max(cpu_temps) / 1000 if cpu_temps else None,
                      "frequency": sum(mhz) / len(mhz) if mhz else None},
        "gpus": list(gpus.values()), "ssds": ssds, "fans": fans,
    }


def process_counters():
    processes = {}
    page_size = os.sysconf("SC_PAGE_SIZE")
    for path in Path("/proc").glob("[0-9]*/stat"):
        raw = read(path)
        name, separator, fields = raw.partition(" (")
        if not separator:
            continue
        command, _, state = fields.rpartition(") ")
        stats = state.split()
        if len(stats) < 22:
            continue
        ticks = int(stats[11]) + int(stats[12])
        processes[(name, stats[19])] = (command, ticks, max(0, int(stats[21])) * page_size)
    return processes


def processes():
    before = process_counters()
    started = time.monotonic()
    time.sleep(0.35)
    after = process_counters()
    ticks_per_sample = os.sysconf("SC_CLK_TCK") * (time.monotonic() - started)
    own_pid = str(os.getpid())
    cpu = [{"name": name, "value": max(0, ticks - before[key][1]) * 100 / ticks_per_sample}
           for key, (name, ticks, _) in after.items() if key in before and key[0] != own_pid]
    memory = [{"name": name, "value": rss} for key, (name, _, rss) in after.items() if rss > 0 and key[0] != own_pid]
    return {kind: sorted(rows, key=lambda row: row["value"], reverse=True)[:5]
            for kind, rows in (("cpu", cpu), ("memory", memory))}


def io_counters():
    network = {}
    for path in sorted(Path("/sys/class/net").iterdir()):
        if path.name != "lo" and read(path / "operstate") in {"up", "unknown"}:
            received = number(read(path / "statistics/rx_bytes"))
            sent = number(read(path / "statistics/tx_bytes"))
            if received is not None and sent is not None:
                network[path.name] = (received, sent)
    disks = {}
    for path in sorted(Path("/sys/block").iterdir()):
        if (path / "device").exists() and read(path / "queue/rotational") in {"0", "1"}:
            fields = read(path / "stat").split()
            if len(fields) >= 7:
                disks[path.name] = (int(fields[2]) * 512, int(fields[6]) * 512)
    return network, disks


def mount_usage():
    mounts = {}
    for entry in read(Path("/proc/self/mountinfo")).splitlines():
        prefix, _, suffix = entry.partition(" - ")
        mount = prefix.split()[4]
        fs_type, source, _ = suffix.split(maxsplit=2)
        if mount == "/" or fs_type == "zfs" or (source.startswith("/dev/") and fs_type != "devtmpfs"):
            path = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), mount)
            try:
                stat = os.statvfs(path)
            except OSError:
                continue
            if stat.f_blocks:
                mounts[path] = {"name": path, "used": (stat.f_blocks - stat.f_bfree) * stat.f_frsize,
                                "total": stat.f_blocks * stat.f_frsize}
    return sorted(mounts.values(), key=lambda mount: mount["name"])


def io():
    initial = io_counters()
    started = time.monotonic()
    time.sleep(0.35)
    current = io_counters()
    elapsed = time.monotonic() - started
    result = {"mounts": mount_usage()}
    for kind, before, after in zip(("network", "disks"), initial, current):
        result[kind] = [{"name": name, "in": (incoming - before[name][0]) / elapsed,
                         "out": (outgoing - before[name][1]) / elapsed}
                        for name, (incoming, outgoing) in after.items()
                        if name in before and incoming >= before[name][0] and outgoing >= before[name][1]]
    return result


if __name__ == "__main__":
    sampler = {"hardware": hardware, "processes": processes, "io": io}[sys.argv[1]]
    print(json.dumps(sampler()))
