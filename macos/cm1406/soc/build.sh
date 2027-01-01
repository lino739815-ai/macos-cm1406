#!/bin/sh
# SPDX-License-Identifier: MIT
# Build de la kext CM1406Soc (Mach-O arm64, headers stub — sans Xcode).
# L'injection dans le kernelcache (AuxKC) est faite par
# macos/cm1406/xnu (patch_xnu_cm1406.py) + un lieur façon kclink N1X :
# ici on produit le binaire de la kext, l'assemblage final est scripté
# dans scripts/build_all.sh.
set -eu
CXX=${CXX:-python3 -m ziglang c++}
OUT=${OUT:-build/kext}
mkdir -p "$OUT/CM1406Soc.kext/Contents/MacOS"
$CXX -std=c++20 -O2 -Wall -Wextra -Werror \
  -target aarch64-macos-none \
  -I../../include -I../include -I. \
  -c cm1406_platform.cc -o /tmp/cm1406_platform.o
for f in cm1406_emmc.cc cm1406_usb.cc cm1406_pcie.cc cm1406_ec.cc cm1406_battery.cc \
         cm1406_i2chid.cc cm1406_display.cc cm1406_hdmi.cc cm1406_audio.cc \
         cm1406_wifi.cc cm1406_gpu.cc cm1406_dsi.cc cm1406_dp.cc \
         cm1406_mdp.cc cm1406_panel.cc cm1406_gpio.cc cm1406_iommu.cc \
         cm1406_gce.cc cm1406_power.cc cm1406_sd.cc cm1406_ufs.cc \
         cm1406_tpm.cc; do
  $CXX -std=c++20 -O2 -Wall -Wextra -Werror \
    -target aarch64-macos-none \
    -I../../include -I../include -I. \
    -c "$f" -o "/tmp/${f%.cc}.o"
done
echo "objets compilés dans /tmp (link AuxKC : scripts/build_all.sh)"
cp Info.plist "$OUT/CM1406Soc.kext/Contents/Info.plist"
