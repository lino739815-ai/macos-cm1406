# Architecture — macos-cm1406

Vue d'ensemble du projet : faire booter macOS sur l'Acer Chromebook CM1406 via un
**chargeur UEFI**, en conservant le **bootloader UEFI déjà présent** sur la machine.

> **Correction d'architecture — MT8189 = ARM64.** Le processeur du CM1406 est un
> **MediaTek MT8189** (Kompanio 540, octa-core Cortex-A78/A55 + Mali-G57), un SoC
> **ARM64**. Le modèle pertinent est donc **Pectin (macOS arm64 sur ARM)**, pas
> Anathema (macOS x86_64 sur PC). Le loader est une **application UEFI arm64**
> (cible `aarch64-unknown-uefi`). Anathema reste une référence pour la structure
> du loader UEFI Rust, mais le kernel chargé est **arm64**.

## Concept

On ne remplace pas le démarreur du Chromebook. Le Chromebook dispose déjà d'un
**UEFI** (coreboot + payload UEFI, typique des Chromebooks — ici un **bootloader
UEFI perso** développé avec l'équipe). Ce UEFI est capable de booter des
applications UEFI sur des périphériques (USB, SSD interne). On exploite cette
capacité :

- une **clé USB** contient un **ESP** (partition EFI System, FAT32) avec notre
  **loader UEFI** (`cm1406-xboot`, en Rust, cible `aarch64-unknown-uefi`) ;
- le UEFI du Chromebook démarre l'application `cm1406-xboot` depuis la clé ;
- le loader prépare l'environnement (device tree, arguments de boot, collection de
  kexts) et démarre le **kernel macOS arm64** ;
- depuis la clé, un **installer** installe macOS + nos kexts sur le SSD interne et
  configure une **entrée UEFI** pour redémarrer ensuite sans la clé.

Le schéma suit la logique d'**Anathema** (loader UEFI qui démarre le kernel
macOS sans OpenCore), adaptée à **arm64** comme le fait **Pectin** :

```
UEFI firmware -> cm1406-xboot (loader, arm64) -> macOS arm64 kernel
                     |                                |
                     |  device tree + args           |  notre kext collection
                     v                                v
              commpage, sandbox,            storage, USB, APFS, ...
              amfi, runtime services          |
                                             v
                              Apple's launchd, dyld, WindowServer, ...
```

## Flux de boot global

```
                         +--------------------------------------+
                         |   UEFI du Chromebook (déjà présent)  |
                         |  coreboot -> UEFI payload            |
                         +------------------+-------------------+
                                          | boote l'app UEFI
                                          v
                            +-------------------------------+
                            |  cm1406-xboot  (loader Rust)   |
                            |  depuis la clé USB (ESP)        |
                            |                                |
                            |  1. init UEFI (console, vars)   |
                            |  2. charge le kernel macOS       |
                            |  3. assemble device tree         |
                            |  4. boot args + kext metadata   |
                            |  5. Jump au kernel               |
                            +-------------------+-------------+
                                              |
                                              v
                            +-------------------------------+
                            |  Kernel macOS x86_64 + kexts   |
                            |  (notre collection cm1406)     |
                            +-------------------+-------------+
                                              |
                                   launchd / installer
                                              |
                            +-------------------+-------------+
                            v
              SSD interne (macOS installé)  ou  installer -> install
```

## Composants

### 1. `bootloader/` — `cm1406-xboot` (Rust, cible `aarch64-unknown-uefi`)

Le chargeur UEFI. Inspiré d'`anathema-xboot` (structure) et du modèle `pectin`
(macOS arm64 sur ARM). Cible **arm64** car le MT8189 est un SoC ARM64.

Rôles :

- initialisation minimale UEFI (console, variables, langage de boot) ;
- **détection de la configuration** : clé USB en mode install, SSD interne en mode normal ;
- chargement du **kernel macOS arm64** ;
- construction de la **device tree** (MT8189 / CM1406) et des **arguments de boot** ;
- mise à jour de la **collection de kexts** (chemin vers le payload, args `-kext`) ;
- passage de main au kernel (`ExitBootServices` + jump) ;
- en mode install : lancer l'installer (shell UEFI ou application macOS installer).

Points clés à reprendre d'Anathema :

- pas d'OpenCore : le loader fournit lui-même le device tree, les args et la
  métadonnée des kexts ;
- gestion des composants macOS qui ne sont pas natifs (commpage, sandbox,
  AMFI, runtime services) ;
- le loader est un **binary UEFI standalone**, pas un kext.

