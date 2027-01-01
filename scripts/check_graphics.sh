#!/bin/sh
# SPDX-License-Identifier: MIT
# check_graphics.sh — inventaire VÉRIFIÉ des pilotes graphiques du dépôt.
# Rend compte de ce qui est présent, de ce qui est un stub assumé, et de ce
# qui manque (phase 2). Ne fait échouer que si un fichier annoncé PRESENT
# disparaît ; les manques connus sont listés, pas masqués.
set -u
cd "$(dirname "$0")/.."

present() {
    if [ -f "$1" ]; then echo "  PRÉSENT  $1"; else echo "  ABSENT   $1"; FAILED=1; fi
}
absent_ok() {
    if [ -f "$1" ]; then echo "  PRÉSENT  $1"; else echo "  MANQUANT $1  (phase 2, voir docs/GRAPHICS_DRIVERS.md)"; fi
}
marker() {
    # $1=fichier $2=libellé $3=motif grep
    if grep -q "$3" "$1" 2>/dev/null; then echo "    [$2] $1"; else echo "    [??? ] $1 (motif '$3' introuvable)"; fi
}

FAILED=0
echo "== pilotes graphiques CM1406 — présence des fichiers"
present macos/cm1406/soc/cm1406_display.cc
present macos/cm1406/soc/cm1406_display.h
present macos/cm1406/soc/cm1406_hdmi.cc
present macos/cm1406/soc/cm1406_hdmi.h
present macos/cm1406/soc/cm1406_gpu.cc
present macos/cm1406/soc/cm1406_gpu.h
present macos/graphics/CM1406Framebuffer.cc
present macos/graphics/CM1406Framebuffer.h
present macos/metal/plugin/CM1406MetalPlugin.mm
absent_ok macos/cm1406/soc/cm1406_dsi.cc
absent_ok macos/cm1406/soc/cm1406_dp.cc
absent_ok macos/cm1406/soc/cm1406_mdp.cc

echo "== marqueurs de statut (stubs assumés, jamais de faux succès)"
marker macos/cm1406/soc/cm1406_gpu.cc "GPU probe RO, pas d'accélérateur" "NON publié"
marker macos/metal/plugin/CM1406MetalPlugin.mm "Metal BLOCKED (nil)" "BLOCKED"
marker macos/cm1406/soc/cm1406_hdmi.cc "HDMI bring-up non implémenté" "non implémenté"
marker macos/cm1406/soc/cm1406_display.cc "EDID AUX non câblé (repli fiche)" "Échec explicite"
marker macos/graphics/CM1406Framebuffer.cc "Framebuffer linéaire seul" "linéaire"

echo "== constantes d'adressage (cm1406_regs.h)"
for sym in kGpuBase kEdpTxBase kDpTxBase kDsi0Base kDispPwmBase; do
    if grep -q "$sym" macos/cm1406/include/cm1406_regs.h; then
        echo "  PRÉSENT  $sym"
    else
        echo "  ABSENT   $sym"; FAILED=1
    fi
done

echo "== synthèse: GPU/Metal BLOCKED, DSI/DP/MDP manquants = trous connus."
echo "   Détail complet: docs/GRAPHICS_DRIVERS.md ; syntaxe: scripts/build_all.sh"
exit $FAILED
