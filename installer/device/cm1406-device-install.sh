#!/bin/sh
# SPDX-License-Identifier: MIT
# cm1406-device-install.sh — installateur SUR l'appareil (VT2 ChromeOS ou Linux).
#
# Adaptation au CM1406 du patron des projets astra-cm1406 / boot-arch-linux :
# lancé depuis VT2 (Ctrl+Alt+Refresh, login chronos) ou un Linux live, il
# identifie l'appareil, localise la source (clé USB / dossier de l'installateur)
# et le disque interne, affiche un plan, puis — UNIQUEMENT avec --execute,
# un bundle macOS présent dans la source, et deux confirmations TAPÉES —
# écrit le GPT CM1406 + le payload FIT sur l'eMMC interne (ChromeOS effacé).
#
# Défaut = dry-run : sans --execute, RIEN n'est écrit (plan seul).
# La sonde seule (sans bundle) ne peut pas effacer ChromeOS : voir
# docs/INSTALLER_DEVICE.md. Inspiré de astra-cm1406, boot-arch-linux-on-CM1406
# (VT2, preflight, retype du périphérique) et permux (commit en dernier).
set -eu

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
SRC_DIR=${CM1406_SOURCE_DIR:-$SCRIPT_DIR}
TARGET_DEV=${CM1406_TARGET_DEV:-""}
SOURCE_DEV=${CM1406_SOURCE_DEV:-""}
ALLOW_FILE_TARGET=${CM1406_ALLOW_FILE_TARGET:-0}
EXECUTE=0
DOWNLOAD=0
IPSW_URL=""
PHRASE="EFFACE-CHROMEOS-ET-INSTALLE-MACOS"

usage() {
    cat <<EOF
Usage: sh cm1406-device-install.sh [--execute] [--target /dev/XX] [--help]

  (défaut)        dry-run : affiche le plan, n'écrit rien
  --execute       écrit réellement (exige un bundle macOS dans la source,
                  le nom exact de la cible, puis la phrase $PHRASE)
  --target DEV    périphérique cible explicite (défaut : auto-détection eMMC)
  --download-macos  télécharge macOS (IPSW) via Wi-Fi/réseau, extrait le
                  kernelcache, applique les correctifs VMAPPLE et reconstruit
                  le bundle sur l'appareil (si adt.bin/boot_args.bin fournis)
  --ipsw-url URL    URL de l'IPSW (ou CM1406_IPSW_URL, ou fichier ipsw-url.txt)
  --help          cette aide

Variables (tests/avancés) : CM1406_SOURCE_DIR, CM1406_SOURCE_DEV,
CM1406_TARGET_DEV, CM1406_ALLOW_FILE_TARGET=1 (cible = fichier régulier).
EOF
}

die() {
    echo "REFUS: $*" >&2
    exit 1
}

sha256_of() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"
    else
        echo "?"
    fi
}

ensure_network() {
    # $1 = URL cible. file:// = local (tests) : pas de réseau requis.
    case "$1" in
        file://*) return 0 ;;
    esac
    if command -v curl >/dev/null 2>&1 && curl -fs --max-time 10 -r 0-0 -o /dev/null "$1" 2>/dev/null; then
        return 0
    fi
    echo "Réseau injoignable pour $1"
    if [ -z "${CM1406_NO_WIFI_PROMPT:-}" ] && command -v nmcli >/dev/null 2>&1; then
        echo "Réseaux Wi-Fi visibles :"
        nmcli -t -f SSID dev wifi list 2>/dev/null | head -n 10 || true
        printf "SSID Wi-Fi (Entrée = abandon) : "
        read -r _ssid || _ssid=""
        [ -n "$_ssid" ] || return 1
        printf "Mot de passe Wi-Fi (masqué ; Entrée = réseau ouvert) : "
        stty -echo 2>/dev/null || true
        read -r _pw || _pw=""
        stty echo 2>/dev/null || true
        echo
        if [ -n "$_pw" ]; then
            nmcli dev wifi connect "$_ssid" password "$_pw" >/dev/null 2>&1 || return 1
        else
            nmcli dev wifi connect "$_ssid" >/dev/null 2>&1 || return 1
        fi
        sleep 3
        curl -fs --max-time 10 -r 0-0 -o /dev/null "$1" 2>/dev/null && return 0
        return 1
    fi
    echo "Connecte le Wi-Fi d'abord (ChromeOS : icône réseau bas-droite, puis relance ; VT2 n'a pas de GUI Wi-Fi propre)."
    return 1
}

