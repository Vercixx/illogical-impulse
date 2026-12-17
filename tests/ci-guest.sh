#!/usr/bin/env bash
set -euo pipefail

results=/mnt/ii-results
work=/var/tmp/ii-tests
finish() {
    status=$?
    trap - EXIT
    if [[ -d "$work/results" ]]; then
        cp -R --no-preserve=ownership "$work/results/." "$results/" || status=1
    fi
    printf '%s\n' "$status" > "$results/exit-status"
    sync
    systemctl poweroff
}
trap finish EXIT
exec >> "$results/provision.log" 2>&1

modprobe virtio_gpu
printf '%s\n' 'Server = https://archive.archlinux.org/repos/2026/12/01/$repo/os/$arch' > /etc/pacman.d/mirrorlist
pacman-key --init
pacman-key --populate archlinux
packages=(
    bash bc bubblewrap cliphist dbus ffmpeg gcc git greetd grim hyprland imagemagick jq kirigami libnotify libpulse libxkbcommon
    mesa nodejs pipewire pipewire-pulse pkgconf python python-gobject
    qt6-5compat qt6-imageformats qt6-multimedia qt6-positioning qt6-quicktimeline qt6-svg qt6-virtualkeyboard qt6-wayland
    quickshell seatd syntax-highlighting ttf-dejavu wayland wayland-protocols wireplumber wl-clipboard
)
pacman -Syu --noconfirm --needed "${packages[@]}"

udevadm settle
for node in /dev/dri/card[0-9]*; do
    [[ -c "$node" ]] || continue
    for driver in /sys/class/drm/"${node##*/}"/device/virtio*/driver; do
        if [[ $(readlink "$driver") == */virtio_gpu ]]; then
            chown ii-test "$node"
            break
        fi
    done
done
export SEATD_VTBOUND=0
seatd -g ii-test &
for (( attempt = 0; attempt < 50; attempt++ )); do
    [[ -S /run/seatd.sock ]] && break
    sleep 0.1
done
[[ -S /run/seatd.sock ]]

mkdir -p "$work/source" "$work/results"
cp -R /mnt/ii-source/. "$work/source/"
chown -R ii-test:ii-test "$work"
runuser -u ii-test -- git -C "$work/source" init -q
runuser -u ii-test -- git -C "$work/source" add -f dots
cd "$work/source"
runuser -u ii-test -- env II_TEST_VM_SEAT=/run/seatd.sock python3 -B -c '
import json
import os
import sys
with open("test-args.json") as options:
    args = json.load(options)
os.execv(sys.executable, [sys.executable, "-B", "tests/run.py", *args,
                          "--profile", "ci", "--artifacts", "../results"])
'
