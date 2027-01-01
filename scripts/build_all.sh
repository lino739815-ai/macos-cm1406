#!/bin/sh
# SPDX-License-Identifier: MIT
# Construction complète (hôte) :
#   1. stage0 (payload depthcharge Image arm64)
#   2. FIT sonde (+ bundle si kernelcache/ADT/boot_args fournis)
#   3. image USB GPT
#   4. syntaxe des pilotes macOS (si zig présent, tolérant en CI restreinte)
# Aucune cible matérielle n'est touchée : tout reste dans build/.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
echo "== stage0"
make -C boot/stage0 clean >/dev/null 2>&1 || true
make -C boot/stage0
cp boot/stage0/stage0.bin build/stage0.bin

echo "== FIT sonde"
python3 boot/fit/mkpayload.py --stage0 build/stage0.bin --out build/payload.bin
python3 boot/fit/mk_fit.py --kernel build/payload.bin --out build/payload.fit

echo "== image USB (sonde)"
python3 installer/tools/make_usb.py --fit build/payload.fit --out build/cm1406-usb.img --size-mib 512

echo "== syntaxe pilotes (optionnel)"
if python3 -c "import ziglang" >/dev/null 2>&1; then
  mkdir -p tmp  # zig cc (mode cache sandbox) y écrit ses temporaires
  for f in macos/cm1406/soc/*.cc macos/graphics/*.cc; do
    d=$(dirname "$f")
    out=$(python3 -m ziglang c++ -std=c++20 -fsyntax-only -target aarch64-macos-none \
      -I macos/include -I macos/cm1406/include -I "$d" "$f" 2>&1 \
      | grep 'error:' | grep -v 'failed to rename' || true)
    # NB: l'erreur « failed to rename » est un artefact d'infra zig en
    # sandbox (cache) ; les vraies erreurs clang s'affichent avant.
    if [ -z "$out" ]; then echo "  OK $f"; else echo "  ÉCHEC SYNTAXE $f"; echo "$out" | head -n 5; fi
  done
  rm -rf tmp
else
  echo "  ziglab absent : pip install ziglang pour valider la syntaxe des pilotes"
fi
echo "build_all: terminé (artefacts dans build/)"