download_macos() {
    URL=${IPSW_URL:-${CM1406_IPSW_URL:-}}
    if [ -z "$URL" ] && [ -f "$SRC_DIR/ipsw-url.txt" ]; then
        URL=$(head -n 1 "$SRC_DIR/ipsw-url.txt" | tr -d ' \r')
    fi
    [ -n "$URL" ] || die "aucune URL IPSW configurée: --ipsw-url <url>, CM1406_IPSW_URL, ou fichier ipsw-url.txt à côté de l'installateur (récupère l'URL UniversalMac sur ipsw.me ou mesu.apple.com)"
    [ -f "$SRC_DIR/extract_ipsw.py" ] || die "extract_ipsw.py absent de $SRC_DIR (archive incomplète ?)"
    DEST=${CM1406_DOWNLOAD_DIR:-$SRC_DIR}
    mkdir -p "$DEST" 2>/dev/null || true
    if [ ! -w "$DEST" ]; then
        DEST=/tmp/cm1406-macos
        mkdir -p "$DEST"
    fi
    ensure_network "$URL" || die "pas de réseau: connecte le Wi-Fi puis relance --download-macos"
    echo "== téléchargement de macOS (IPSW) -> $DEST/macos.ipsw"
    if command -v curl >/dev/null 2>&1; then
        curl -L -C - --progress-bar -o "$DEST/macos.ipsw" "$URL" || die "échec du téléchargement (curl)"
    elif command -v wget >/dev/null 2>&1; then
        wget -c -O "$DEST/macos.ipsw" "$URL" || die "échec du téléchargement (wget)"
    else
        die "ni curl ni wget pour télécharger — installe l'un des deux ou pré-télécharge l'IPSW"
    fi
    if [ -n "${CM1406_IPSW_SHA256:-}" ]; then
        GOT=$(sha256_of "$DEST/macos.ipsw")
        [ "$GOT" = "$CM1406_IPSW_SHA256" ] || die "SHA-256 IPSW inattendu ($GOT != $CM1406_IPSW_SHA256)"
        echo "   SHA-256 IPSW: OK"
    fi
    echo "== extraction du kernelcache depuis l'IPSW"
    python3 "$SRC_DIR/extract_ipsw.py" "$DEST/macos.ipsw" "$DEST/extracted" \
        || die "extraction impossible (voir le message ci-dessus)"
    PATCHED="$DEST/extracted/kernelcache.patched"
    if [ -f "$SRC_DIR/patch_xnu_cm1406.py" ]; then
        echo "== correctifs VMAPPLE (HVC->SMC, vmaddr->phys) sur l'appareil"
        python3 "$SRC_DIR/patch_xnu_cm1406.py" "$DEST/extracted/kernelcache.bin" --execute --out "$PATCHED" \
            || die "patch XNU échoué"
    else
        echo "   patcher absent de la source: lance patch_xnu_cm1406.py sur l'hôte (macos/cm1406/xnu/)"
        return 0
    fi
    if [ -f "$SRC_DIR/adt.bin" ] && [ -f "$SRC_DIR/boot_args.bin" ] && [ -f "$SRC_DIR/stage0.bin" ] \
        && [ -f "$SRC_DIR/mkpayload.py" ] && [ -f "$SRC_DIR/mk_fit.py" ]; then
        echo "== reconstruction du bundle + FIT sur l'appareil"
        python3 "$SRC_DIR/mkpayload.py" --stage0 "$SRC_DIR/stage0.bin" --kernelcache "$PATCHED" \
            --adt "$SRC_DIR/adt.bin" --boot-args "$SRC_DIR/boot_args.bin" --allow-jump \
            --out "$DEST/payload.bin" || die "mkpayload échoué"
        python3 "$SRC_DIR/mk_fit.py" --kernel "$DEST/payload.bin" --out "$SRC_DIR/payload.fit" \
            || die "mk_fit échoué"
        [ -f "$SRC_DIR/mk_vblock.py" ] || die "mk_vblock.py absent de $SRC_DIR — depthcharge refuse un FIT nu, archive incomplète ?"
        python3 "$SRC_DIR/mk_vblock.py" --fit "$SRC_DIR/payload.fit" --out "$SRC_DIR/payload.vb" \
            --key-file "$DEST/devkey.json" || die "mk_vblock échoué"
        { printf '%s  payload.fit\n' "$(sha256_of "$SRC_DIR/payload.fit")"
          printf '%s  payload.vb\n' "$(sha256_of "$SRC_DIR/payload.vb")"; } > "$SRC_DIR/SHA256SUMS"
        printf 'Bundle macOS reconstruit sur l appareil (%s).\n' "$(date)" > "$SRC_DIR/MACOS_BUNDLE_PRESENT"
        echo "   payload.fit macOS reconstruit, marqueur posé : l'écriture interne est maintenant autorisée"
    else
        echo "   adt.bin/boot_args.bin/stage0 absents de la source: payload.fit inchangé."
        echo "   Place adt.bin + boot_args.bin (outils du dépôt) dans ce dossier pour reconstruire sur l'appareil,"
        echo "   ou reconstruis le bundle sur l'hôte (--with-mac-bundle)."
    fi
}

