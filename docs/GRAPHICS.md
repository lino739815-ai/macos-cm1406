# GRAPHICS — Mali-G57, Metal, et le framebuffer linéaire

## 1. Le fait bloquant

Le GPU du CM1406 est un **ARM Mali-G57 (Valhall JM)** (`gpu@13000000`,
`arm,mali-valhall-jm`). Le bureau macOS ARM64 se compose via **Metal** :
WindowServer exige un `MTLDevice`. Or :

- aucun backend Metal pour Mali n'existe publiquement (ni Apple, ni ARM,
  ni un projet open-source abouti) ;
- l'ISA Valhall n'est pas documentée : elle est connue par le reverse
  engineering Linux (Panfrost/Panthor) — un pilote DRM Linux, pas Metal ;
- écrire un compilateur AIR→Valhall + un pilote Metal est un projet de
  recherche de plusieurs années (le projet de référence N1X a dépensé un
  compilateur complet… sur un GPU dont le constructeur publie ses pilotes).

**Conséquence** : `macos/metal/` contient un plugin qui retourne `nil` et
journalise `BLOCKED` — jamais un faux device. Statut GPU : `BLOCKED`.

## 2. Ce qui est tenté à la place

`macos/graphics/CM1406Framebuffer` (IOMobileFramebufferLegacy) : un
framebuffer linéaire sur le scanout laissé par depthcharge. Deux limites
connues :

1. la programmation OVL/RDMA/eDP (`mtk_drm`) n'est pas encore câblée —
   le pilote publie la géométrie (EDID) et le scanout hérité ;
2. le comportement de WindowServer SANS device Metal sur une build
   VMAPPLE est inconnu (verrou V4 de `docs/FEASIBILITY.md`) : il peut
   dessiner en logiciel, refuser de démarrer, ou rester noir.

## 3. Affichage concret (ce qui existe dans les DTS)

- eDP 4 voies HBR2 (5,4 Gbps/voie) via `edp-tx@11B70000`, panneau
  `edp-panel` (timings par EDID/AUX — absents du DTS, à lire au boot) ;
- rétroéclairage `pwm-backlight` 0..1023 (défaut 576, 2 kHz) ;
- HDMI via DSI0 → bridge ITE IT61620 ; DP via `dp-tx` (USB-C) ;
- plafond externe annoncé par la fiche SoC : pas de 4K60.

## 4. Critère de sortie du blocage

Un backend Metal Mali amont crédible (ex. projet type PanVK exposant une
interface exploitable), ou une preuve que la build VMAPPLE cible accepte
un compositeur purement logiciel durable. D'ici là, aucun développement
ne **suppose** un bureau accéléré.
