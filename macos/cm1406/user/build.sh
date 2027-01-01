#!/bin/sh
# SPDX-License-Identifier: MIT
# Build des démons utilisateur CM1406 (hôte Linux, zig cc par défaut).
set -eu
CC=${CC:-python3 -m ziglang cc}
CXX=${CXX:-python3 -m ziglang c++}
OUT=${OUT:-build/user}
mkdir -p "$OUT"
for src in cm1406-wifid.cc cm1406-btfw.cc cm1406-audiod.cc brightness.cc; do
  echo "CXX $src"
  $CXX -std=c++20 -O2 -Wall -Wextra -I../include "$src" -o "$OUT/${src%.cc}"
done
echo "binaires : $OUT/{cm1406-wifid,cm1406-btfw,cm1406-audiod,brightness}"
