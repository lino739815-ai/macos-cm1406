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

echo "== FIT (sonde, ou bundle macOS si CM1406_KERNELCACHE est défini)"
if [ -n "${CM1406_KERNELCACHE:-}" ]; then
  if [ -z "${CM1406_ADT:-}" ] || [ -z "${CM1406_BOOT_ARGS:-}" ]; then
    echo "ERREUR build_all: bundle incomplet (CM1406_KERNELCACHE + CM1406_ADT + CM1406_BOOT_ARGS requis ensemble)" >&2
    exit 1
  fi
  python3 boot/fit/mkpayload.py --stage0 build/stage0.bin \
    --kernelcache "$CM1406_KERNELCACHE" --adt "$CM1406_ADT" --boot-args "$CM1406_BOOT_ARGS" \
    --allow-jump --out build/payload.bin
  BUNDLE_PRESENT=1
else
  python3 boot/fit/mkpayload.py --stage0 build/stage0.bin --out build/payload.bin
  BUNDLE_PRESENT=0
fi
python3 boot/fit/mk_fit.py --kernel build/payload.bin --out build/payload.fit
# depthcharge exige un vblock (keyblock+préambule) autour du FIT, pas un FIT nu.
python3 boot/fit/mk_vblock.py --fit build/payload.fit --out build/payload.vb --key-file build/devkey.json

echo "== installateur appareil (archive pour CM1406DATA)"
BUNDLE_PRESENT=$BUNDLE_PRESENT python3 - <<'PYEOF2'
import hashlib, os, pathlib, tarfile
bundle = os.environ.get("BUNDLE_PRESENT") == "1"
stage = pathlib.Path("build/device-stage")
stage.mkdir(parents=True, exist_ok=True)
for name in ["cm1406-device-install.sh", "write_table.py", "CM1406_INSTALLER_ROOT", "extract_ipsw.py"]:
    (stage / name).write_bytes(pathlib.Path("installer/device", name).read_bytes())
# Outils de reconstruction sur l'appareil (télécharger -> patcher -> FIT) :
for _src, _dst in [("macos/cm1406/xnu/patch_xnu_cm1406.py", "patch_xnu_cm1406.py"),
                   ("tools/handoff/macho.py", "macho.py"),
                   ("boot/fit/mkpayload.py", "mkpayload.py"),
                   ("boot/fit/mk_fit.py", "mk_fit.py"),
                   ("boot/fit/mk_vblock.py", "mk_vblock.py"),
                   ("tools/device-tree/fdt.py", "fdt.py"),
                   ("build/stage0.bin", "stage0.bin")]:
    (stage / _dst).write_bytes(pathlib.Path(_src).read_bytes())
if os.environ.get("CM1406_IPSW_URL"):
    (stage / "ipsw-url.txt").write_text(os.environ["CM1406_IPSW_URL"].strip() + "\n")
fit = pathlib.Path("build/payload.fit").read_bytes()
(stage / "payload.fit").write_bytes(fit)
vb = pathlib.Path("build/payload.vb").read_bytes()
(stage / "payload.vb").write_bytes(vb)
(stage / "SHA256SUMS").write_text(
    f"{hashlib.sha256(fit).hexdigest()}  payload.fit\n"
    f"{hashlib.sha256(vb).hexdigest()}  payload.vb\n")
if bundle:
    (stage / "MACOS_BUNDLE_PRESENT").write_text(
        "Bundle macOS présent : le stage0 sautera en EL1 vers XNU (flags bit0 + SHA-256 vérifiés).\n")
def _add(tf, path):
    ti = tf.gettarinfo(path, arcname=path.name)
    ti.mtime = 0; ti.uid = ti.gid = 0; ti.uname = ti.gname = ""
    with open(path, "rb") as f:
        tf.addfile(ti, f)
for out in ["build/system.tar.gz", "build/cm1406-device-installer.tar.gz"]:
    with tarfile.open(out, "w:gz") as tf:
        for name in sorted(os.listdir(stage)):
            _add(tf, stage / name)
print(f"installateur appareil ({'bundle macOS' if bundle else 'sonde'}) -> build/cm1406-device-installer.tar.gz")
PYEOF2

echo "== image USB"
python3 installer/tools/make_usb.py --fit build/payload.vb --data build/system.tar.gz --out build/cm1406-usb.img --size-mib 512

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