> Phase 3 : handoff réel au kernel (crate `cm1406-xboot`). Le loader ouvre le
> filesystem UEFI, charge le kernel arm64 (mach-o, `LC_MAIN`), construit args +
> device tree, fait `ExitBootServices` + jump arm64. Le device tree complet
> MT8189 et les args de boot complets sont structurés, `TODO(phase 4)`.

### 2. `kexts/` — collection de kexts / drivers

Reprend la logique de **Pectin** (une collection de kexts assurant l'intégration
matérielle sur du matériel non-Apple). À prévoir pour le CM1406 :

- **ACPI / device tree** : descriptions des plateformes spécifiques ;
- **graphisme** : pilote de l'écran intégré (panel, backlight) ;
- **entrée** : clavier intégrée, pavé tactile ;
- **USB / stockage** : stockage interne (SSD, eMMC), ports USB ;
- **réseau** : Wi-Fi intégré, Ethernet si présent ;
- **audio** : sortie interne ;
- **batterie / gestion énergétique** : ACPI, gestion de la batterie ;
- **misc** : Chromebook-specific (touchpad, clavier chromebook, etc.).

### 3. `tools/` — installer / préparation (Python)

Inspiré de `pectin-prepare`. Rôles :

- **préparation de la clé USB** : formatage ESP (FAT32), écriture du loader,
  copie du payload macOS (kernel + kexts) ;
- **installation** : depuis l'environnement macOS sur la clé, partitionner le SSD
  interne, copier macOS + kexts, configurer le **boot via UEFI** (ajouter une
  entrée UEFI pointant vers `cm1406-xboot` sur l'ESP interne) ;
- **désinstallation / retour en ChromeOS** : nettoyer l'ESP et l'entrée UEFI.

### 4. Pipeline (voir `docs/PIPELINE.md`)

- acquisition / vérification de l'**image macOS** ;
- build du **loader** Rust ;
- build des **kexts** ;
- assemblage de la **clé USB**.

## Contrainte principale : garder le bootloader UEFI

Le Chromebook possède déjà un UEFI fonctionnel. La solution doit :

- **s'appuyer sur ce UEFI** pour démarrer `cm1406-xboot` (application UEFI sur
  l'ESP), et non le remplacer par un bootloader maison de bas niveau ;
- **ajouter une entrée UEFI** (via `bootmgr`/`Boot\` variables ou `Boot####`) pour
  macOS, de sorte qu'à l'alimentation le UEFI trouve et boote macOS sans clé USB ;
- **ne pas dépendre d'OpenCore** ni d'un firmware modifié de bas niveau (contraire
  à une approche de type « reflash du firmware »).

C'est ce qui rend le projet réversible : la clé USB est optionnelle après
installation, et le retour à ChromeOS se fait en retirant l'entrée UEFI de macOS.

## Décisions de conception

- **Rust pour le loader** : emprunt direct à Anathema ; sécurité et rendu
  UEFI propre, compilation vers `aarch64-unknown-uefi` (MT8189 = ARM64).
- **Python pour les outils** : rapidité de prototypage, par similarité avec
  `pectin-prepare`.
- **Kexts en C/C++** : format natif macOS pour les pilotes.
- **ESP partagé** : le loader et l'installer vivent sur une partition FAT32 UEFI,
  détectable par le UEFI du Chromebook et par l'installer.
- **Mode install vs mode normal** : une variable UEFI (ou un marker sur la clé)
  choisit entre « installer sur le SSD » et « démarrer macOS déjà installé ».

## Livrables par phase

1. **Architecture & docs** (fait).
2. **Squelette `bootloader/`** (fait) : crate Rust `cm1406-xboot` compilable en
   `aarch64-unknown-uefi` (+ `x86_64` pour dev), avec scripts de build et de
   test QEMU. Le handoff au kernel est en stub.
3. **Handoff réel au kernel** : device tree, args, chargement arm64, kexts,
   `ExitBootServices` + jump.
4. **Pipeline** — scripts pour obtenir/vérifier l'image macOS, build du loader, build des kexts.
5. **Installer** — `tools/` pour assembler la clé USB et installer sur le SSD interne.
6. **Kexts CM1406** — pilotes pour l'écran, clavier/pavé tactile, Wi-Fi, audio, batterie, etc.
7. **Premier boot sur le matériel réel.**

## Références

- Anathema : <https://github.com/summythq/anathema> — loader UEFI Rust, macOS sur PC (x86_64).
  Référence pour la **structure** du loader UEFI ; adapté à arm64.
- Pectin : <https://github.com/Cosmo/pectin> — macOS **arm64** sur matériel non-Apple,
  collection de kexts, installer `pectin-prepare`. Référence **directe** pour le
  MT8189 (ARM64).
