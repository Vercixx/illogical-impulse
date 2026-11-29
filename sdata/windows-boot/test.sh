#!/bin/bash
set -eu

helper=$(dirname "$0")/ii-windows-boot
efibootmgr() {
    if (( $# )); then
        printf '%s\n' "$*"
        return "${write_status:-0}"
    fi
    printf '%s\n' $'Boot0000* GRUB\tHD(1)' $'Boot0002* Windows Boot Manager\tHD(2)' \
        'Boot00AF  Windows Boot Manager' 'Boot0003* Windows Boot Manager Backup'
    return "${read_status:-0}"
}
export -f efibootmgr

[[ $(bash "$helper" 0002) == '--bootnext 0002' ]]
[[ $(bash "$helper" 00af) == '--bootnext 00af' ]]
for id in 0000 0003 FFFF '.*' ''; do
    if bash "$helper" "$id"; then exit 1; fi
done
if bash "$helper" 0002 extra; then exit 1; fi
if read_status=1 bash "$helper" 0002; then exit 1; fi
if write_status=1 bash "$helper" 0002 >/dev/null; then exit 1; fi
