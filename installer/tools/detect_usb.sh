#!/bin/sh
# SPDX-License-Identifier: MIT
# detect_usb.sh — liste les clés/discs USB amovibles détectés.
#
# Sortie (une ligne par candidat) : "/dev/<nom> <taille-lsblk>"
# Critères : TYPE=disk, TRAN=usb, RM=1 (amovible). Les disques internes
# (nvme/sata/mmc) sont donc exclus par construction.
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
    [ "$type" = "disk" ] || continue
    [ "$tran" = "usb" ] || continue
    [ "$rm" = "1" ] || continue
    printf '/dev/%s %s\n' "$name" "$size"
done
