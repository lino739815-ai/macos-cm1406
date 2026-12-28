# ROADMAP — jalons, critères d'arrêt, statuts

> **Statut** : `RESEARCH`. Aucune date n'est promise : une date inventée est un mensonge de plus.
> Chaque jalon a un **critère de sortie mesurable** et un **critère d'arrêt**.

## 0. Principes

* Un jalon ne commence que si le précédent est `WORKING` ou explicitement `PARTIAL` avec accord écrit.
* Le projet **s'arrête proprement** si un verrou dur tombe (voir §4).
* Tout jalon produit : code + test + entrée de journal + mise à jour de `hardware/compatibility.json`.

## 1. Jalons

### J0 — Inventaire (statut : `DEVELOPMENT`)

| Tâche | Livrable | Critère de sortie |
|---|---|---|
| collecte lecture seule sur ChromeOS | `tools/hardware-info/collect.sh` + rapport | board `google,tarkin` confirmé, rapport complet, identifiants masqués |
| parseur de Device Tree | `tools/device-tree/fdt.py` + `dts_scan.py` | tests unitaires verts (`tests/test_fdt.py`) |
| matrice de compatibilité | `hardware/compatibility.json` → `docs/HARDWARE.md` | `scripts/gen_matrix.py --check` vert |
| garde-fous | `tests/test_scripts_safety.py` | aucun script destructif détecté |

### J1 — stage0 sur la machine (statut : `RESEARCH`)

| Tâche | Critère de sortie |
|---|---|
| construction d'un FIT contenant stage0 | image produite, hash enregistré |
| boot USB en mode dev (`Ctrl+U`) | stage0 s'exécute |
| journal lisible | `current_el`, `midr`, `id_aa64isar0/1`, `id_aa64pfr0`, `id_aa64mmfr0`, `/memory`, version GIC |
| retour arrière vérifié | `crossystem dev_boot_usb=0` testé et documenté |

**Critère d'arrêt J1** : impossible d'obtenir un journal après 3 canaux essayés ⇒ réévaluer.

### J2 — Décision sur les verrous (statut : `NOT STARTED`)

| Verrou | Mesure | Si échec |
|---|---|---|
| V1 EL2 | `current_el == 2` | sans EL2 : patchs EL1 seulement ⇒ effort multiplié, réévaluation |
| V2 GICv3 | version + test de livraison d'IRQ | pas d'IRQ ⇒ pas de noyau ⇒ arrêt |
| V3 DMA 16 KiB | capacités SMI/M4U + test mémoire | blocs inutilisables ⇒ arrêt partiel |
| V4 sans Metal | comportement de WindowServer ARM64 sans device Metal | pas de bureau ⇒ arrêt du volet « produit » |

**Aucun développement de J3+ n'est autorisé avant que V1–V4 soient documentés.**

### J3 — Handoff et XNU en console (statut : `NOT STARTED`, conditionné)

DT Apple, `boot_args`, trust cache, shim EL1, entrée XNU, journal UART. Critère : XNU imprime son
banner et atteint `bsd_init` ou panique explicitement, de façon reproductible.

### J4 — Stockage + userspace (statut : `NOT STARTED`)

USB/xHCI → volume APFS → `launchd` → `loginwindow` (sans affichage si nécessaire, via console).

### J5 — Affichage et entrée (statut : `NOT STARTED`)

Pilote eDP (mode unique) + clavier EC + pavé I²C-HID. Critère : session visible et utilisable au
clavier.

### J6 — Confort (statut : `NOT STARTED`)

Réseau (USB Ethernet d'abord), audio, thermique/DVFS, eMMC.

### Hors périmètre, sans échéance

GPU/Metal (`BLOCKED`), Secure Enclave (`NOT POSSIBLE`), veille, App Store, mises à jour Apple.

## 2. Ce que « terminé » veut dire

| Statut | Sens exact |
|---|---|
| `NOT STARTED` | rien n'existe |
| `RESEARCH` | analyse/documentation, aucun code exécutable sur la cible |
| `DEVELOPMENT` | du code existe, **jamais exécuté sur la cible** |
| `TESTING` | exécuté au moins une fois, résultat non encore reproduit |
| `WORKING` | reproduit ≥ 2 fois, journal archivé, procédure documentée |
| `PARTIAL` | une partie du comportement seulement (ex. écran allumé, pas de composition) |
| `BLOCKED` | dépendance externe absente (pilote inexistant, information manquante) |
| `NOT POSSIBLE` | impossibilité structurelle démontrée |

## 3. Risques de dérive

1. **Optimisme de façade** : annoncer un jalon « presque fini ». Contre-mesure : critères de sortie
   binaires, journal obligatoire.
2. **Périmètre mouvant** : ajouter le GPU « pour faire joli ». Contre-mesure : hors périmètre écrit.
3. **Travail non testable** : écrire des pilotes sans cible mesurée. Contre-mesure : J1 avant J3.

## 4. Conditions d'arrêt du projet

Le projet s'arrête, et le dit, si :

* V2 échoue (pas d'interruptions exploitables) ;
* V3 échoue sur un bloc indispensable (stockage ou affichage) sans contournement ;
* V4 échoue **et** l'objectif est un bureau utilisable ;
* les règles de sécurité (`AGENTS.md`) ne peuvent plus être respectées.

Dans ces cas, `docs/FEASIBILITY.md` §13 et ce document sont mis à jour avec la mesure qui a
tranché — c'est le résultat, et il est utile.
