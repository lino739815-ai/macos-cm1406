# bootloader/

Chargeur UEFI **`cm1406-xboot`** (Rust, cible **`aarch64-unknown-uefi`**),
inspiré d'**anathema-xboot** et du modèle **pectin**.

## Correction d'architecture : MT8189 = ARM64

Le processeur du CM1406 est un **MediaTek MT8189** (Kompanio 540, octa-core
Cortex-A78/A55 + Mali-G57) : c'est un SoC **ARM64**. Le modèle pertinent est donc
**Pectin (macOS arm64 sur ARM)**, pas Anathema (x86_64). Le loader est une
**application UEFI arm64** que le bootloader UEFI déjà présent sur le Chromebook
démarre depuis l'ESP.

## Rôle

- initialisation UEFI (logger, allocateur, table système) ;
- détection du **mode de boot** (`install` vs `normal`) ;
- localisation du **payload** (kernel macOS arm64 + collection de kexts) ;
- **handoff** au kernel : device tree, args de boot, kexts, `ExitBootServices`
  + jump (implémentation en phase 3) ;
- en mode install : lancement de l'installer.

## État

**Phase 3 : handoff réel au kernel.** Le loader ouvre le filesystem UEFI, lit le
kernel arm64, charge l'image mach-o, construit args + device tree, et exécute
`ExitBootServices` + jump arm64. Les composants matériels/macOS spécifiques
(device tree complet MT8189, args de boot complets, protocole de boot arm64
exact) sont structurés et marqués `TODO(phase 4)`.

## Structure

```
bootloader/
├── Cargo.toml              # crate cm1406-xboot, dépendances : uefi + log
├── rust-toolchain.toml     # cibles aarch64-unknown-uefi (+ x86_64 pour dev)
├── build.sh                # build release
├── qemu-test.sh            # boot du loader en QEMU (x86_64 OVMF / aarch64)
└── src/
    ├── main.rs             # point d'entrée UEFI (#[entry]), flux de boot
    ├── mode.rs             # détection du mode (variable UEFI cm1406.mode)
    ├── payload.rs          # ouverture FS, lecture kernel, orchestration handoff
    ├── kernel.rs           # chargement mach-o + parsing de l'entry point (LC_MAIN)
    └── handoff.rs          # args de boot, device tree, ExitBootServices, jump arm64
```

## Build

Nécessite **Rust + rustup** (les cibles UEFI sont tirées par `rust-toolchain.toml`).

```
cd bootloader
./build.sh              # aarch64-unknown-uefi (cible MT8189)
./build.sh --x86        # + x86_64-unknown-uefi (test QEMU/OVMF)
```

Artefact : `target/aarch64-unknown-uefi/release/cm1406-xboot.efi`.

## Test en QEMU

```
./qemu-test.sh          # x86_64 + OVMF (développement)
./qemu-test.sh aarch64  # aarch64 + firmware UEFI aarch64 (AAVMF/edk2)
```

## Stack technique

- **crate `uefi`** (`rust-osdev/uefi-rs` v0.42) : abstractions UEFI sûres ;
  macro `#[entry]`, `helpers::init()`, logger console via `log`.
- **cible** : `aarch64-unknown-uefi` (MT8189 = ARM64).
- **pas d'OpenCore** : le loader fournit le device tree et la métadonnée des
  kexts ; s'appuie sur le bootloader UEFI déjà présent.

## Notes d'environnement

Le sandbox de développement actuel n'a **ni Rust, ni QEMU** installés (les
hôtes de rustup/debian sont bloqués ; seuls github/npm/pypi sont autorisés).
Le code est écrit pour **compiler et booter** sur une machine avec Rust + QEMU.
Voir [`../docs/PIPELINE.md`](../docs/PIPELINE.md) pour le pipeline complet.

Voir [`../ARCHITECTURE.md`](../ARCHITECTURE.md) et
[`../docs/BOOT_FLOW.md`](../docs/BOOT_FLOW.md).
