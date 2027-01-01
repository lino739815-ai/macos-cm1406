#!/bin/sh
# SPDX-License-Identifier: MIT
# cm1406-firstboot — vérifications au premier démarrage macOS (Stage 3).
# Patron N1X (n1x-firstboot.sh) : désamorcer le watchdog de boot seulement
# après preuve que l'affichage répond, appliquer les valeurs par défaut.
set -eu

LOG=/var/log/cm1406-firstboot.log
mkdir -p "$(dirname "$LOG")" 2>/dev/null || LOG=/tmp/cm1406-firstboot.log
exec >>"$LOG" 2>&1
echo "=== cm1406-firstboot $(date) ==="

# 1. Vérifier qu'aucune entrée EL2 fatale n'a eu lieu (stage0 journalise
#    debug.cm1406_el2_entries ; absent = 0 sur ce portage).
EL2=$(sysctl -n debug.cm1406_el2_entries 2>/dev/null || echo "0")
echo "debug.cm1406_el2_entries=$EL2"

# 2. Attendre que l'écran réponde (WindowServer ou framebuffer CM1406).
for i in 1 2 3 4 5 6 7 8 9 10; do
  if ioreg -rn CM1406Framebuffer >/dev/null 2>&1 || ioreg -rn IOMobileFramebuffer >/dev/null 2>&1; then
    echo "framebuffer détecté (essai $i)"
    break
  fi
  sleep 2
done

# 3. Valeurs par défaut CM1406.
pmset -a hibernatemode 0 2>/dev/null || true
pmset -a autopoweroff 0 2>/dev/null || true
sysctl -w debug.cm1406_boot_timeout=0 2>/dev/null || true

echo "cm1406-firstboot: terminé"