while [ $# -gt 0 ]; do
    case "$1" in
        --execute) EXECUTE=1 ;;
        --dry-run) EXECUTE=0 ;;
        --target) shift; [ $# -gt 0 ] || die "--target exige un périphérique"; TARGET_DEV=$1 ;;
        --target=*) TARGET_DEV=${1#--target=} ;;
        --download-macos) DOWNLOAD=1 ;;
        --ipsw-url) shift; [ $# -gt 0 ] || die "--ipsw-url exige une URL"; IPSW_URL=$1 ;;
        --ipsw-url=*) IPSW_URL=${1#--ipsw-url=} ;;
        --help|-h) usage; exit 0 ;;
        *) die "option inconnue: $1 (voir --help)" ;;
    esac
    shift
done

echo "== cm1406-device-install — source: $SRC_DIR"

# --- 0. Identification de l'appareil (preflight façon boot-arch/astra) ------
echo "== identification de l'appareil"
MODEL=""
for f in /sys/firmware/devicetree/base/model /proc/device-tree/model; do
    if [ -r "$f" ]; then
        MODEL=$(tr -d '\0' < "$f")
        break
    fi
done
if [ -n "$MODEL" ]; then
    case "$(printf '%s' "$MODEL" | tr 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' 'abcdefghijklmnopqrstuvwxyz')" in
        *tarkin*|*cm1406*|*skywalker*|*mt8189*)
            echo "   modèle: $MODEL (compatibilité CM1406/Tarkin confirmée)" ;;
        *)
            die "modèle non reconnu ('$MODEL') — cet installateur vise le CM1406 (google,tarkin)" ;;
    esac
else
    echo "   modèle DT illisible (hôte de test ?) — on continue avec avertissement"
fi

# --- 1. Source : l'installateur et son payload -------------------------------
[ -f "$SRC_DIR/CM1406_INSTALLER_ROOT" ] \
    || die "marqueur CM1406_INSTALLER_ROOT absent de $SRC_DIR — lance depuis le dossier de l'installateur appareil"
[ -f "$SRC_DIR/write_table.py" ] || die "write_table.py absent de $SRC_DIR (archive incomplète ?)"
if [ "$DOWNLOAD" -eq 1 ]; then
    download_macos
fi
# depthcharge exige un vblock autour du FIT : payload.vb est prioritaire.
if [ -f "$SRC_DIR/payload.vb" ]; then
    FIT="$SRC_DIR/payload.vb"
else
    FIT="$SRC_DIR/payload.fit"
fi
[ -f "$FIT" ] || die "payload.vb/payload.fit absent de $SRC_DIR — lance d'abord le build hôte (./install.sh), dézippe cm1406-device-installer.tar.gz ici, ou télécharge macOS (--download-macos)"
FIT_SHA=$(sha256_of "$FIT")
FIT_SIZE=$(wc -c < "$FIT" | tr -d ' ')
if [ -f "$SRC_DIR/SHA256SUMS" ]; then
    EXPECTED=$(awk -v f="$(basename -- "$FIT")" '$2 == f {print $1}' "$SRC_DIR/SHA256SUMS" | head -n 1)
    if [ -n "$EXPECTED" ] && [ "$EXPECTED" != "$FIT_SHA" ]; then
        die "SHA-256 du payload différent de SHA256SUMS ($FIT_SHA != $EXPECTED) — source corrompue?"
    fi
    echo "   SHA256SUMS: OK ($FIT_SHA)"
fi
BUNDLE_OK=0
if [ -f "$SRC_DIR/MACOS_BUNDLE_PRESENT" ]; then
    BUNDLE_OK=1
fi
if [ -z "$SOURCE_DEV" ]; then
    SOURCE_DEV=$(df --output=source "$SRC_DIR" 2>/dev/null | tail -n 1 || true)
fi

# --- 2. Cible : disque interne eMMC (jamais la source) -----------------------
echo "== candidats disque interne (eMMC)"
FOUND=""
for b in /sys/block/mmcblk[0-9]*; do
    [ -d "$b" ] || continue
    N=$(basename "$b")
    SZ=$(cat "$b/size" 2>/dev/null || echo "?")
    RM=$(cat "$b/removable" 2>/dev/null || echo "?")
    FOUND="$FOUND $N"
    echo "   /dev/$N  secteurs=$SZ  amovible=$RM"
