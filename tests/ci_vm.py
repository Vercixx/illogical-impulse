import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from run import ROOT, interrupt, stage
from scenarios import load_trace


IMAGE_URL = ("https://geo.mirror.pkgbuild.com/images/v20261201.633489/"
             "Arch-Linux-x86_64-cloudimg-20261201.633489.qcow2")
IMAGE_SHA256 = "5f4797b16fa8a3eb8a0fcb1bb14ba779e5f229122a23c605715ad43a4d57f361"
FIRMWARE = (
    ("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"),
    ("/usr/share/OVMF/OVMF_CODE.fd", "/usr/share/OVMF/OVMF_VARS.fd"),
    ("/usr/share/edk2/x64/OVMF_CODE.4m.fd", "/usr/share/edk2/x64/OVMF_VARS.4m.fd"),
)
CLOUD_CONFIG = """#cloud-config
users:
  - name: ii-test
    lock_passwd: true
bootcmd:
  - - /usr/bin/bash
    - -ec
    - |
      trap 'systemctl --no-block poweroff' ERR
      mkdir -p /mnt/ii-source /mnt/ii-results
      mount -t 9p -o trans=virtio,version=9p2000.L,ro ii-source /mnt/ii-source
      mount -t 9p -o trans=virtio,version=9p2000.L,nosuid,nodev,noexec ii-results /mnt/ii-results
      systemd-run --no-block --unit=ii-tests --property="After=cloud-init-network.service cloud-config.service network-online.target" --property="Wants=network-online.target cloud-config.service" /usr/bin/bash /mnt/ii-source/tests/ci-guest.sh
growpart:
  mode: auto
  devices: ['/']
"""


def verify_image(path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != IMAGE_SHA256:
        raise RuntimeError(f"Wrong SHA-256 for the pinned Arch Linux cloud image: {path}")


def main():
    parser = argparse.ArgumentParser(description="Run the low-effects Hyprland suite in a disposable QEMU guest",
                                     epilog="Suite, case, seed, and soak options are passed to test.sh in the guest.")
    parser.add_argument("--artifacts", type=Path, help="directory in which to create a private results folder")
    parser.add_argument("--image", type=Path, help="local copy of the pinned Arch Linux cloud image")
    parser.add_argument("--replay", type=Path, help="replay an actions.jsonl artifact inside the guest")
    args, test_args = parser.parse_known_args()
    if any(arg == "--profile" or arg.startswith("--profile=") for arg in test_args):
        parser.error("--ci selects the CI profile")
    if args.replay:
        load_trace(args.replay)
    tools = ("qemu-system-x86_64", "qemu-img", "genisoimage")
    for tool in tools if args.image else (*tools, "curl"):
        if not shutil.which(tool):
            raise RuntimeError(f"Missing CI VM dependency: {tool}")
    firmware = next(((code, vars_file) for code, vars_file in FIRMWARE
                     if Path(code).is_file() and Path(vars_file).is_file()), None)
    if firmware is None:
        raise RuntimeError("Missing OVMF firmware for QEMU")
    if args.artifacts:
        args.artifacts.mkdir(parents=True, exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix="ii-vm-", dir=args.artifacts)).resolve()
    guest_results = results / "guest"
    guest_results.mkdir()
    print(f"VM artifacts: {results}", flush=True)

    with tempfile.TemporaryDirectory(prefix="ii-vm-") as directory:
        work = Path(directory)
        source = work / "source"
        stage(source)
        shutil.copy2(ROOT / "test.sh", source / "test.sh")
        if args.replay:
            shutil.copyfile(args.replay, source / "replay.jsonl")
            test_args.extend(("--replay", "replay.jsonl"))
        (source / "test-args.json").write_text(json.dumps(test_args))
        if args.image:
            image = args.image.resolve(strict=True)
        else:
            image = work / "arch.qcow2"
            subprocess.run(["curl", "-fL", "--retry", "2", "--max-time", "900", "-o", image, IMAGE_URL], check=True)
        verify_image(image)
        overlay = work / "disk.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", image, overlay], check=True)
        subprocess.run(["qemu-img", "resize", "-q", overlay, "+8G"], check=True)
        (work / "user-data").write_text(CLOUD_CONFIG)
        (work / "meta-data").write_text("instance-id: ii-shell-tests\nlocal-hostname: ii-shell-tests\n")
        seed = work / "seed.iso"
        subprocess.run(["genisoimage", "-quiet", "-output", seed, "-volid", "cidata", "-joliet", "-rock",
                        work / "user-data", work / "meta-data"], check=True)
        code, vars_template = firmware
        vars_file = work / "ovmf-vars.fd"
        shutil.copyfile(vars_template, vars_file)
        cmd = ["qemu-system-x86_64", "-machine", "q35,accel=kvm:tcg", "-smp", "2", "-m", "2560",
               "-nodefaults", "-no-reboot", "-display", "none", "-monitor", "none", "-serial", "stdio",
               "-drive", f"if=pflash,format=raw,unit=0,readonly=on,file={code}",
               "-drive", f"if=pflash,format=raw,unit=1,file={vars_file}",
               "-device", "virtio-gpu-pci", "-device", "virtio-rng-pci", "-nic", "user,model=virtio-net-pci",
               "-drive", f"file={overlay},if=virtio,format=qcow2",
               "-drive", f"file={seed},if=virtio,format=raw,readonly=on",
               "-virtfs", f"local,path={source},mount_tag=ii-source,security_model=none,readonly=on",
               "-virtfs", f"local,path={guest_results},mount_tag=ii-results,security_model=none"]
        log_path = results / "serial.log"
        with log_path.open("wb") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            try:
                started = time.monotonic()
                while proc.poll() is None and not (guest_results / "provision.log").is_file():
                    if time.monotonic() - started > 8 * 60:
                        raise RuntimeError(f"The guest did not reach provisioning. See {log_path}")
                    time.sleep(1)
                if proc.wait(timeout=145 * 60):
                    raise RuntimeError(f"QEMU exited with {proc.returncode}. See {log_path}")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                with log_path.open("rb") as stream:
                    stream.seek(max(0, log_path.stat().st_size - 16000))
                    print(stream.read().decode(errors="replace"), end="")
    status = guest_results / "exit-status"
    if not status.is_file() or status.is_symlink():
        raise RuntimeError(f"The guest exited before reporting a test result. See {log_path}")
    for trace in guest_results.glob("ii-test-*/*/actions.jsonl"):
        hint = trace.with_name("replay.txt")
        if trace.resolve() == trace and hint.is_file() and not hint.is_symlink():
            hint.write_text(f"./test.sh --ci --replay {shlex.quote(str(trace))}\n")
    return int(status.read_text().strip())


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        sys.exit(f"CI VM error: {error}")
