# INSTALL_USB — clé de test CM1406 (3 étapes, à la manière du N1X)

## Vue d'ensemble

| Étape | Où | Quoi |
|---|---|---|
| Stage 1 (hôte) | PC Linux/macOS/Windows | `scripts/build_all.sh` → image GPT USB |
| Stage 2 (appareil) | CM1406, shell ChromeOS dev | `installer/stage2/cm1406-install` (optionnel : reconstruction sur place) |
| Stage 3 (macOS) | premier boot macOS | `installer/stage3/` plists + `cm1406-firstboot.sh` |

## Stage 1 — construire et écrire la clé

**Automatique (toutes distros Linux)** : `./install.sh` installe les
dépendances, teste, construit et audite les graphiques ;
`./install.sh --flash /dev/sdX` ajoute l'écriture de la clé (gardes +
confirmation `FLASHER`, refus des disques internes). Voir `install.sh
--help`.

Manuel :

```sh
scripts/build_all.sh
# écrire build/cm1406-usb.img sur une clé USB externe (>= 1 Go, EFFACÉE)
# balenaEtcher / Rufus / dd if=build/cm1406-usb.img of=/DEV/DE_LA_CLE
```

Boot/priorité (Ctrl+U vs Ctrl+D) et sort de ChromeOS :
[`DUAL_BOOT.md`](DUAL_BOOT.md).

## Sur la machine (une seule fois)

Mode développeur ChromeOS (⚠️ efface le disque interne : sauvegarder avant),
puis dans le shell développeur :

```sh
sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0
crossystem dev_boot_usb dev_boot_signed_only   # doit afficher 1 puis 0
```

## Boot de sonde

Clé branchée, extinction, allumage, **Ctrl+U** à l'écran « OS verification
is OFF ». Attendu phase sonde : le journal stage0 sur UART0 (voir
`docs/BOOT_PROCESS.md`). Sans adaptateur série, archiver l'écran et les
flags ; le journal UART reste la référence.

## Stage 2 (optionnel, reconstruction sur l'appareil)

Depuis le shell ChromeOS dev, avec le dépôt sur la clé :

```sh
sh installer/stage2/cm1406-install --fit build/payload.fit --target /dev/sdX           # dry-run
sh installer/stage2/cm1406-install --fit build/payload.fit --target /dev/sdX --execute  # confirmation INSTALLER
```

Refus explicite des classes internes (`/dev/mmcblk*`, `/dev/nvme*`,
`/dev/vd*`, boucles…) et de tout disque ni USB ni amovible ou contenant le
système monté : jamais d'écriture sur le disque interne. La lettre
d'énumération ne compte pas — une clé USB en `/dev/sda` (premier disque sd)
est acceptée si `lsblk` la déclare USB, un SATA interne en `/dev/sda` ne
l'est pas (`installer/tools/validate_usb.sh`).

## Installateur sur l'appareil (VT2 — opt-in, destructif gardé)

Depuis VT2 sous ChromeOS (ou un Linux live), `installer/device/cm1406-device-install.sh`
installe le payload sur l'eMMC **interne** et efface ChromeOS — uniquement
avec `--execute`, un bundle macOS présent (`./install.sh --with-mac-bundle …`)
et deux confirmations tapées ; dry-run par défaut, refus si la source est la
sonde seule. Procédure complète, dangers et recovery :
[`INSTALLER_DEVICE.md`](INSTALLER_DEVICE.md). Le stage2 ci-dessus reste le
chemin **USB-seul**, sans aucune écriture interne.

## Restauration des flags

```sh
sudo crossystem dev_boot_usb=0 dev_boot_signed_only=1
```
