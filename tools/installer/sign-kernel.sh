#!/usr/bin/env bash
# sign-kernel.sh — empaqueter+signer un FIT en image noyau vboot, SUR le CM1406.
#
# À exécuter dans le shell développeur de ChromeOS (crosh -> shell), où ne
# sont disponibles que bash, futility et les clés dev — pas de python3.
#
# Statut : EXPERIMENTAL. La commande futility ci-dessous suit la syntaxe
# documentée de vbutil_kernel --pack pour les FIT ARM (--vmlinuz = le .itb,
# --arch arm) ; son acceptation par depthcharge pour un payload non-Linux
# reste à démontrer sur la machine (voir docs/BOOT_PROCESS.md §4 et
# docs/INSTALLER_USB.md §5). Le --flags 0 vient d'un essai matériel tiers :
# 0x1 gelait le démarrage du CM1406.
#
# Sûreté (AGENTS.md §1 et §4) : par défaut ce script n'exécute RIEN — il
# affiche le plan (dry-run). L'écriture du fichier de sortie exige
# --execute et un --out explicite ; les chemins /dev/* sont refusés, avant
# comme après : ce script ne touche ni au firmware ni au stockage interne.
# La signature produit un fichier ; le flash de la clé USB se fait sur PC
# avec tools/installer/mk_usb_image.py.

set -euo pipefail

KB=/usr/share/vboot/devkeys/kernel.keyblock
SK=/usr/share/vboot/devkeys/kernel_data_key.vbprivk
VERSION=1
FLAGS=0
ARCH=arm
MAX_BYTES=67108864   # 64 Mio : la partition noyau de la clé

die() { printf 'erreur : %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage : sign-kernel.sh --fit FILE.itb --out FILE.bin [--config CMDLINE] [--execute] [--force]

  --fit FILE       FIT non signé construit par tools/installer/mk_fit.py (requis)
  --out FILE       image noyau vboot signée à produire, fichier ordinaire (requis)
  --config FILE    fichier de ligne de commande à embarquer (défaut : vide)
  --bootloader FILE  stub bootloader (défaut : fichier vide)
  --arch ARCH      valeur --arch de futility (défaut : arm, syntaxe documentée ARM)
  --flags N        flags d'en-tête vboot (défaut : 0 ; 0x1 a gelé le boot du CM1406)
  --execute        exécuter futility (sans ce drapeau : dry-run, rien n'est lancé)
  --force          autoriser l'écrasement de --out s'il existe
  -h, --help       cette aide
EOF
}

FIT=""
OUT=""
CONFIG=""
BOOTLOADER=""
EXECUTE=0
FORCE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --fit)        [ $# -ge 2 ] || die "--fit exige un argument"; FIT=$2; shift 2 ;;
        --out)        [ $# -ge 2 ] || die "--out exige un argument"; OUT=$2; shift 2 ;;
        --config)     [ $# -ge 2 ] || die "--config exige un argument"; CONFIG=$2; shift 2 ;;
        --bootloader) [ $# -ge 2 ] || die "--bootloader exige un argument"; BOOTLOADER=$2; shift 2 ;;
        --arch)       [ $# -ge 2 ] || die "--arch exige un argument"; ARCH=$2; shift 2 ;;
        --flags)      [ $# -ge 2 ] || die "--flags exige un argument"; FLAGS=$2; shift 2 ;;
        --execute)    EXECUTE=1; shift ;;
        --force)      FORCE=1; shift ;;
        -h|--help)    usage; exit 0 ;;
        *)            die "option inconnue : $1 (voir --help)" ;;
    esac
done

[ -n "$FIT" ] || { usage >&2; die "--fit est requis"; }
[ -n "$OUT" ] || { usage >&2; die "--out est requis"; }

case "$OUT" in /dev/*) die "refus d'écrire sur un périphérique : $OUT (fichier ordinaire requis)" ;; esac
case "$FIT" in /dev/*) die "refus de lire un périphérique en entrée : $FIT (fichier ordinaire requis)" ;; esac
[ -f "$FIT" ] || die "FIT introuvable : $FIT"
[ "$FORCE" = 1 ] || [ ! -e "$OUT" ] || die "$OUT existe déjà (utiliser --force)"

TMPFILES=""
cleanup() {
    # shellcheck disable=SC2086
    [ -n "$TMPFILES" ] && rm -f $TMPFILES
    return 0
}
trap cleanup EXIT

if [ -z "$CONFIG" ]; then
    CONFIG=$(mktemp)
    TMPFILES="$TMPFILES $CONFIG"
fi
if [ -z "$BOOTLOADER" ]; then
    BOOTLOADER=$(mktemp)
    TMPFILES="$TMPFILES $BOOTLOADER"
fi
[ -f "$CONFIG" ] || die "fichier config introuvable : $CONFIG"
[ -f "$BOOTLOADER" ] || die "fichier bootloader introuvable : $BOOTLOADER"

CMD=(futility vbutil_kernel --pack "$OUT"
     --keyblock "$KB"
     --signprivate "$SK"
     --version "$VERSION"
     --arch "$ARCH"
     --vmlinuz "$FIT"
     --config "$CONFIG"
     --bootloader "$BOOTLOADER"
     --flags "$FLAGS")

printf 'plan : %q' "${CMD[0]}"
for arg in "${CMD[@]:1}"; do printf ' %q' "$arg"; done
printf '\n'

if [ "$EXECUTE" != 1 ]; then
    printf 'dry-run : rien n’a été exécuté. Relancer avec --execute pour signer.\n'
    exit 0
fi

# Préflight : futility et les clés dev n’existent que sur la machine cible.
command -v futility >/dev/null 2>&1 \
    || die "futility introuvable : exécuter ce script dans le shell développeur de ChromeOS"
[ -f "$KB" ] || die "clé publique dev absente : $KB"
[ -f "$SK" ] || die "clé privée dev absente : $SK"

"${CMD[@]}"
[ -f "$OUT" ] || die "futility n’a pas produit : $OUT"

SIZE=$(wc -c < "$OUT" | tr -d ' ')
if [ "$SIZE" -gt "$MAX_BYTES" ]; then
    die "image signée trop grande : $SIZE octets > $MAX_BYTES (partition noyau 64 Mio)"
fi

futility vbutil_kernel --verify "$OUT" >/dev/null \
    || die "vérification vboot de l’image produite : échec"

printf 'signé : %s (%s octets), vérification vboot OK\n' "$OUT" "$SIZE"
if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$OUT"
fi
printf 'suite : copier %s sur le PC, puis mk_usb_image.py --payload %s,\n' "$OUT" "$(basename "$OUT")"
printf 'flash de la clé USB externe, boot Ctrl+U. L’activation du boot USB\n'
printf 'et le retour arrière sont des étapes manuelles (docs/BOOT_PROCESS.md).\n'
