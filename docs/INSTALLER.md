# Installer / clé USB

Ce document décrit le fonctionnement de la **clé USB de démarrage** et de
l'**installer**, inspiré de `pectin-prepare`.

## Structure de la clé USB

La clé est partitionnée avec une **partition EFI System (ESP)** en FAT32 :

```
ESP (FAT32)
├── EFI/
│   └── BOOT/
│       └── cm1406-xboot.efi      # loader UEFI (Rust)
├── cm1406-payload/
│   ├── kernel                     # kernel macOS (x86_64)
│   ├── kexts/                     # collection de kexts cm1406
│   └── boot.args                  # arguments de boot par défaut
└── cm1406-install/               # installer (app macOS / shell UEFI)
```

Le UEFI du Chromebook détecte l'ESP et boote `cm1406-xboot.efi`.

## Modes

Le loader détermine son mode depuis :

- une **variable UEFI** (`cm1406.mode` = `install` | `normal`), ou
- un **marker** sur la clé (fichier `INSTALL` sur l'ESP).

- **Mode install** : le loader démarre le kernel macOS en mode install ;
  `launchd` lance `cm1406-install`.
- **Mode normal** : le loader démarre macOS classique (déjà installé ou
  payload sur la clé).

## Flux d'installation

1. **Préparation** (sur une machine de build) :
   - formatage de la clé en ESP FAT32 ;
   - écriture de `cm1406-xboot.efi` ;
   - copie du payload (kernel + kexts + args) ;
   - mise en place de l'installer.

2. **Boot** : insérer la clé, allumer le Chromebook. Le UEFI boote le loader.

3. **Installer** (`cm1406-install`) :
   - détection du SSD interne (et/ou eMMC) ;
   - **partitionnement** : création d'une ESP interne + un volume macOS ;
   - copie de macOS et des kexts ;
   - création de l'**entrée UEFI** pour booter `cm1406-xboot` depuis l'ESP interne ;
   - (optionnel) mise à jour de la variable `cm1406.mode` = `normal`.

4. **Redémarrage** : retirer la clé, le UEFI boote macOS depuis l'ESP interne.

## Retour en ChromeOS / désinstallation

- via l'installer : **Remove** supprime l'ESP interne et l'entrée UEFI de macOS ;
- manuellement : effacer la partition ESP interne et l'entrée `Boot####`.

## Précautions

- **L'installation effacera le disque interne**. Prendre une sauvegarde.
- L'installateur doit vérifier l'image macOS avant écriture (vérification
  d'intégrité, comme Pectin le fait).
- Prévoir un chemin de retour en ChromeOS clair et documenté.
