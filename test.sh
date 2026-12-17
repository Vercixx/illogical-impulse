#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
if [[ ${1:-} == --ci ]]; then
    shift
    exec python3 -B "$root/tests/ci_vm.py" "$@"
fi
exec python3 -B "$root/tests/run.py" "$@"
