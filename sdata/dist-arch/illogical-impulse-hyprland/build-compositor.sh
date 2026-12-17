#!/usr/bin/env bash
set -euo pipefail

patch_dir=$(dirname "$(realpath "$0")")
curl -fLSs --retry 3 https://github.com/hyprwm/Hyprland/releases/download/v0.57.2/source-v0.57.2.tar.gz -o source-v0.57.2.tar.gz
echo '34dbec0738ab88c8228caf89385662688ab1601ea58fbe5c60a6b6ab383db46d  source-v0.57.2.tar.gz' | sha256sum -c -
mkdir hyprland-source
tar -xzf source-v0.57.2.tar.gz
patch -d hyprland-source -p1 -i "$patch_dir/closed-toplevel.patch"
CC=clang CXX=clang++ cmake -S hyprland-source -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr
cmake --build build --target Hyprland --parallel "${CMAKE_BUILD_PARALLEL_LEVEL:-4}"
