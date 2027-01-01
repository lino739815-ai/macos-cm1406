#!/bin/sh
# SPDX-License-Identifier: MIT
# detect_usb.sh — liste les clés/discs USB amovibles détectés.
#
# Sortie (une ligne par candidat) : "/dev/<nom> <taille-lsblk>"
# Critères : TYPE=disk, nom sd* (stockage de masse USB), et preuve bus :
# TRAN=usb (RM quelconque — certaines clés rapportent RM=0) ou RM=1 hors bus
# interne connu. La lettre d'énumération (sda/sdb) est indifférente : une
# clé en /dev/sda est candidate, un SATA interne en /dev/sda ne l'est pas.
# Surcharge test : CM1406_LSBLK_OUTPUT=<sortie lsblk -rn simulée>,
# CM1406_USB_DEV=<chemin> force un seul candidat.
set -eu

if [ -n "${CM1406_USB_DEV:-}" ]; then
    printf '%s\n' "$CM1406_USB_DEV"
    exit 0
fi
if [ -n "${CM1406_LSBLK_OUTPUT:-}" ]; then
    OUT=$CM1406_LSBLK_OUTPUT
else
    command -v lsblk >/dev/null 2>&1 || exit 0
    OUT=$(lsblk -rn -o NAME,TRAN,RM,SIZE,TYPE 2>/dev/null || true)
fi
printf '%s\n' "$OUT" | while read -r name tran rm size type; do
    case "$name" in sd*) ;; *) continue ;; esac
    [ "$type" = "disk" ] || continue
    if [ "$tran" = "usb" ]; then
        printf '/dev/%s %s\n' "$name" "$size"
    elif [ "$rm" = "1" ]; then
        case "$tran" in
            sata|nvme|mmc) ;;
            *) printf '/dev/%s %s\n' "$name" "$size" ;;
        esac
    fi
done
