#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
image=${II_TEST_IMAGE:-localhost/ii-shell-tests:local}
results=${II_TEST_RESULTS:-"$root/test-results"}
card=""
for path in /sys/class/drm/card[0-9]*; do
    if [[ $(readlink -f "$path/device") == */vkms || $(readlink -f "$path/device/driver") == */vkms ]]; then
        card="/dev/dri/${path##*/}"
        break
    fi
done
if [[ -z "$card" || ! -c "$card" ]]; then
    printf '%s\n' 'No VKMS DRM card found. Load vkms before starting the container.' >&2
    exit 1
fi
mkdir -p "$results"
results=$(realpath "$results")
exec podman run --rm --userns=keep-id:uid=1000,gid=1000 --user 0:0 --network=none \
    --security-opt seccomp=unconfined --security-opt unmask=ALL \
    --device "$card:$card" \
    --volume "$root:/work:ro" --volume "$results:/results:rw" --workdir /work \
    "$image" bash tests/container-entry.sh "$@"
