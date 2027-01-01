#!/bin/sh
# SPDX-License-Identifier: MIT
# check_graphics.sh — inventaire VÉRIFIÉ des pilotes graphiques du dépôt.
# Rend compte de ce qui est présent (pilote ou sonde), de ce qui est un stub
# assumé, et de ce qui reste bloqué en amont. Ne fait échouer que si un
# fichier annoncé PRÉSENT disparaît ; les blocages amont sont listés.
set -u
cd "$(dirname "$0")/.."

present() {
    if [ -f "$1" ]; then echo "  PRÉSENT  $1"; else echo "  ABSENT   $1"; FAILED=1; fi
}
marker() {
    # $1=fichier $2=libellé $3=motif grep
    if grep -q "$3" "$1" 2>/dev/null; then echo "    [$2] $1"; else echo "    [??? ] $1 (motif '$3' introuvable)"; fi
}

FAILED=0
echo "== pilotes graphiques CM1406 — présence des fichiers"
present macos/cm1406/soc/cm1406_display.cc
present macos/cm1406/soc/cm1406_display.h
present macos/cm1406/soc/cm1406_panel.cc
present macos/cm1406/soc/cm1406_panel.h
present macos/cm1406/soc/cm1406_mdp.cc
present macos/cm1406/soc/cm1406_mdp.h
present macos/cm1406/soc/cm1406_dsi.cc
present macos/cm1406/soc/cm1406_dsi.h
present macos/cm1406/soc/cm1406_dp.cc
present macos/cm1406/soc/cm1406_dp.h
present macos/cm1406/soc/cm1406_hdmi.cc
present macos/cm1406/soc/cm1406_hdmi.h
present macos/cm1406/soc/cm1406_gpu.cc
present macos/cm1406/soc/cm1406_gpu.h
present macos/graphics/CM1406Framebuffer.cc
present macos/graphics/CM1406Framebuffer.h
present macos/metal/plugin/CM1406MetalPlugin.mm
echo "== infrastructure du pipeline (GPIO / IOMMU-SMI / GCE-CMDQ / thermique)"
present macos/cm1406/soc/cm1406_gpio.cc
present macos/cm1406/soc/cm1406_gpio.h
present macos/cm1406/soc/cm1406_iommu.cc
present macos/cm1406/soc/cm1406_iommu.h
present macos/cm1406/soc/cm1406_gce.cc
present macos/cm1406/soc/cm1406_gce.h

echo "== marqueurs de statut (stubs assumés, jamais de faux succès)"
marker macos/cm1406/soc/cm1406_gpu.cc "GPU probe RO, pas d'accélérateur" "NON publié"
marker macos/metal/plugin/CM1406MetalPlugin.mm "Metal BLOCKED (nil)" "BLOCKED"
marker macos/cm1406/soc/cm1406_hdmi.cc "HDMI bring-up non implémenté" "non implémenté"
marker macos/cm1406/soc/cm1406_display.cc "EDID AUX non câblé (repli fiche)" "Échec explicite"
marker macos/graphics/CM1406Framebuffer.cc "Framebuffer linéaire seul" "linéaire"
marker macos/cm1406/soc/cm1406_dsi.cc "DSI sonde, mode vidéo phase 2" "non implémenté"
marker macos/cm1406/soc/cm1406_dp.cc "DP sonde, link training phase 2" "non implémenté"
marker macos/cm1406/soc/cm1406_mdp.cc "MDP/OVL sonde, scanout phase 2" "non implémenté"
marker macos/cm1406/soc/cm1406_panel.cc "Panneau sonde, GPIO non câblé" "non câblées"
marker macos/cm1406/soc/cm1406_gpio.cc "GPIO sonde, écritures phase 2" "non implémenté"
marker macos/cm1406/soc/cm1406_iommu.cc "IOMMU sonde, traduction phase 2" "non implémenté"
marker macos/cm1406/soc/cm1406_gce.cc "GCE sonde, soumission phase 2" "non implémenté"

echo "== constantes d'adressage (cm1406_regs.h)"
for sym in kGpuBase kEdpTxBase kDpTxBase kDsi0Base kDispPwmBase kMmsysBase kDispMutexBase kDispOvl0Base kDispOvl1Base kDispRdma0Base kDispRdma1Base kGpioEdpPwr kGpioEdpHpd kPinctrlBase kGceBase kMmIommuBase kSmiCommon0Base kLvtsBase; do
    if grep -q "$sym" macos/cm1406/include/cm1406_regs.h; then
        echo "  PRÉSENT  $sym"
    else
        echo "  ABSENT   $sym"; FAILED=1
    fi
done

echo "== synthèse: chaque contrôleur a un pilote (sonde) ; GPU/Metal BLOCKED"
echo "   amont, programmation vidéo phase 2. Détail: docs/GRAPHICS_DRIVERS.md"
exit $FAILED
