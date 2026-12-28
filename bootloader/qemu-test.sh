#!/usr/bin/env bash
# Test du loader cm1406-xboot sous QEMU.
#
# Le loader est une application UEFI : on boote une image UEFI (OVMF pour
# x86_64, ou un firmware UEFI aarch64 pour la cible MT8189) qui démarre
# cm1406-xboot.efi depuis une image FAT (ESP).
#
# Usage :
#   ./qemu-test.sh                 # x86_64 + OVMF (développement)
#   ./qemu-test.sh aarch64         # aarch64 + firmware UEFI aarch64
set -euo pipefail

cd "$(dirname "$0")"

TARGET="${1:-x86_64}"

case "$TARGET" in
    x86_64)
        QEMU_BIN="qemu-system-x86_64"
        FIRMWARE_CODE="${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE.fd}"
        FIRMWARE_VARS="${OVMF_VARS:-/usr/share/OVMF/OVMF_VARS.fd}"
        IMAGE="target/x86_64-unknown-uefi/release/cm1406-xboot.efi"
        ;;
    aarch64)
        QEMU_BIN="qemu-system-aarch64"
        # Firmware UEFI aarch64 (ex. AAVMF / edk2-aarch64). À fournir via
        # AAVMF_CODE / AAVMF_VARS selon la distribution.
        FIRMWARE_CODE="${AAVMF_CODE:-/usr/share/AAVMF/AAVMF_CODE.fd}"
        FIRMWARE_VARS="${AAVMF_VARS:-/usr/share/AAVMF/AAVMF_VARS.fd}"
        IMAGE="target/aarch64-unknown-uefi/release/cm1406-xboot.efi"
        ;;
    *)
        echo "target inconnu : $TARGET (attendu x86_64 ou aarch64)" >&2
        exit 2
        ;;
esac

if [ ! -f "$IMAGE" ]; then
    echo ">> $IMAGE absent. Lancer ./build.sh (et --x86 si besoin) d'abord." >&2
    exit 1
fi

# Le loader est monté sur une image FAT (ESP) que le firmware UEFI boote.
# On pack l'app dans un disque FAT32 via mtools si disponible, sinon on
# boote directement l'app depuis un volume FAT.
FAT_IMG="target/qemu-fat.img"
if command -v mcopy >/dev/null 2>&1; then
    rm -f "$FAT_IMG"
    dd if=/dev/zero of="$FAT_IMG" bs=1M count=32 status=none
    mkfs.vfat -F32 "$FAT_IMG" >/dev/null 2>&1 || true
    mkdir -p "target/fat"
    mcopy -i "$FAT_IMG" "$IMAGE" "::/EFI/BOOT/BOOTX64.EFI" 2>/dev/null \
        || mcopy -i "$FAT_IMG" "$IMAGE" "::/BOOTX64.EFI" 2>/dev/null || true
    echo ">> image FAT créée : $FAT_IMG"
else
    echo ">> mtools absent : on boote l'app directement (necessaire : firmware UEFI"
    echo "   avec l'app sur pflash ou volume FAT)."
    FAT_IMG=""
fi

echo ">> QEMU ($TARGET)"
if [ -n "$FAT_IMG" ]; then
    exec "$QEMU_BIN" \
        -pflash "$FIRMWARE_CODE" \
        -pflash "$FIRMWARE_VARS" \
        -drive "file=$FAT_IMG,format=raw,if=virtio" \
        -nographic -serial mon:stdio
else
    exec "$QEMU_BIN" \
        -pflash "$FIRMWARE_CODE" \
        -pflash "$FIRMWARE_VARS" \
        -nographic -serial mon:stdio
fi
