# macos-cm1406 — macOS ARM64 sur ASUS Chromebook CM14 (MT8189 / Tarkin)

**Portage de macOS (noyau XNU ARM64) sur ASUS Chromebook CM14 `CM1406`
(MediaTek MT8189, carte `google,tarkin`), reconstruit de zéro sur le modèle
du projet [`macos_n1x`](https://github.com/merckhung/macos_n1x) : payload de
boot EL2→EL1, shim noyau, kext SoC, framebuffer, démons utilisateurs,
installeur en 3 étapes.**

> [!CAUTION]
> **État réel : rien ne démarre encore.** Aucun noyau macOS n'a été exécuté
> sur CM1406, par ce projet ni, à notre connaissance, par quiconque
> publiquement. Ce dépôt contient le **payload de sonde** (bootable en
> `Ctrl+U` sur clé USB), les outils et les **pilotes en développement** —
> pas un système d'exploitation. Le premier livrable vérifiable est le
> journal UART du stage0 (voir `docs/BOOT_PROCESS.md`). Lisez
> `docs/FEASIBILITY.md` avant de croire quoi que ce soit.

## Pourquoi une reconstruction ?

L'ancien contenu de ce dépôt partait d'une étude de faisabilité. La
reconstruction repart de zéro en suivant l'architecture du projet N1X
(qui fait tourner macOS 27 nu sur un ASUS ProArt P14 NVIDIA N1X), **avec
les données réelles du CM1406 extraites des DTS amont** (Google, GPL-2.0
OR MIT) : registres, IRQ, variantes de SKU — rien n'est inventé.

| | N1X (référence) | CM1406 (ici) |
|---|---|---|
| Plateforme | ASUS ProArt P14, NVIDIA N1X (GB20B) | ASUS CM14, MediaTek MT8189 |
| Firmware | UEFI (pas de Secure Boot requis) | coreboot + TF-A + depthcharge (dev mode) |
| Chargeur | `n1xboot.efi` + `n1xboot.elf` | FIT depthcharge + `boot/stage0` |
| GPU | NVIDIA Blackwell → Metal natif (`NVMetal`) | Mali-G57 → **aucun Metal** (`BLOCKED`) |
| Wi-Fi | MT7925 | MT7925 (même puce, mêmes firmwares) |
| Bureau | accéléré | framebuffer linéaire seul candidat |

## Démarrage rapide — une seule commande

### Étape 1 — sur l'hôte Linux : tout, automatiquement

```sh
sudo bash install.sh
```

C'est la seule commande à taper : dépendances selon la distro, tests,
build, **détection automatique de la clé USB** (seuls les disques USB
amovibles sont candidats — les disques internes sont exclus) et flash de
la clé après confirmation de son nom. Alternatives :

```sh
./install.sh --flash /dev/sdX       # clé choisie à la main (confirmation FLASHER)
./install.sh --check-only           # dépendances + tests seulement
```

### Étape 2 — sur le CM1406 : Wi-Fi, macOS téléchargé et patché sur place

Depuis VT2 (ChromeOS, mode développeur) ou une fois l'archive dézippée :

```sh
tar -xzf cm1406-device-installer.tar.gz
sudo sh cm1406-device-installer/cm1406-device-install.sh --download-macos --ipsw-url <URL-IPSW>
```

L'installateur demande le Wi-Fi si le réseau est injoignable, télécharge
l'IPSW macOS (URL aussi via `CM1406_IPSW_URL` ou fichier `ipsw-url.txt`),
extrait le kernelcache, applique les correctifs VMAPPLE **sur l'appareil**,
reconstruit le bundle + FIT, pose le marqueur de bundle et vérifie les
SHA-256. Limite v1 assumée : les IPSW où le kernelcache n'existe qu'à
l'intérieur des images `.dmg` scellées chiffrées sont refusés avec un
message explicite — extraction sur l'hôte + `--with-mac-bundle` classique
dans ce cas. Aucun binaire Apple n'est jamais commité : téléchargé
uniquement au moment de l'installation.

### Étape 3 — écriture sur l'eMMC interne (gardée, jamais automatique)

```sh
./install.sh --with-mac-bundle <kernelcache patche> <adt> <boot_args>   # voie hôte classique
sudo sh cm1406-device-install.sh --execute --target /dev/mmcblkX          # sur l'appareil
```

Dry-run par défaut ; l'exécution exige le marqueur de bundle, une cible
différente de la source, la saisie du nom exact de la cible et la phrase
`EFFACE-CHROMEOS-ET-INSTALLE-MACOS`. **Garde la clé de recovery ChromeOS
avant** : l'effacement est définitif. Procédure complète et dangers :
[`docs/INSTALLER_DEVICE.md`](docs/INSTALLER_DEVICE.md).

Équivalent manuel :

```sh
pip install ziglang
scripts/build_all.sh        # stage0 + FIT + image USB dans build/
scripts/check.sh            # tests, matrice, sécurité, build stage0
scripts/check_graphics.sh   # inventaire des pilotes graphiques
```

Dual-boot et priorité de boot sur Chromebook — fonctionnement réel
(Ctrl+U/Ctrl+D, pas de priorité persistante) et pourquoi ChromeOS n'est supprimé que par l'installateur appareil
gardé (étape 3), jamais automatiquement depuis l'hôte :
[`docs/DUAL_BOOT.md`](docs/DUAL_BOOT.md).
Inventaire graphiques vérifié : [`docs/GRAPHICS_DRIVERS.md`](docs/GRAPHICS_DRIVERS.md).

Si tu n'utilises pas l'auto-flash, écris `build/cm1406-usb.img` sur une
clé USB externe (≥ 1 Go, effacée). Active le mode développeur sur le
CM1406, pose les flags à la main :

```sh
sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0
```

Clé branchée, extinction, allumage, **Ctrl+U**. Attendu (phase sonde) :
le journal du stage0 sur l'UART0 — EL courant, registres ID, `CNTFRQ`,
mémoire, GIC. Protocole complet : `docs/INSTALL_USB.md`,
`docs/BOOT_PROCESS.md`.

## Matériel (extraits DTS — détail dans `docs/HARDWARE.md`)

- **CPU** : 6× Cortex-A55 @2,0 GHz + 2× Cortex-A78, ARMv8.2, PSCI-1.0 (SMC).
- **GICv3** : dist `0x0C000000`, redist `0x0C400000` ; **timer** PPI 13/14/11/10.
- **eMMC** MSDC `0x11230000` (HS200) ; **USB** 5× xHCI (SSUSB0..4 + hub interne) ;
  **PCIe** `0x112F0000` → **MT7925** Wi-Fi 7/BT.
- **GPU** Mali-G57 Valhall JM — `BLOCKED` (pas de Metal).
- **Écran** eDP 4 voies HBR2 + backlight PWM ; HDMI via IT61620 ; DP USB-C.
- **Audio** AFE + **RT5650** (DTS Tarkin) ; clavier via cros_ec SPI0
  (variantes US/CA-FR) ; pavé/tactile par sondage de variantes.

## Architecture du dépôt

| Path | Contenu |
|---|---|
| `boot/stage0/` | payload depthcharge (sonde UART puis descente EL1) |
| `boot/fit/` | assembleur de bundle + constructeur FIT |
| `macos/cm1406/soc/` | pilotes SoC MT8189 (plateforme, eMMC, USB, PCIe, EC, I2C-HID, eDP, HDMI, audio, batterie, Wi-Fi, GPU sonde) |
| `macos/cm1406/xnu/` | patcher du kernelcache VMAPPLE + shim EL1 |
| `macos/cm1406/user/` | démons (Wi-Fi, BT firmware, luminosité) |
| `macos/graphics/` | framebuffer linéaire `IOMobileFramebufferLegacy` |
| `macos/metal/` | plugin Metal : stub honnête `BLOCKED` (voir `docs/GRAPHICS.md`) |
| `installer/` | stage1 hôte (USB GPT + `detect_usb.sh`), installateur VT2 de l'appareil (Wi-Fi, téléchargement, patch, écriture eMMC gardée), stage3 (plists) |
| `tools/` | DTB→ADT, `boot_args`, Mach-O, inventaire lecture seule |
| `hardware/` | inventaire machine épinglé (`compatibility.json` → matrice) |
| `firmware/` | firmwares MT7925 redistribuables (SHA-256) ; externe documenté |

## Statuts honnêtes

Aucun composant n'est `WORKING` : tout est `DEVELOPMENT`, `RESEARCH`,
`BLOCKED` (GPU/Metal) ou `NOT POSSIBLE` (Secure Enclave), dans
`hardware/compatibility.json`. Un statut `WORKING` exigera un journal
reproductible (commande, date, matériel) — règle `AGENTS.md`.

La suite de tests du dépôt compte 59 tests unitaires (détection USB,
téléchargement/extract/patch/reconstruction sur IPSW synthétique,
écriture GPT+FIT sur fichier factice, refus sans bundle/cible/canal…).
`[EXPÉRIMENTAL, testé en bac à sable]` : aucun téléchargement réel ni
boot XNU n'a encore été observé sur matériel réel.

## Règles du dépôt

- **Aucune écriture sur le firmware** : la NOR du BIOS (SPI) est
  intouchable, sans exception. L'hôte n'écrit jamais un disque interne ;
  seule exception gardée : l'installateur VT2 de l'appareil écrit le
  payload sur l'eMMC avec `--execute`, marqueur de bundle, cible ≠ source
  et double confirmation tapée (étape 3 ci-dessus).
- **Aucun fichier Apple** dans Git : kernelcache/IPSW fournis localement
  ou téléchargés au moment de l'installation sur l'appareil.
- **Aucun résultat inventé** : compilation ≠ boot, sonde ≠ pilote prouvé.

## Licence et cadre légal

Code sous MIT (`LICENSE`). Firmwares MT7925 redistribués sous
`LICENCE.mediatek` (voir `firmware/`). Ce dépôt ne contient aucun logiciel
Apple. **macOS est licencié par Apple pour le matériel de marque Apple
uniquement** (contrat macOS §2.J) : projet de recherche sur le
fonctionnement de la plateforme, pas un moyen d'installer macOS.
Projet indépendant, non affilié à Apple, MediaTek, Google, ASUS, ni au
projet `macos_n1x` (cité comme référence d'architecture).
