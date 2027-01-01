#!/bin/sh
# SPDX-License-Identifier: MIT
# Inventaire LECTURE SEULE de la machine CM1406 sous ChromeOS.
# Sortie : rapports masqués (aucun serial/MAC/UUID en clair).
# Usage ChromeOS (shell développeur) : sh collect.sh > rapport.txt
set -eu

mask() { sed -E 's/([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}/MAC/g; s/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/UUID/g'; }

echo "=== CM1406/Tarkin — inventaire (lecture seule) ==="
echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || echo INCONNUE)"
if [ -r /sys/firmware/devicetree/base/model ]; then
  echo "model: $(tr -d '\0' < /sys/firmware/devicetree/base/model)"
  echo "compatible: $(tr -d '\0' < /sys/firmware/devicetree/base/compatible)"
fi
echo "--- mémoire ---"
grep -E 'MemTotal|MemAvailable' /proc/meminfo 2>/dev/null || true
echo "--- CPU ---"
grep -E 'processor|model name|Features' /proc/cpuinfo 2>/dev/null | head -n 40 || true
echo "--- blocs (lecture seule) ---"
lsblk 2>/dev/null || cat /proc/partitions 2>/dev/null || true
echo "--- USB ---"
lsusb 2>/dev/null || true
echo "--- audio ---"
cat /proc/asound/cards 2>/dev/null || true
echo "--- entrée ---"
cat /proc/bus/input/devices 2>/dev/null | grep -E 'Name=|Product=|Vendor=' || true
echo "--- devicetree runtime (nœuds) ---"
for n in /sys/firmware/devicetree/base/memory* /sys/firmware/devicetree/base/cpus; do
  [ -e "$n" ] && echo "$n: $(ls "$n" 2>/dev/null | head -n 20 | tr '\n' ' ')"
done
echo "--- firmware ---"
mosys firmware info 2>/dev/null || true
crossystem 2>/dev/null | grep -E 'dev_boot|fwid|hwid|board' | mask || true
echo "=== fin (masquage effectué) ==="
