# MEDIATEK MAC

**Recherche sur la possibilité de faire tourner macOS nativement sur un ASUS Chromebook
CM14 (CM1406), MediaTek MT8189, carte `google,tarkin`.**

> **État réel du projet, en une phrase : rien ne démarre.** Aucun noyau macOS n'a été
> exécuté sur cette machine, par ce projet ni, à notre connaissance, par quiconque
> publiquement. Ce dépôt contient une analyse, des outils de mesure et un payload de
> diagnostic — pas un système d'exploitation. Le test de boot Linux minimaliste en cours
est décrit juste ci-dessous ; l'étude macOS suit après.
---

## Lancer le test de boot (phase de test en cours)

> Le chantier actif n'est plus l'étude macOS ci-dessous : c'est **faire démarrer
> un Linux minimaliste sur le CM1406, depuis une clé USB**, puis l'y installer
> depuis le shell vt2. Tout se fait depuis les fichiers de ce dépôt — aucune
> Release à télécharger. Statut : `[EXPÉRIMENTAL]` — la construction du `.img`
> est vérifiée par tests et par CI ; le boot sur le matériel est ce que ce test
> doit confirmer (ou infirmer).

### 0. Prérequis

- CM1406 en **mode développeur** (message « OS verification is OFF » au démarrage).
- Une clé USB **≥ 8 Go** (elle sera effacée). N'utilisez jamais le disque interne.
- Un PC avec Python 3 pour construire le `.img` (ou le CM1406 lui-même : méthode A
  du protocole, plus longue).

### 1. Activer le boot USB (une seule fois, à la main)

Dans le shell développeur ChromeOS (Ctrl+Alt+T → `shell`) :

```sh
sudo crossystem dev_boot_signed_only=0
sudo crossystem dev_boot_usb=1        # si la variable est inconnue : dev_boot_external=1
crossystem dev_boot_usb dev_boot_signed_only   # doit afficher « 1 » puis « 0 »
```

Ces flags ne sont jamais réglés par nos scripts (règle du dépôt) : c'est vous
qui les posez, explicitement.

### 2. Construire le `.img`

- **Windows** : double-clic sur `tools\windows\build.bat` → `cm1406-shell.img`.
- **Linux/macOS** : `python3 tools/windows/build_img.py --out cm1406-shell.img`.

Le build télécharge l'image de recovery officielle Google (board TARKIN, md5
vérifié), re-signe le noyau stock en Python pur et assemble le `.img` (GPT :
p1 = noyau signé, relu et vérifié dans l'image ; p2 = rootfs). Comptez ~10 Go
d'espace libre la première fois. Détails : `tools/windows/README.md` ;
protocole complet : `docs/PROTOCOLE_TEST_USB.md`.

### 3. Flasher la clé

Avec balenaEtcher ou Rufus, ou :

```sh
dd if=cm1406-shell.img of=/dev/sdX bs=4M status=progress   # sdX = votre clé, vérifiez avec lsblk
```

### 4. Boot de test

Éteignez le CM1406, clé branchée, allumez, **Ctrl+U** à l'écran « OS verification
is OFF ». Attendu : le noyau ChromeOS stock démarre et un shell interactif apparaît
(prompt `cm1406:~#`, console et tty1 ; Ctrl+Alt+F2 = vt2, F3 = vt3). Essayez :
`lsblk`, `df -h`, `dmesg`, `installer` (menu J1, fonctions stub), puis `reboot`
ou `poweroff` pour quitter.

### 5. Installer CM1406 Linux sur la clé (depuis vt2)

Ctrl+Alt+F2, puis :

```sh
install-linux --dry-run   # aperçu du plan, rien n'est modifié
install-linux             # installe ; confirmation en tapant INSTALLER
```

Le script suit la même procédure que `install.sh` de boot-nixos-on-cm1406 :
préflight (carte, boot USB), choix du disque USB (clé de boot par défaut, une
2e clé USB possible, disque interne toujours refusé), artefact système
(`system.tar.gz` + sha256) copié et vérifié en RAM, GPT frais, formatage ext4,
noyau copié et vérifié, dépaquetage, reboot proposé. Au boot suivant, la bannière
annonce « CM1406 Linux (installe sur cette cle USB) » et le shell est déjà là.

### 6. Si ça ne démarre pas

- Journal de session : partition 2 de la clé, `/var/log/installer-boot.log`
  (lisible en montant la partition INSTALLER sous ChromeOS).
- Revérifiez l'étape 1 (flags), une clé ≥ 8 Go, et reconstruisez le `.img`.
- Pour restaurer les flags après les tests :
  `sudo crossystem dev_boot_usb=0 dev_boot_signed_only=1`.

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
| `tools/installer/build-usb-on-device.sh` | construit le `.img` de test sur le CM1406 (noyau stock re-signé lu sur la machine) ; livrable toujours un `.img` | `DEVELOPMENT` |
| `tools/windows/build.bat`, `tools/windows/build_img.py` | construisent le même `.img` depuis n'importe quel PC (Python pur ; recovery Google téléchargée au build, rien de constructeur dans le dépôt) | `DEVELOPMENT` |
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
