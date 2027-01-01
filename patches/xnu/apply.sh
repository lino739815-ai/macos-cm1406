#!/bin/sh
# SPDX-License-Identifier: MIT
# Applique le patcher CM1406 au kernelcache fourni par l'utilisateur.
# Usage : patches/xnu/apply.sh <kernelcache> <sortie> [rapport.json]
set -eu
KC=${1:?kernelcache VMAPPLE requis}
OUT=${2:?fichier de sortie requis}
REPORT=${3:-build/xnu-report.json}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
mkdir -p "$(dirname "$REPORT")"
python3 "$ROOT/macos/cm1406/xnu/patch_xnu_cm1406.py" "$KC" \
  --execute --out "$OUT" --phys-base 0x40000000 --report "$REPORT"
echo "rapport: $REPORT"
