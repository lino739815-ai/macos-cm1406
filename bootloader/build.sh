#!/usr/bin/env bash
# Build du loader cm1406-xboot en cible UEFI.
#
# MT8189 = ARM64 -> cible principale : aarch64-unknown-uefi.
# La cible x86_64 est aussi buildée pour le test QEMU (OVMF) en développement.
set -euo pipefail

cd "$(dirname "$0")"

# Les cibles UEFI sont déclarées dans rust-toolchain.toml ; rustup les
# installe automatiquement au build. On les vérifie au besoin.
echo ">> build cm1406-xboot (aarch64-unknown-uefi, release)"
cargo build --release --target aarch64-unknown-uefi

echo ">> artefact : target/aarch64-unknown-uefi/release/cm1406-xboot.efi"

# Optionnel : build x86_64 pour tester en QEMU/OVMF pendant le dev.
if [ "${1:-}" = "--x86" ]; then
    echo ">> build cm1406-xboot (x86_64-unknown-uefi, release)"
    cargo build --release --target x86_64-unknown-uefi
    echo ">> artefact : target/x86_64-unknown-uefi/release/cm1406-xboot.efi"
fi
