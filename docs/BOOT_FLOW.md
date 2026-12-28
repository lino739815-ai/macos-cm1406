# Flux de boot détaillé

Ce document détaille la chaîne de démarrage, du UEFI du Chromebook jusqu'au
démarrage de macOS, en conservant le bootloader UEFI existant.

> **MT8189 = ARM64.** Le loader et le kernel chargé sont **arm64** (cible
> `aarch64-unknown-uefi`), modèle **pectin**. Anathema reste une référence de
> structure (loader UEFI sans OpenCore) mais adaptée à arm64.

## Étapes

### 1. POST / coreboot -> UEFI

Le Chromebook CM1406 démarre par **coreboot**, qui charge un **payload UEFI**.
Ce UEFI est **déjà présent et fonctionnel** (un **bootloader UEFI perso**
développé avec l'équipe) ; on ne le remplace pas.

À l'alimentation, l'UEFI :

- initialise le matériel (CPU arm64 MT8189, RAM, contrôleur de stockage, écran);
- charge ses variables de boot et ses entrées `Boot####`;
- sélectionne la **priorité de boot** (SSD interne en priorité après
  installation, clé USB en priorité pour le schéma d'installation).

### 2. Démarrage de `cm1406-xboot`

Le UEFI trouve l'application `cm1406-xboot.efi` sur l'**ESP** (partition EFI
System, FAT32) de la clé USB (ou du SSD interne après installation) et y passe
la main.

Le loader UEFI (Rust, arm64) :

1. **Init UEFI** : console, langage de boot, variables ;
2. **Mode** : lit une variable UEFI ou un marker pour savoir s'il est en
   *install* (clé USB) ou en *normal* (SSD interne);
3. **Recherche du payload** : localise le kernel macOS arm64 et la collection de
   kexts sur l'ESP / le volume payload ;
4. **Préparation** :
   - chargement du **kernel arm64** ;
   - construction de la **device tree** (MT8189 / CM1406) ;
   - génération des **arguments de boot** (`-s`, `-x`, chemins de kexts, etc.);
   - mise à disposition de la **métadonnée de la collection de kexts** ;
5. **`ExitBootServices()`** puis **jump** vers le point d'entrée du kernel.

### 3. Démarrage du kernel macOS

Le kernel macOS **arm64** démarre avec l'environnement fourni par le loader :

- device tree et args de boot ;
- collection de kexts chargée au démarrage ;
- services runtime attendus (ajustés pour un Chromebook ARM64).

Puis `launchd` démarre l'environnement utilisateur :

- **normal** : Finder, Dock, WindowServer, etc. ;
- **install** : l'installer (`cm1406-install`) pour partitionner et installer sur
  le SSD interne.

### 4. Après installation (retour au boot sans clé)

L'installer a, sur le SSD interne :

- créé une **ESP interne** avec `cm1406-xboot.efi` et le payload ;
- copié macOS et les kexts ;
- **ajouté une entrée UEFI** (`Boot\`...`\Boot####`) pointant vers
  `cm1406-xboot.efi`.

À la prochaine alimentation, le UEFI du Chromebook trouve cette entrée et boote
directement macOS, **sans clé USB**. Le bootloader UEFI est **conservé** et
toujours responsable du démarrage.

## Schéma récapitulatif

```
Alimentation
   |
   v
coreboot -> UEFI (existant, conservé)
   |
   | boote cm1406-xboot.efi (ESP de la clé ou SSD interne)
   v
cm1406-xboot (loader Rust)
   |  init UEFI, mode, payload, device tree, args, kexts
   v
ExitBootServices() + jump
   |
   v
Kernel macOS x86_64 + kexts (collection cm1406)
   |
   v
launchd
   |  normal: macOS
   |  install: cm1406-install -> SSD interne -> entrée UEFI
```

## Notes

- **Pas d'OpenCore** : le loader fournit directement le device tree et la
  métadonnée des kexts, comme `anathema-xboot`.
- **Réversibilité** : retirer l'entrée UEFI de macOS (et/ou l'ESP interne) ramène
  le boot vers ChromeOS ou la clé USB.
- Le UEFI reste la **seule couche de démarrage de bas niveau** ; le loader est
  une **application UEFI** au-dessus.
