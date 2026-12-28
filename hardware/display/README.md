# hardware/display — écran interne eDP et HDMI

**Statut : `RESEARCH`.** Aucun pilote.

## Matériel

| Élément | Valeur | Confiance |
|---|---|---|
| Dalle interne | 14", **1920×1200** (WUXGA) | déclaré par le demandeur — à vérifier |
| Lien | eDP 1.4b / MIPI-DSI 4 voies (capacité SoC) | `DÉMONTRÉ` (fiche SoC) |
| Contrôleur | MediaTek display (OVL/RDMA + DSI/eDP) | `THÉORIQUE` pour ce SKU |
| HDMI | 1.4b (port présent) ; 4K60 externe non supporté par le SoC | déclaré + `DÉMONTRÉ` (fiche) |
| EDID | **absent** sur un panneau interne | `DÉMONTRÉ` (principe) |

## Ce que macOS exigera

1. un pilote de type *framebuffer* (équivalent IOFramebuffer) publiant un mode et un buffer ;
2. une description du timing du panneau (pas d'EDID : tout vient du DT/ChromeOS) ;
3. le contrôle du rétroéclairage (PWM) ;
4. — pour un bureau — une composition, donc Metal (voir `docs/GRAPHICS.md`).

## Base de départ

* Patron **structurel** : `drivers/display/` de Pectin (layers, curseur, matrices de
  couleur, gestion de modes) — ≈11 900 lignes, **registres non réutilisables** ;
* Séquences matérielles : `drivers/gpu/drm/mediatek/*` (ChromeOS, GPL-2.0) — à citer.

## Prochaine mesure

Lire le DT : nœuds `edp`/`dsi`/`panel`, `display-timings`, `backlight`. Sous ChromeOS,
relever la résolution et la fréquence effectives (`modetest` si disponible, sinon
`/sys/class/drm/*/modes`).