done
[ -n "$FOUND" ] || echo "   (aucun eMMC détecté — normal hors de l'appareil)"
if command -v lsblk >/dev/null 2>&1; then
    lsblk -o NAME,TRAN,RM,SIZE,MODEL,TYPE 2>/dev/null | head -n 20 || true
fi

# --- 3. Plan ------------------------------------------------------------------
echo "== plan"
echo "   source       : $SRC_DIR (device: ${SOURCE_DEV:-inconnu})"
echo "   payload.fit  : $FIT_SIZE octets, sha256=$FIT_SHA"
if [ "$BUNDLE_OK" -eq 1 ]; then
    echo "   bundle macOS : PRÉSENT (saut XNU activé dans le payload)"
else
    echo "   bundle macOS : ABSENT (payload = sonde stage0) — écriture interne REFUSÉE"
fi
echo "   cible        : ${TARGET_DEV:-non choisie (--target requis avec --execute)}"
echo "   écriture     : GPT CM1406 (KERN-A 128 Mio @LBA8192 = FIT, CM1406DATA = reste), GPT en dernier"
if [ "$EXECUTE" -eq 0 ]; then
    echo "== DRY-RUN: aucune écriture. Pour exécuter :"
    echo "   sudo sh $SRC_DIR/cm1406-device-install.sh --execute --target /dev/NOEUD-eMMC"
    exit 0
fi

# --- 4. Gardes avant la moindre écriture -------------------------------------
[ "$BUNDLE_OK" -eq 1 ] \
    || die "aucun bundle macOS dans la source — build hôte requis : ./install.sh --with-mac-bundle <kernelcache> <adt> <boot_args>. La sonde seule n'effacera PAS ChromeOS."
[ -n "$TARGET_DEV" ] || die "--target requis avec --execute (voir les candidats ci-dessus)"
case "$TARGET_DEV" in
    "$SOURCE_DEV"|"$(basename -- "$SOURCE_DEV" 2>/dev/null)")
        die "cible = périphérique source ($TARGET_DEV) — refusé" ;;
esac
if [ ! -b "$TARGET_DEV" ] && [ "$ALLOW_FILE_TARGET" != "1" ]; then
    die "cible $TARGET_DEV inexistante ou non-bloc — refusé"
fi
command -v python3 >/dev/null 2>&1 || die "python3 introuvable (requis pour écrire le GPT) — sur ChromeOS VT2, vérifie que python3 est présent, sinon build la clé depuis un hôte Linux"
echo "⚠⚠ ATTENTION: tout le disque $TARGET_DEV sera EFFACÉ (GPT ChromeOS remplacé)."
echo "   ChromeOS et toutes les données de l'eMMC seront PERDUS (prépare une clé de recovery avant)."
echo "   Éteins tout processus utilisant ce disque. Branche le secteur."

# --- 5. Deux confirmations tapées --------------------------------------------
printf "Tape le nom exact du périphérique cible (%s) : " "$(basename -- "$TARGET_DEV")"
read -r ANS1 || ANS1=""
if [ "$ANS1" != "$(basename -- "$TARGET_DEV")" ]; then
    echo "Annulé: nom de cible différent — rien n'a été écrit."
    exit 1
fi
printf "DERNIÈRE CONFIRMATION — tape exactement : %s : " "$PHRASE"
read -r ANS2 || ANS2=""
if [ "$ANS2" != "$PHRASE" ]; then
    echo "Annulé: phrase de confirmation différente — rien n'a été écrit."
    exit 1
fi

# --- 6. Écriture (helper Python, GPT commité en dernier) ----------------------
DATA_ARG=""
if [ -f "$SRC_DIR/system.tar.gz" ]; then
    DATA_ARG="--data $SRC_DIR/system.tar.gz"
fi
echo "== écriture en cours (ne débranche rien)…"
# shellcheck disable=SC2086
python3 "$SRC_DIR/write_table.py" --target "$TARGET_DEV" --fit "$FIT" $DATA_ARG \
    --confirm-efface-definitif

echo "== TERMINÉ — suite :"
echo "   1. Éteins complètement la machine (pas de simple redémarrage à chaud)."
echo "   2. Retire la clé USB si tu en as booté une."
echo "   3. Allume : Ctrl+D = disque interne (notre payload macOS), Ctrl+U = clé USB de secours."
echo "   4. Si le boot échoue : clé de recovery ChromeOS officielle (Ctrl+R) pour restaurer."
