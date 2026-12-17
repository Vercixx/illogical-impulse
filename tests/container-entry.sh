#!/usr/bin/env bash
set -euo pipefail

if ! id ii-test >/dev/null 2>&1; then
    useradd -u 1000 -m ii-test
fi
export SEATD_VTBOUND=0
chown ii-test:ii-test /run
runuser -u ii-test -- seatd -g ii-test &
seatd_pid=$!
trap 'kill "$seatd_pid" 2>/dev/null || true' EXIT
for (( attempt = 0; attempt < 50; attempt++ )); do
    [[ -S /run/seatd.sock ]] && break
    sleep 0.1
done
[[ -S /run/seatd.sock ]]
exec runuser -u ii-test -- env II_TEST_VKMS_SEAT=/run/seatd.sock \
    python3 -B tests/run.py --profile ci --artifacts /results "$@"
