# Pipeline de build

Ce document définit le pipeline qui produit, depuis l'acquisition de l'image
macOS jusqu'à la clé USB bootable, tous les artefacts du projet.

> **MT8189 = ARM64** : le kernel chargé est **macOS arm64** et le loader est
> ciblé `aarch64-unknown-uefi` (modèle pectin).

## Étapes

### 1. Image macOS

Obtenir une image macOS **arm64 native** (le MT8189 est ARM64) :

- récupérer l'installeur / l'image depuis Apple (macOS arm64, comme Pectin) ;
- **vérifier l'intégrité** (signature / checksum) ;
- extraire le **kernel arm64** et les composants nécessaires.

Outils : scripts Python dans `tools/` (`tools/fetch_macos.py`).

### 2. Loader UEFI (`cm1406-xboot`)

Compiler le loader Rust en cible UEFI arm64 :

```
rustup target add aarch64-unknown-uefi
cargo build --release --target aarch64-unknown-uefi
```

Le produit est `cm1406-xboot.efi` (binary UEFI standalone, arm64).

Vérifier le boot **en QEMU** avec un firmware UEFI aarch64 (AAVMF/edk2) avant
le matériel réel. (La cible `x86_64-unknown-uefi` est aussi buildée pour le
développement en QEMU/OVMF.)

### 3. Kexts

Build de la collection de kexts cm1406 :

- build des kexts (C/C++) ;
- génération de la **collection** (structure de chargement au boot) ;
- empaquetage dans le payload.

Outils : `tools/build_kexts.py` (à venir).

### 4. Assemblage de la clé USB

Assembler la clé :

- formatage ESP FAT32 ;
- écriture de `cm1406-xboot.efi` (arm64) ;
- copie du payload (kernel arm64 + kexts + args) ;
- copie de l'installer ;
- création du marker d'install si besoin.

Outil : `tools/make_installer.py` (à venir).

### 5. Vérification

- **QEMU** : boot du loader + kernel de test (aarch64) ;
- (matériel) : première clé sur le CM1406.

## Schéma

```
Image macOS arm64 --+--> extraction kernel -------+
                    |                              |
                    +--> verification -----------+--> payload/kernel (arm64)
                                                   |
Loader Rust --cargo build--> cm1406-xboot.efi (arm64) +--> clé USB (ESP)
                                                              |
Kexts --build--> collection --+---------------------------+--> clé USB (payload)
```

## Outils prévus (`tools/`)

| Outil | Rôle |
| --- | --- |
| `fetch_macos.py` | acquérir + vérifier l'image macOS arm64 |
| `build_loader.sh` | build du loader Rust vers `aarch64-unknown-uefi` |
| `build_kexts.py` | build + empaquetage de la collection de kexts |
| `make_installer.py` | assemblage de la clé USB d'installation |
| `install.sh` (dans l'installer) | installation sur le SSD interne |

## CI

À prévoir :

- build du loader sur GitHub Actions (cible `aarch64-unknown-uefi`) ;
- build des kexts ;
- test de boot en QEMU (aarch64) ;
- production de l'artefact de la clé USB.
