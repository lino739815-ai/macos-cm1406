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

## La clé ne boote pas (« flash terminé » mais rien ne démarre)

Le flash se termine dès que `dd` a écrit les octets ; encore faut-il que
depthcharge accepte le format. Chaîne exigée (source depthcharge/libvboot) :
GPT type ChromeOS-kernel → **vblock** (keyblock + préambule) → FIT avec
images `kernel` **et** `fdt` → Image arm64 (en-tête Linux, stage0 PIC).
Tout est construit automatiquement par `./install.sh` — **une clé flashée
par une version antérieure au correctif vblock ne bootera jamais :
`git pull` puis reflash.**

Vérifie dans l'ordre :

1. **Flags dev** (shell développeur, `Ctrl+Alt+T` → `shell`) :
   `sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0`, mode
   développeur actif, écran « OS verification is OFF », **Ctrl+U** au
   démarrage, clé branchée sur un port USB.
2. **Écran recovery rouge / « insère un support de recovery »** : boot USB
   non autorisé (flags) ou clé non vue comme amovible — certaines clés
   rapportent `RMB=0` et depthcharge les ignore pour Ctrl+U : essaie un
   autre port, puis une autre clé.
3. **Écran « Invalid external disk »** : format rejeté (voir ci-dessus) —
   reflash avec le dépôt à jour ; `install.sh` vérifie désormais la clé
   après écriture (GPT + début de KERN-A identiques à l'image).
4. **Après Ctrl+U, motif de test ou écran noir** : depthcharge éteint
   l'écran au handoff (backlight off, eDP en panne d'alimentation +
   muet, rail panneau coupé) ; le stage0 le restaure avant de boucler
   en sonde : rail → réinitialisation du TX eDP + EDID/AUX + **link
   training** (`boot/stage0/edp.c`, séquence firmware coreboot MT8189 —
   un simple dé-mute ne suffit pas, la coupure perd l'état du lien) →
   motif dans le FB coreboot → OVL → dé-mute vidéo → backlight.
   Bandes de couleur visibles = chaîne d'affichage restaurée. Si
   l'écran reste noir, le journal UART0 (`display_*=...`, `edp_*=...`)
   dira où la restauration s'est arrêtée (HPD jamais haut ? EDID KO ?
   training FAIL ?) : c'est ce journal qu'il faut rapporter.
   Sans adaptateur série USB-C, le stage0 affiche un **diagnostic par
   clignotements du backlight** en cas d'échec (répétés ~1 minute,
   compter les éclats) : `2` = HPD jamais haut (rail/panneau), `3` =
   panneau parti pendant le training, `4` = link training KO, `5` =
   adresse FB invalide, `6` = autre échec eDP. Motif fixe = succès.

5. **Cas Permux** (Debian 13 CM1406 installée en interne) : l'écran
   noir **ne vient pas de Permux**. Avec les flags GBB `0x19` du guide
   Permux, le bit « démarrage USB forcé » fait démarrer la clé en
   premier à chaque allumage (clé insérée = notre stage0 démarré,
   clé retirée = Permux). depthcharge éteint l'écran au handoff pour
   *tout* payload ; Linux (Permux) réentraîne l'eDP lui-même au boot,
   notre stage0 le fait maintenant aussi. Côté hôte, `install.sh`
   reconnaît Permux comme famille Debian (paquets + démontage des
   partitions de la clé avant flash, l'automontage du bureau pouvant
   sinon gêner l'écriture) : la clé construite sous Permux est
   identique à celle construite sous n'importe quelle Debian.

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
