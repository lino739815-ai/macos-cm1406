# MEDIATEK MAC

**Recherche sur la possibilité de faire tourner macOS nativement sur un ASUS Chromebook
CM14 (CM1406), MediaTek MT8189, carte `google,tarkin`.**

> **État réel du projet, en une phrase : rien ne démarre.** Aucun noyau macOS n'a été
> exécuté sur cette machine, par ce projet ni, à notre connaissance, par quiconque
> publiquement. Ce dépôt contient une analyse, des outils de mesure et un payload de
> diagnostic — pas un système d'exploitation.

---

## Résultat de l'étude

| Question | Réponse | Détail |
|---|---|---|
| Le noyau ARM64 d'Apple peut-il tourner sur un CPU ARMv8.2 non-Apple ? | **oui, sur au moins une plateforme** (Raspberry Pi 5, projet Pectin) | `docs/PROJECT_COMPARISON.md` |
| Peut-il tourner sur MT8189 avec le firmware d'origine ? | **non démontré** — 4 verrous mesurables | `docs/FEASIBILITY.md` §9.2 |
| Un bureau macOS accéléré est-il possible sur Mali-G57 ? | **non en l'état** : aucun pilote Metal pour Mali n'existe | `docs/GRAPHICS.md` |
| Anathema est-il réutilisable ? | **non** pour ARM64 (projet x86_64) ; utile comme méthode | `docs/PROJECT_COMPARISON.md` |
| Un chargeur UEFI peut-il être utilisé ? | **non** : la plateforme n'a pas d'UEFI | `docs/BOOT_PROCESS.md` §7 |

**Conclusion honnête** : un portage complet n'est pas réalisable à court terme, et le
facteur limitant n'est pas le CPU mais **le GPU** et l'absence de chemin d'affichage non
accéléré sur macOS ARM64. Ce qui reste utile et réversible : **mesurer la plateforme**.

## Documents

| Document | Contenu |
|---|---|
| [`docs/FEASIBILITY.md`](docs/FEASIBILITY.md) | rapport de faisabilité, verrous V1–V4, conclusion argumentée |
| [`docs/HARDWARE.md`](docs/HARDWARE.md) | plateforme Tarkin, matrice de compatibilité générée, données à vérifier |
| [`docs/PROJECT_COMPARISON.md`](docs/PROJECT_COMPARISON.md) | Pectin vs Anathema vs Tarkin, verdicts `REUTILISABLE`/`ADAPTABLE`/`INCOMPATIBLE`/`NON VERIFIE` |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | architecture cible et organisation du dépôt |
| [`docs/BOOT_PROCESS.md`](docs/BOOT_PROCESS.md) | chaîne coreboot/depthcharge, FIT/vboot, protocole de test |
| [`docs/INSTALLER_USB.md`](docs/INSTALLER_USB.md) | clé USB bootable CM1406 éprouvée sur Linux (codebutnotnerd) et transposition honnête vers un installateur macOS |
| [`docs/PROTOCOLE_TEST_USB.md`](docs/PROTOCOLE_TEST_USB.md) | protocole d'essai de boot J1 pour un tiers : préparation, signature sur machine, journal de bord |
| [`docs/GRAPHICS.md`](docs/GRAPHICS.md) | Mali-G57, framebuffer → Metal, pourquoi c'est bloqué |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | jalons J0–J6, statuts, critères d'arrêt |
| [`docs/etude-portage-macos-cm1406.md`](docs/etude-portage-macos-cm1406.md) | analyse détaillée de départ (document de travail) |
| [`docs/prompt-agent-portage-cm1406.md`](docs/prompt-agent-portage-cm1406.md) | prompts d'exécution pour agents |
| [`docs/ALTERNATIVES.md`](docs/ALTERNATIVES.md) | si le but est d'**utiliser** macOS : les voies réalistes, et pourquoi le CM1406 n'en est pas une |
| [`docs/ANATHEMA_TRANSFER.md`](docs/ANATHEMA_TRANSFER.md) | ce qui se transfère d'Anathema vers ARM64 (et ce qui ne se transfère pas) |

## Code

| Chemin | Rôle | Statut |
|---|---|---|
| `tools/handoff/macho.py` | lecture Mach-O ARM64 / fat / fileset (kernelcache), lecture seule | `DEVELOPMENT` |
| `tools/handoff/boot_args.py` | encodeur `boot_args` **ARM64** conforme à `pexpert/arm64/boot.h` (testé) | `DEVELOPMENT` |
| `tools/device-tree/fdt.py`, `dts_scan.py`, `extract_dtb.py` | parseur DTB, résumé JSON, extraction depuis une image | `DEVELOPMENT` |
| `tools/hardware-info/collect.sh` | inventaire ChromeOS lecture seule, identifiants masqués | `DEVELOPMENT` |
| `boot/architecture/stage0/` | payload de mesure : registres CPU, DT, journal, reset PSCI | `DEVELOPMENT` (compilé sur hôte via zig cc, jamais exécuté) |
| `boot/`, `kernel/`, `graphics/`, `hardware/` | notes d'ingénierie par domaine | `RESEARCH` |

## Vérifier le dépôt

```sh
scripts/check.sh
```

Cela exécute les tests unitaires (stdlib uniquement), vérifie que la matrice de
compatibilité est cohérente avec `hardware/compatibility.json`, et vérifie qu'aucun script
ne peut flasher, formater ou affaiblir le démarrage vérifié.

## Règles

* **Aucune écriture** sur le firmware, sur l'eMMC ou sur une partition interne. Les essais
  se font sur une clé USB, en mode développeur.
* **Aucun résultat inventé.** Un composant n'est `WORKING` qu'avec un journal reproductible.
* **Aucun fichier Apple** dans le dépôt.

Voir [`AGENTS.md`](AGENTS.md) et [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Licence et cadre légal

Code sous MIT (`LICENSE`). Ce dépôt ne contient aucun logiciel Apple, firmware ou binaire
constructeur. **macOS est licencié par Apple pour le matériel de marque Apple uniquement**
(contrat macOS §2.J) : ce projet est une recherche sur le fonctionnement de la plateforme,
pas un moyen d'installer macOS. Projet indépendant, non affilié à Apple, MediaTek, Google,
ASUS, Pectin ou Anathema.
