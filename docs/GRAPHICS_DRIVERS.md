# GRAPHICS_DRIVERS — inventaire vérifié des pilotes graphiques

> Audit exécutable : `sh scripts/check_graphics.sh` (présence des fichiers
> + marqueurs de statut). Syntaxe vérifiée par `scripts/build_all.sh`
> (étape « syntaxe pilotes »). Conclusion honnête : **non, tous les
> pilotes graphiques ne sont pas là** — le GPU/Metal est bloqué en amont,
> et trois contrôleurs d'affichage n'ont pas encore de fichier pilote.

## Chaîne d'affichage du CM1406 (depuis les DTS, voir HARDWARE.md)

```
Mali-G57 (GPU) ──bloqué──► aucun Metal ──► pas d'accélération possible
Framebuffer linéaire ──► scanout hérité de depthcharge ──► écran eDP
eDP-TX ──► panneau interne (EDID/AUX) + rétroéclairage PWM
DSI0 ──► IT61620 ──► HDMI          DP-TX ──► USB-C (DisplayPort)
```

## Inventaire

| Composant | Adresse / IRQ (cm1406_regs.h) | Fichier pilote | Statut | Limite exacte |
|---|---|---|---|---|
| GPU Mali-G57 Valhall JM | `kGpuBase` 0x13000000, SPI 269–271 | `macos/cm1406/soc/cm1406_gpu.cc` | **BLOCKED** | Sonde lecture seule (GPU_ID/MODEL) ; aucun `IOAccelerator` publié |
| Metal | — | `macos/metal/plugin/CM1406MetalPlugin.mm` | **BLOCKED** | Retourne `nil` + log `BLOCKED` : aucun backend Metal public pour Mali |
| Écran interne eDP | `kEdpTxBase` 0x11B70000, SPI 380 | `macos/cm1406/soc/cm1406_display.cc` | DEVELOPMENT | EDID via AUX **non câblé** (`auxTransfer` → échec explicite) → repli fiche 1920×1200 `[INCONNU DTS]` ; scanout = mémoire laissée par depthcharge |
| Rétroéclairage | `kDispPwmBase` 0x1100E000, SPI 471 | (dans `cm1406_display.cc`) | DEVELOPMENT | Registres PWM `[THÉORIQUE]` (diviseur/rapports à revérifier) ; daemon `brightness` en banc |
| **DSI0** | `kDsi0Base` 0x14016000, SPI 326 | — **aucun fichier** | NOT STARTED | Base connue, aucun pilote `cm1406_dsi` : le chemin HDMI n'a que le bridge I2C |
| **DP-TX (USB-C)** | `kDpTxBase` 0x11B60000, SPI 199 | — **aucun fichier** | NOT STARTED | Base connue, aucun pilote `cm1406_dp` |
| **MDP/OVL/RDMA** (compositeur) | non constants dans `cm1406_regs.h` | — **aucun fichier** | RESEARCH (phase 2) | Sans lui, pas de reprogrammation du scanout : on hérite de l'écran depthcharge |
| Panneau eDP (power seq.) | GPIO25 `pp3300_edp_x`, GPIO13 `EDP_BL_EN` | constantes `cm1406_regs.h` | RESEARCH | Pas de pilote panneau dédié ; séquence d'alimentation décrite en doc seulement |
| HDMI (bridge IT61620) | I2C6 @0x58, reset GPIO127 | `macos/cm1406/soc/cm1406_hdmi.cc` | DEVELOPMENT | **Probe seule** (ACK/ChipID) ; `bringUpBridge()` retourne `false` volontairement (registres ITE à dériver de `ite-it61620.c`) |
| Framebuffer linéaire | géométrie EDID/boot_args | `macos/graphics/CM1406Framebuffer.cc` | DEVELOPMENT | Publie le mode seulement si géométrie réelle ; `present()` = memcpy scanout ; comportement WindowServer sans Metal = verrou V4 `[INCONNU]` |

## Et côté « pilotes graphiques pour Linux » ?

Aucun n'est requis. `install.sh` et tout le build sont 100 % ligne de
commande (Python + zig cc en cross-compilation aarch64 + `dd`) : la
machine hôte n'a besoin d'aucun pilote GPU particulier, quelle que soit
la distribution. Les pilotes ci-dessus sont ceux **pour macOS sur la
cible** — c'est là que se trouvent les trous listés plus haut.

## Ce qu'il faudrait pour « tous présents »

1. `cm1406_dsi` + bring-up `cm1406_hdmi` câblé (registres ITE dérivés de
   la source Linux citée, ligne à ligne).
2. `cm1406_dp` pour le DP USB-C.
3. `cm1406_mdp` (OVL/RDMA) : constantes d'adressage à extraire du DTS
   amont avant tout code.
4. GPU/Metal : **bloqué en amont** — il faudrait un backend Metal pour
   Valhall, qui n'existe pas publiquement (voir `GRAPHICS.md` §4 pour le
   critère de sortie). Aucun fichier de ce dépôt ne peut le « compléter »
   par magie ; le stub `nil` est le comportement correct en attendant.

Chaque ajout devra passer `check_graphics.sh` (nouveau fichier dans
l'inventaire), la syntaxe `build_all.sh`, les tests, et garder un statut
honnête dans `hardware/compatibility.json` (régénérer la matrice).
