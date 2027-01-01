# GRAPHICS_DRIVERS — inventaire vérifié des pilotes graphiques

> Audit exécutable : `sh scripts/check_graphics.sh` (présence des fichiers
> + marqueurs de statut). Syntaxe vérifiée par `scripts/build_all.sh`
> (étape « syntaxe pilotes »). Depuis la création des pilotes
> DSI/DP/MDP/panneau, **chaque contrôleur d'affichage du CM1406 a un
> fichier pilote** — en sonde lecture seule : les adresses et IRQ viennent
> des DTS amont épinglés (`mt8189.dtsi`, `skywalker.dtsi`, commit
> `cdc0382a`), les offsets de registres sont marqués `[THÉORIQUE]` tant
> qu'ils ne sont pas revérifiés ligne à ligne dans les sources Linux
> citées. Seuls le GPU et Metal restent **bloqués en amont** (voir §3).

## Chaîne d'affichage du CM1406 (depuis les DTS)

```
MMSYS 0x14000000 ─ mutex 0x14001000
  └─ ovl0_4l 0x14002000 ─ rdma0 0x14006000 ─ color/ccorr/aal/gamma/dither
       └─► edp-tx 0x11B70000 ─► panneau edp-panel (+ backlight GPIO13/PWM)
  └─ ovl1_4l 0x14003000 ─ rdma1 0x14007000 ─► dsi0 0x14016000 ─► IT61620 ─► HDMI
                                     └─► dp-tx 0x11B60000 ─► USB-C (DP Alt-Mode)
Mali-G57 (GPU) ──bloqué──► aucun Metal ──► pas d'accélération possible
Framebuffer linéaire ──► scanout hérité de depthcharge (en attendant MDP)
```

## Inventaire

| Composant | Adresse / IRQ (cm1406_regs.h) | Fichier pilote | Statut | Limite exacte |
|---|---|---|---|---|
| GPU Mali-G57 Valhall JM | `kGpuBase` 0x13000000, SPI 269–271 | `macos/cm1406/soc/cm1406_gpu.cc` | **BLOCKED** | Sonde lecture seule (GPU_ID/MODEL) ; aucun `IOAccelerator` publié |
| Metal | — | `macos/metal/plugin/CM1406MetalPlugin.mm` | **BLOCKED** | Retourne `nil` + log `BLOCKED` : aucun backend Metal public pour Mali |
| Écran interne eDP | `kEdpTxBase` 0x11B70000, SPI 380 | `macos/cm1406/soc/cm1406_display.cc` | DEVELOPMENT | EDID via AUX **non câblé** (`auxTransfer` → échec explicite) → repli fiche 1920×1200 `[INCONNU DTS]` ; scanout = mémoire laissée par depthcharge |
| Rétroéclairage | `kDispPwmBase` 0x1100E000, SPI 471 | (dans `cm1406_display.cc`) | DEVELOPMENT | Registres PWM `[THÉORIQUE]` (diviseur/rapports à revérifier) ; daemon `brightness` en banc |
| Panneau eDP (alimentation) | GPIO25 `pp3300_edp_x`, GPIO13 backlight-en, GPIO28 HPD | `macos/cm1406/soc/cm1406_panel.cc` | DEVELOPMENT | Séquence documentée (régulateur 3,3 V, délai 500 ms du DTS) mais **non exécutée** : aucun pilote GPIO dans CM1406Soc — `powerOn()` refuse explicitement |
| Pipeline MDP/OVL/RDMA | MMSYS `kMmsysBase` 0x14000000 ; mutex 0x14001000 SPI332 ; ovl0 0x14002000 SPI302, ovl1 0x14003000 SPI304 ; rdma0 0x14006000 SPI308, rdma1 0x14007000 SPI309 ; color 0x14008000, ccorr 0x1400A000, aal 0x1400E000, gamma 0x14010000, dither 0x14012000 | `macos/cm1406/soc/cm1406_mdp.cc` | DEVELOPMENT | Sonde ovl0/rdma0/mutex lecture seule ; **aucun scanout programmé** (`configureScanout()` refuse, phase 2) ; pas de nœud `mdp@` sur MT8189 |
| DSI0 | `kDsi0Base` 0x14016000, SPI 326, 4 voies | `macos/cm1406/soc/cm1406_dsi.cc` | DEVELOPMENT | Sonde CON_CTRL/MODE_CTRL `[THÉORIQUE]` (mtk_dsi.c) ; **mode vidéo non programmé** (`programVideoMode()` refuse, phase 2) |
| HDMI (bridge IT61620) | I2C6 @0x58, reset GPIO127, IRQ GPIO128 | `macos/cm1406/soc/cm1406_hdmi.cc` | DEVELOPMENT | **Probe seule** (ACK/ChipID) ; `bringUpBridge()` retourne `false` volontairement (registres ITE à dériver de `ite-it61620.c`) |
| DP-TX (USB-C) | `kDpTxBase` 0x11B60000/0x5000, SPI 199 (PHY 0x11C10000) | `macos/cm1406/soc/cm1406_dp.cc` | DEVELOPMENT | Sonde reg0/reg1 noms neutres `[THÉORIQUE]` (mtk_dp.c) ; **link training non implémenté** (`linkTrain()` refuse, phase 2) |
| Framebuffer linéaire | géométrie EDID/boot_args | `macos/graphics/CM1406Framebuffer.cc` | DEVELOPMENT | Publie le mode seulement si géométrie réelle ; `present()` = memcpy scanout ; comportement WindowServer sans Metal = verrou V4 `[INCONNU]` |

