# PROJECT_COMPARISON — Pectin vs Anathema vs TARKIN

> **Statut** : `RESEARCH`. Comparaison composant par composant, avec verdict explicite :
> **REUTILISABLE** · **ADAPTABLE** · **INCOMPATIBLE** · **NON VERIFIE**.
>
> Lecture : un verdict porte sur la **cible TARKIN (MT8189, ARM64, depthcharge)**, pas sur la
> qualité du projet d'origine.

## 1. Vue d'ensemble

| | **Pectin** | **Anathema** | **TARKIN (CM1406)** |
|---|---|---|---|
| Dépôt | <https://github.com/Cosmo/pectin> | <https://github.com/summythq/anathema> | ce dépôt |
| Cible | Raspberry Pi 5 / CM5 / 500+ (BCM2712) | PC x86_64 (Intel 4e–10e gen, AMD expérimental) | Chromebook MT8189 |
| Architecture | ARM64 natif | x86_64 natif | ARM64 |
| Noyau | kernelcache **VM Apple** `vma2` (26B131) patché | noyau **Intel** 27.3 (26C62) + kexts KDK | à définir : kernelcache VM Apple |
| Userspace | arm64 d'Apple, natif | x86 + **recompilation** arm64→x86 (`m27aot`, ~1 008 programmes) | arm64 d'Apple, natif (rien à traduire) |
| Amorçage | firmware VideoCore → `kernel_2712.img` → shim EL2/EL1 | **UEFI** → `BOOTX64.EFI` → noyau | coreboot → TF-A BL31 → **depthcharge** |
| Pilotes | injectés dans le kernelcache (aucun kext externe) | collection de kexts liée (`xkc.bin`) | injection prévue |
| Langage dominant | C/C++20, Python (build), ASM | Rust (chargeur), C/C++ (kexts), Python | C/C++ (payload, pilotes), Python (outils) |
| Volume | ≈99 k lignes (pilotes 47 k, graphismes 41 k, noyau 10 k) | ≈120 k lignes Rust + outillage | — |
| Tests | harnais matériel Pi, `make test` (signatures, notices) | `cargo test`, tests QEMU, difftests du recompilateur | `scripts/check.sh` (unittest) |
| Licence | MIT (+ Apple fourni par l'utilisateur) | MIT | MIT |
| Résultat | macOS 27.2.1 sur 3 cartes, desktop accéléré `[DÉMONTRÉ]` | installateur 0.1.3, desktop variable selon PC `[EXPÉRIMENTAL]` | **aucun démarrage** |

## 2. Comparaison demandée, axe par axe

| Axe | Pectin | Anathema | Portée pour TARKIN |
|---|---|---|---|
| **Architecture** | noyau réel d'Apple adapté à un SoC non-Apple ; tout le matériel est réécrit | noyau réel d'Apple pour PC, avec substituts de services | le modèle « noyau Apple + pilotes réécrits » est le seul viable ; Anathema ne s'applique pas |
| **Bootloader** | pas de chargeur : on exploite le firmware du Pi + un shim | chargeur complet écrit de zéro (Rust, UEFI) | **aucun des deux n'est réutilisable tel quel** ; il faut un payload depthcharge inspiré du shim |
| **Noyau** | patchs par symbole, injection de kext, 2 patchs localisés documentés | patchs par octets attendus (`patches.rs`), adresses par build | la méthode par **symbole** est préférable ; les adresses Pi ne servent à rien |
| **Gestion ARM64** | pages 16 KiB, shim EL1 pour instructions manquantes, PAC patché | 4 KiB, aucun travail ARM64 | **le shim EL1 est le composant le plus réutilisable du dépôt** |
| **Gestion des périphériques** | 47 k lignes Broadcom/RP1 (NVMe, SDHCI, HDMI, CSI, Wi-Fi CYW43455…) | kexts C++ IOKit x86 (ACPI, PS2, I²C-HID, EC ACPI, Wi-Fi) | rien de directement réutilisable ; les **sources de pilotes d'entrée** d'Anathema sont une inspiration |
| **Graphismes** | pilote Metal V3D + compilateur de shaders (Mesa/LLVM) | accélération partielle NVIDIA, sinon rendu logiciel | **la cible est Mali** : aucun des deux ne fournit de brique |
| **Outils de compilation** | Python (build noyau/image), scripts Meson/LLVM | Rust + `kcbuild.py`/`anathema-kc`, pipeline Python | outillage d'analyse réutilisable : `anathema-media` (APFS), parseurs Mach-O |
| **Compatibilité TARKIN** | partielle (méthode) | nulle (x86) | voir §3 |
| **Tests automatisés** | vérifications d'images et de signatures | `cargo test`, tests QEMU avec périphériques émulés | la **méthode QEMU** d'Anathema est reproductible pour nos pilotes |

## 3. Verdicts composant par composant

### 3.1 Pectin

| Composant (chemin) | Rôle | Verdict | Justification |
|---|---|---|---|
| `kernel/translation/*` (≈2 460 lignes) | émulation FlagM/FCMA/FHM/LSE2, FP « x86 », PAC | **REUTILISABLE** | indépendant du SoC : A78/A55 sont ARMv8.2 comme l'A76 |
| `kernel/shim/el2.c` | vecteurs EL2, GIC-400, UART PL011, PSCI | **ADAPTABLE** | structure réutilisable, adresses/blocs à remplacer (GICv3, UART MediaTek) |
| `kernel/patch.py`, `translation/compatibility_*.py` | patchs XNU par symbole | **ADAPTABLE** | dépend de la build macOS visée, pas du SoC |
| `kernel/interfaces/build.py` | injection d'un kext dans le kernelcache (place de Xsan) | **ADAPTABLE** | mécanisme générique, offsets à recalculer |
| `kernel/image.py`, `kernel/pack.py` | `boot_args`, layout mémoire, assemblage | **ADAPTABLE** | format réutilisable, carte mémoire entièrement à refaire |
| `platform/device-tree/appledt.py` | génération du DT Apple | **ADAPTABLE** | mapping de nœuds à réécrire pour MediaTek |
| `kernel/runtime/{aes_accel,nvstore_ean,keystore_identity}.*` | keystore sans SEP | **REUTILISABLE** (identité à changer) | AES logiciel + partition dédiée : transposable |
| `kernel/runtime/vmm_identity.*` | `kern.hv_vmm_present = 0` pour WindowServer | **NON VERIFIE** | dépend du comportement de WindowServer sur Mali (non testable sans GPU) |
| `drivers/usb/*` + `docs/apple-usb.md` | pont vers `AppleUSBXHCIPCI` | **NON VERIFIE** | valable **si** le contrôleur MT8189 est xHCI standard |
| `drivers/storage/*` | NVMe, SDHCI | **INCOMPATIBLE** | contrôleurs absents du MT8189 |
| `drivers/{display,gpu,wifi,audio,camera,ethernet,gpio,i2c,spi}/*` | BCM2712/RP1/CYW43455/V3D | **INCOMPATIBLE** | matériel différent, registres différents |
| `graphics/*` (≈41 k lignes) | Metal V3D + compilateur AIR→NIR→ISA | **INCOMPATIBLE** | ISA VideoCore VII ; aucune brique Mali |
| `config/config.txt`, DTB Broadcom, mailbox VideoCore | démarrage Pi | **INCOMPATIBLE** | n'existent pas sur un Chromebook |
| `tools/prepare/*` | installateur (macOS → disque) | **ADAPTABLE** | la logique d'écriture de disque reste utile, la sélection de carte est Pi |

### 3.2 Anathema

| Composant (chemin) | Rôle | Verdict | Justification |
|---|---|---|---|
| `crates/anathema-xboot` | chargeur UEFI x86_64 | **INCOMPATIBLE** | binaire `BOOTX64.EFI`, pas d'UEFI sur ARM Chromebook |
| `crates/anathema-kc`, `tools/kcbuild.py` | liaison de kexts Intel du KDK | **INCOMPATIBLE** | kexts x86 ; le format de KC ARM64 diffère |
| `tools/m27/aot` (`m27aot`) | recompilation arm64→x86 | **INCOMPATIBLE** (et inutile) | sur ARM64, Apple fournit déjà tout en arm64 |
| `tools/m27/kext/AnathemaAMFI`, `xcp/` | substituts AMFI/sandbox/trust cache | **ADAPTABLE** (idées) | Pectin garde AMFI actif : à comparer avant de s'en inspirer |
| `AnathemaPS2`, `AnathemaI2CHID` | clavier PS/2, pavé I²C-HID | **ADAPTABLE** (sources) | logique HID transposable ; couche ACPI x86 à retirer |
| `AnathemaEC` | EC **ACPI** | **INCOMPATIBLE** | l'EC d'un Chromebook n'est pas un EC ACPI (transport SPI/eSPI + protocole ChromeOS) |
| `AnxWiFi80211` | pilote 802.11 macOS | **ADAPTABLE** (partiel) | couvre MT7921/MT7922 ; **MT7925 non supporté** |
| `crates/anathema-media` | APFS, AEA, KDK, plists | **REUTILISABLE** (outil hôte) | utile pour préparer un volume APFS depuis Linux |
| `anathema-setup`, `anathema-flash` | FAT32/GPT, écriture USB contrôlée | **ADAPTABLE** | motifs d'écriture sûre (garde-fous) réutilisables |
| `docs/qemu-patches.md` + fork QEMU | périphériques émulés pour tester les pilotes | **ADAPTABLE** | méthode directement transposable (modèles MediaTek) |
| `crates/anathema-translate` | détection/traduction d'apps arm64 | **INCOMPATIBLE** (et inutile) | sens inverse de la cible |
| Ancien traducteur de noyau arm64 | tentative abandonnée | **NON VERIFIE** | code dans l'historique Git, non évalué ici ; l'équipe l'a abandonné |

## 4. Synthèse : que garder, que jeter

**À garder (Pectin)**
1. shim EL1 d'émulation d'instructions ;
2. mécanique d'injection de pilotes dans le kernelcache (remplacement d'un kext Apple) ;
3. patchs par symbole + règles de compatibilité par version ;
4. génération du DT Apple et `boot_args` ;
5. keystore logiciel (AES + NVStore + UID0) ;
6. patron de pilote display (layers, curseur, matrices de couleur) — structure seulement.

**À garder (Anathema)**
1. méthode QEMU avec modèles de périphériques ;
2. outillage médias/APFS ;
3. garde-fous d'écriture de disque et gestion de pilotes à l'exécution (idées d'UX) ;
4. sources de pilotes d'entrée (inspiration).

**À jeter**
* Tous les pilotes Broadcom/RP1 et la pile graphique V3D.
* Tout le chargeur UEFI et tout le code x86 d'Anathema.
* Toute tentative de faire tourner le noyau Intel.

## 5. Ce que cette comparaison ne prouve pas

Elle ne prouve **pas** que XNU démarre sur MT8189 : elle identifie seulement les briques de
logiciel qui peuvent réduire le travail **si** les quatre verrous de `docs/FEASIBILITY.md` §9.2
sont levés. Aucun composant de la colonne « REUTILISABLE » n'a été exécuté sur cette plateforme.
