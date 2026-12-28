# GRAPHICS — du framebuffer à Metal sur Mali-G57 MC2

> **Statut global** : `BLOCKED` pour l'accélération ; `RESEARCH` pour l'affichage simple.
> **Aucun développement graphique n'est planifié.** Ce document explique pourquoi, et ce qui
> resterait théoriquement possible.

## 1. Distinguer cinq choses

| Niveau | Définition | État sur TARKIN | Prérequis |
|---|---|---|---|
| **Affichage simple** | allumer la dalle interne, afficher une image fixe | `RESEARCH` | pilote eDP/DSI + timing panneau |
| **Framebuffer** | surface mémoire que le CPU remplit, scannée par le contrôleur | `RESEARCH` | idem + description du scanout |
| **Accélération 2D** | blits, remplissages, curseur matériel | `BLOCKED` | pilote GPU 2D ou composition CPU suffisante |
| **Accélération 3D** | rendu de scènes, shaders | `BLOCKED` | pilote GPU + compilateur de shaders |
| **Metal** | API qu'utilise le compositeur de macOS | `BLOCKED` | pilote Metal complet + compilateur AIR→ISA |

Distinguer ces niveaux est essentiel : « l'écran s'allume » ne signifie **pas** « macOS affiche un
bureau ».

## 2. Ce que macOS ARM64 exige du GPU

`[DÉMONTRÉ]` par l'analyse de Pectin :

* le compositeur (WindowServer / QuartzCore) **dessine via Metal** ; Pectin écrit un pilote Metal
  dédié pour que le bureau s'affiche, avec plan curseur, formats de surface, heaps, ordonnancement
  des jobs (`docs/runtime.md` §Desktop compositing) ;
* il faut aussi publier des propriétés de display précises (ICC off, format BGRA) ;
* Pectin doit **mentir** sur la présence d'une machine virtuelle (`kern.hv_vmm_present = 0`) pour
  que WindowServer dessine en BGRA au lieu de RGBA16Float.

Aucun document public ne démontre un chemin **non-Metal** pour WindowServer sur ARM64. Anathema
obtient un bureau **sans accélération** sur x86 — ce n'est pas transposable : la pile ARM64 est
différente.

⇒ **Verrou V4** : si WindowServer exige un device Metal sur ARM64, alors « bureau macOS » et
« pilote Metal » sont le même problème.

## 3. Ce que Pectin a fait (l'étalon d'effort)

| Sous-ensemble | Lignes (approx.) | Contenu |
|---|---|---|
| `graphics/metal/` | ≈19 400 | client Metal, nœuds IOAccelerator, heaps, textures, jobs |
| `graphics/v3d/` | ≈7 900 | soumission VideoCore VII, packing de commandes, jobs de rendu (adapté de Mesa) |
| `graphics/compiler/` | ≈23 800 | AIR → NIR → ISA, tables BC6H/BC7, passe Metal |
| `drivers/display/` | ≈11 900 | HDMI/BCM2712, EDID, timings, curseur, matrices de couleur |
| `drivers/gpu/` | (inclus) | service GPU, tables de pages, complétion |

Conditions de ce succès : GPU **documenté** (VideoCore VII), outillage **Mesa** existant, et une
lignée de travail (Project Malum) réutilisée. `ACKNOWLEDGMENTS.md` le dit explicitement.

## 4. La cible : Mali-G57 MC2 (Valhall)

| Aspect | Situation | Conséquence |
|---|---|---|
| ISA | non documentée par ARM ; connue par reverse engineering (Panfrost/Panthor) | pas de base « propre » pour un backend |
| Compilateur | Mesa/Panfrost compile NIR→ISA Mali | réutilisable **côté Linux**, pas côté Metal |
| Metal | API propriétaire ; seul Apple l'implémente | il faudrait écrire client + compilateur AIR→Mali |
| Drivers macOS existants | aucun | rien à adapter |
| Puissance | ≈243 GFLOPS FP32 | même en cas de succès, très loin d'un GPU Apple |

### Chemins théoriques, honnêtement évalués

1. **Pilote Metal natif sur Mali** — années de travail, ISA non documentée, aucun précédent public.
   Verdict : `BLOCKED`, pas de plan.
2. **GPU paravirtualisé** — macOS en VM utilise un device paravirt fourni par l'hôte. Ici, il n'y a
   pas d'hôte Apple ; écrire ce device en logiciel revient à écrire un rasterizer complet.
   Verdict : `THÉORIQUE`, sans intérêt pratique.
3. **Framebuffer seul, composition logicielle** — possible en théorie si WindowServer accepte un
   device sans accélération sur ARM64. **Non démontré** ; c'est le seul chemin qui vaudrait un
   essai, et il ne coûte rien à étudier : il suffit de constater le comportement de WindowServer
   sur un système où aucun device Metal n'est publié.
   Verdict : `RESEARCH` — c'est le verrou V4.
4. **Rien** — état actuel. Verdict : `BLOCKED`.

## 5. Ordre de travail si un jour V4 est favorable

1. pilote display minimal (mode unique, double buffer, curseur logiciel) → voir une image ;
2. entrée clavier/pavé → session utilisable sans GPU ;
3. composition logicielle si macOS l'accepte ;
4. accélération 2D éventuelle ;
5. 3D/Metal : hors périmètre, sans échéance.

## 6. Ce que ce document interdit

* Annoncer « accélération graphique » comme objectif planifié.
* Réutiliser `graphics/*` de Pectin sur Mali.
* Considérer qu'un pilote DRM Linux existant constitue une base pour un pilote macOS.

## 7. Références

* Pectin : `docs/runtime.md` (composition, ICC, cursor), `docs/displays.md`, `graphics/*`,
  `drivers/display/*`, `ACKNOWLEDGMENTS.md` (Mesa/LLVM).
* Anathema : `README.md` (état de l'accélération selon les PC), `docs/qemu-patches.md`.
* Mesa : pilotes V3D (VideoCore) et Panfrost (Mali) — cités, non copiés.
