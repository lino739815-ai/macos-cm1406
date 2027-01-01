#!/bin/sh
# SPDX-License-Identifier: MIT
# validate_usb.sh <périphérique> — exit 0 si la cible est une clé USB externe acceptable.
#
# Principe (correction du bug « /dev/sda = interne ») : la LETTRE d'énumération
# (sda, sdb…) ne dit rien, seul le BUS réel compte. Une clé énumérée en
# /dev/sda parce qu'elle est le premier disque sd est donc acceptée dès que
# lsblk la déclare USB ; un vrai disque SATA interne en /dev/sda est refusé.
# Refus si :
#   - classe interne par bus : nvme*, mmcblk*, vd*, loop*, md*, dm-*, sr* ;
#   - le disque contient le système monté (/ ou /boot) ;
#   - aucune preuve USB/amovible : il faut TRAN=usb (lsblk) ou removable=1
#     (sysfs) sans bus interne connu (sata/nvme/mmc). Certaines clés
#     rapportent removable=0 : TRAN=usb suffit alors.
# Surcharge test : CM1406_LSBLK_OUTPUT=<lsblk -rn simulé NAME,TRAN,RM,SIZE,TYPE>,
# CM1406_SYSTEM_DISK=<base du disque système>, CM1406_ALLOW_FILE_TARGET=1
# (fichier régulier accepté à la place du périphérique bloc).

parent_disk() {
    case "$1" in
        *p[0-9]*) printf '%s' "$1" | sed 's/p[0-9]*$//' ;;
        *) printf '%s' "$1" | sed 's/[0-9][0-9]*$//' ;;
    esac
}

if [ $# -ne 1 ]; then
    echo "usage: validate_usb.sh <périphérique>" >&2
    exit 2
fi
DEV=$1
BASE=$(basename -- "$DEV")
case "$BASE" in
    nvme*|mmcblk*|vd*|loop*|md*|dm-*|sr*)
        echo "REFUS: '$DEV' est d'une classe interne/système (bus non USB), jamais une clé." >&2
        exit 1 ;;
esac
DISK=$(parent_disk "$BASE")

if [ "${CM1406_ALLOW_FILE_TARGET:-0}" = "1" ] && [ -f "$DEV" ]; then
    :
elif [ ! -b "$DEV" ]; then
    echo "REFUS: '$DEV' n'existe pas ou n'est pas un périphérique bloc." >&2
    exit 1
fi

# Disque système (contient / ou /boot) : jamais une cible.
SYSDISK=${CM1406_SYSTEM_DISK:-}
if [ -z "$SYSDISK" ] && [ -z "${CM1406_LSBLK_OUTPUT:-}" ] && command -v findmnt >/dev/null 2>&1; then
    for _mp in / /boot; do
        _src=$(findmnt -n -o SOURCE "$_mp" 2>/dev/null || true)
        case "$_src" in
            /dev/*)
                SYSDISK=$(parent_disk "$(basename -- "$_src")")
                break ;;
        esac
    done
fi
if [ -n "$SYSDISK" ] && [ "$SYSDISK" = "$DISK" ]; then
    echo "REFUS: '$DEV' fait partie du disque système monté ($SYSDISK) — jamais une cible." >&2
    exit 1
fi

# Preuve USB/amovible (TRAN et removable lus séparément : lsblk raw écrase
# les champs quand TRAN est vide).
TRAN=""; REM=""
if [ -n "${CM1406_LSBLK_OUTPUT:-}" ]; then
    _line=$(printf '%s\n' "$CM1406_LSBLK_OUTPUT" | awk -v d="$DISK" '$1 == d {print; exit}')
    if [ -n "$_line" ]; then
        set -f; set -- $_line; set +f
        TRAN=${2:-}; REM=${3:-}
    fi
else
    REM=$(cat "/sys/block/$DISK/removable" 2>/dev/null || echo "")
    if command -v lsblk >/dev/null 2>&1; then
        TRAN=$(lsblk -nr -o TRAN "/dev/$DISK" 2>/dev/null | head -n 1 | tr -d '[:space:]' || echo "")
    fi
fi
if [ "$TRAN" = "usb" ]; then
    exit 0
fi
if [ "$REM" = "1" ]; then
    case "$TRAN" in
        sata|nvme|mmc) ;;
        *) exit 0 ;;
    esac
fi
echo "REFUS: '$DEV' n'est ni USB ni amovible (TRAN='${TRAN:-?}' removable='${REM:-?}') — disque interne présumé." >&2
echo "       Vérifie avec : lsblk -o NAME,TRAN,RM,SIZE,MODEL — une clé USB en /dev/sda est acceptée." >&2
exit 1
