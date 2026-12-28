#!/usr/bin/env bash
# Read-only hardware inventory for the ASUS Chromebook CM14 (google,tarkin).
#
#   sudo? no. This script only reads.
#   ./collect.sh                 # report on stdout
#   ./collect.sh --out r.txt     # report in a file (still read-only w.r.t. the machine)
#
# Guarantees:
#   * never writes to the firmware, to a block device, or to any system partition;
#   * masks MAC addresses, serials and long hex identifiers before output;
#   * every command is optional: a missing tool produces a note, not a failure.
#
# Status: DEVELOPMENT — runs on ChromeOS; the command set is based on documented
# ChromeOS behaviour and has not been validated on every ChromeOS release.

set -euo pipefail

OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --out)
            [ $# -ge 2 ] || { echo "--out needs a path" >&2; exit 2; }
            OUT="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,12p' "$0"; exit 0 ;;
        *)
            echo "unknown argument: $1" >&2; exit 2 ;;
    esac
done

mask() {
    sed -E \
        -e 's/([[:xdigit:]]{2}:){5}[[:xdigit:]]{2}/<MAC>/g' \
        -e 's/([Ss]erial([[:space:]_]?(number|no))?)[[:space:]]*[:=][[:space:]]*[[:alnum:]_-]{4,}/\1=<SERIAL>/g' \
        -e 's/\b[0-9a-fA-F]{16,}\b/<LONGHEX>/g'
}

try() {
    printf '\n$ %s\n' "$*"
    "$@" 2>&1 || printf '(unavailable or failed: %s)\n' "$1"
}

report() {
    printf '== MEDIATEK MAC inventory ==\n'
    printf 'generated: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    printf 'note: identifiers are masked; verify before sharing.\n'

    printf '\n== firmware and developer mode (read-only) ==\n'
    try crossystem

    printf '\n== cpu ==\n'
    try cat /proc/cpuinfo

    printf '\n== memory ==\n'
    try cat /proc/meminfo
    try cat /sys/firmware/memmap

    printf '\n== device tree ==\n'
    try cat /proc/device-tree/model
    try ls /proc/device-tree
    for node in /proc/device-tree/interrupt-controller*; do
        [ -e "$node" ] || continue
        printf '\n%s/compatible:\n' "$node"
        tr '\0' '\n' < "$node/compatible" 2>&1 || true
    done

    printf '\n== block devices (enumeration only) ==\n'
    try lsblk -o NAME,SIZE,ROTA,TRAN,MODEL
    try cat /proc/partitions

    printf '\n== kernel log (filtered) ==\n'
    dmesg 2>/dev/null | grep -Ei 'gic|msdc|mmc|edp|dsi|mt7925|cros_ec|thermal|pcie|drm' \
        || printf '(dmesg not readable without privileges)\n'

    printf '\n== audio ==\n'
    try cat /proc/asound/cards

    printf '\n== input devices ==\n'
    try cat /proc/bus/input/devices

    printf '\n== pci (if any) ==\n'
    try lspci -nn

    printf '\n== embedded controller ==\n'
    try ectool version

    printf '\n== end of report ==\n'
}

if [ -n "$OUT" ]; then
    case "$OUT" in
        /dev/*) echo "refusing to write to a device path" >&2; exit 2 ;;
    esac
    report | mask > "$OUT"
    printf 'report written to %s (review it before sharing)\n' "$OUT"
else
    report | mask
fi