## Et côté « pilotes graphiques pour Linux » ?

Aucun n'est requis. `install.sh` et tout le build sont 100 % ligne de
commande (Python + zig cc en cross-compilation aarch64 + `dd`) : la
machine hôte n'a besoin d'aucun pilote GPU particulier, quelle que soit
la distribution. Les pilotes ci-dessus sont ceux **pour macOS sur la
cible**.

## Ce qui reste à faire (par ordre de déblocage)

1. **Vérifier les offsets `[THÉORIQUE]` ligne à ligne** dans les sources
   Linux citées (`mtk_dsi.c`, `mtk_dp.c`, `mtk_disp_ovl.c`,
   `mtk_disp_rdma.c`, `pwm-mediatek.c`) — puis seulement câbler les
   écritures, une à une, derrière les méthodes qui refusent aujourd'hui.
2. **Écritures GPIO** : `CM1406GPIO` (pinctrl@10005000) existe en sonde
   lecture seule ; il reste à revérifier les offsets par banque
   (pinctrl-mt8183.c) pour câbler `writeGpio()/setDirection()`, ce qui
   débloquera `CM1406Panel::powerOn()`, le reset IT61620 (GPIO127) et le
   backlight-enable (GPIO13). Même famille d'infrastructure :
   `CM1406IOMMU` (mm_iommu/SMI, verrou V3) et `CM1406GCE` (CMDQ) sont en
   sondes dans CM1406Soc.
3. **EDID AUX réel** dans `CM1406Display` (offsets `mtk_dp.c`) : les
   timings du panneau ne sont pas dans le DTS.
4. **Programmation vidéo** : `CM1406MDP::configureScanout()` (mutex →
   OVL → RDMA), `CM1406DSI::programVideoMode()`, bring-up IT61620,
   `CM1406DP::linkTrain()` (AUX/DPCD).
5. GPU/Metal : **bloqué en amont** — il faudrait un backend Metal pour
   Valhall, qui n'existe pas publiquement (voir `GRAPHICS.md` §4 pour le
   critère de sortie). Aucun fichier de ce dépôt ne peut le « compléter »
   par magie ; le stub `nil` est le comportement correct en attendant.

Chaque étape devra passer `check_graphics.sh`, la syntaxe
`build_all.sh`, les tests, et garder un statut honnête dans
`hardware/compatibility.json` (régénérer la matrice) — aucun passage en
`WORKING` sans journal matériel reproductible.
