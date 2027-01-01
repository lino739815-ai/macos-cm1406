#!/bin/sh
# SPDX-License-Identifier: MIT
# install.sh — installation en 1 commande, toutes distributions Linux.
#
#   ./install.sh                    tout : dépendances + tests + build + flash auto de la clé USB détectée
#   ./install.sh --check-only       dépendances + tests seulement (CI)
#   ./install.sh --flash /dev/sdX   idem + écrit l'image sur UNE clé USB
#                                   externe (confirmation FLASHER exigée)
#   ./install.sh --skip-deps        ni paquets système ni bootstrap ziglang
#
# Détecte la famille de distro (Debian/Ubuntu, Fedora/RHEL, Arch, openSUSE,
# Alpine) via /etc/os-release, installe python3/pip/make si manquants, puis
# bootstrap ziglang dans un venv local (.venv/, aucun pip système forcé).
# Aucun pilote graphique hôte n'est requis : le build est 100 % ligne de
# commande (cross-compilation aarch64, pas de GPU utilisé).
#
# Garde-fous (voir AGENTS.md) : ce script n'écrit QUE dans build/ et, avec
# --flash, sur le périphérique USB amovible nommé explicitement. Jamais le
# disque interne, jamais de suppression de ChromeOS : voir docs/DUAL_BOOT.md.
set -eu
cd "$(dirname "$0")"

usage() {
    cat <<'EOF'
Usage: ./install.sh [--check-only] [--skip-deps] [--flash /dev/sdX] [--help]

  (sans option)   TOUT : dépendances, tests, build, détection de la clé USB
                  et flash automatique (confirmation du nom de la clé)
                  build/cm1406-usb.img et affiche la procédure CM1406
  --check-only    dépendances + tests uniquement (aucun build)
  --skip-deps     saute l'installation des paquets et le bootstrap ziglang
  --flash DEV     après le build, écrit l'image sur DEV (clé USB externe
                  uniquement ; confirmation "FLASHER" tapée exigée)
  --with-mac-bundle KC ADT BA
                  payload = stage0 + bundle XNU (saut EL1 autorisé).
                  KC = kernelcache VMAPPLE patche, ADT = arbre Apple,
                  BA = boot_args. Voir docs/INSTALLER_DEVICE.md
  --help          cette aide
EOF
}

die() {
    echo "ERREUR: $*" >&2
    exit 1
}

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------
FLASH_DEV=""
CHECK_ONLY=0
SKIP_DEPS=0
while [ $# -gt 0 ]; do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --check-only) CHECK_ONLY=1 ;;
        --skip-deps) SKIP_DEPS=1 ;;
        --flash) shift; [ $# -gt 0 ] || die "--flash exige un périphérique (ex: --flash /dev/sdX)"; FLASH_DEV=$1 ;;
        --flash=*) FLASH_DEV=${1#--flash=} ;;
        --with-mac-bundle)
            [ $# -ge 4 ] || die "--with-mac-bundle exige <kernelcache> <adt> <boot_args>"
            shift; KC=$1; shift; ADT=$1; shift; BA=$1
            [ -f "$KC" ] || die "kernelcache introuvable: $KC"
            [ -f "$ADT" ] || die "ADT introuvable: $ADT"
            [ -f "$BA" ] || die "boot_args introuvable: $BA"
            CM1406_KERNELCACHE=$KC; CM1406_ADT=$ADT; CM1406_BOOT_ARGS=$BA
            export CM1406_KERNELCACHE CM1406_ADT CM1406_BOOT_ARGS
            echo "bundle macOS: kernelcache=$KC adt=$ADT boot_args=$BA (saut EL1 autorisé)" ;;
        *) die "option inconnue: $1 (voir --help)" ;;
    esac
    shift
done

# ---------------------------------------------------------------------------
# Garde USB : jamais de disque interne (validée tôt ET avant l'écriture)
# ---------------------------------------------------------------------------
validate_usb_dev() {
    # La lettre (sda/sdb) ne compte pas : seul le bus réel (USB/amovible,
    # jamais le disque système) décide — voir installer/tools/validate_usb.sh.
    sh installer/tools/validate_usb.sh "$1"
}

if [ -n "$FLASH_DEV" ]; then
    validate_usb_dev "$FLASH_DEV" || exit 1
fi

# ---------------------------------------------------------------------------
# Détection de la famille de distribution
# ---------------------------------------------------------------------------
detect_family() {
    _id=""; _like=""
    if [ -r /etc/os-release ]; then
        _id=$(sed -n 's/^ID=//p' /etc/os-release | head -n 1 | tr -d '"')
        _like=$(sed -n 's/^ID_LIKE=//p' /etc/os-release | head -n 1 | tr -d '"')
    fi
    FAMILY=unknown
    case "$_id" in
        debian|ubuntu|linuxmint|pop|elementary|raspbian|kali|mx|zorin|deepin|neon|permux)
            FAMILY=debian ;;
        fedora|rhel|centos|rocky|almalinux|oraclelinux|nobara|ultramarine)
            FAMILY=fedora ;;
        arch|manjaro|endeavouros|garuda|artix|steamos|archy|hyperbola)
            FAMILY=arch ;;
        opensuse*|sles|sle|tumbleweed|slowroll)
            FAMILY=suse ;;
        alpine)
            FAMILY=alpine ;;
        *)
            case " $_like " in
                *" debian "*) FAMILY=debian ;;
                *" fedora "*) FAMILY=fedora ;;
                *" arch "*)   FAMILY=arch ;;
                *" suse "*)   FAMILY=suse ;;
            esac ;;
    esac
    echo "hôte: $(uname -s) $(uname -m), distro=${_id:-inconnue} famille=$FAMILY"
}

# Paquets système par famille (python3, pip, make — rien d'autre n'est requis)
family_pkgs() {
    case "$FAMILY" in
        debian) echo "python3 python3-pip python3-venv make" ;;  # python3-venv: requis pour `python3 -m venv` sur Debian (Permux inclus)
        fedora) echo "python3 python3-pip make" ;;
        arch)   echo "python python-pip make" ;;
        suse)   echo "python3 python3-pip make" ;;
        alpine) echo "python3 py3-pip make" ;;
        *)      echo "" ;;
    esac
}

run_install() {
    if [ "$(id -u)" -eq 0 ]; then
        PM=""
    elif command -v sudo >/dev/null 2>&1; then
        PM=sudo
    else
        echo "ERREUR: ni root ni sudo. Installe manuellement: $*" >&2
        return 1
    fi
    case "$FAMILY" in
        debian) $PM apt-get update -qq || true; $PM apt-get install -y "$@" ;;
        fedora) $PM dnf install -y "$@" ;;
        arch)   $PM pacman -Sy --noconfirm --needed "$@" ;;
        suse)   $PM zypper --non-interactive install "$@" ;;
        alpine) $PM apk add --no-cache "$@" ;;
        *)      echo "ERREUR: famille de distro inconnue, paquets: $*" >&2; return 1 ;;
    esac
}

deps_ok() {
    command -v python3 >/dev/null 2>&1 || return 1
    command -v make >/dev/null 2>&1 || return 1
    python3 -m pip --version >/dev/null 2>&1 || command -v pip3 >/dev/null 2>&1 || return 1
    return 0
}

ensure_deps() {
    if deps_ok; then
        echo "dépendances système: OK (python3, pip, make déjà présents)"
        return 0
    fi
    _pkgs=$(family_pkgs)
    [ -n "$_pkgs" ] || die "python3/pip/make manquants et famille inconnue. Installe-les puis relance."
    echo "dépendances manquantes: installation via $FAMILY ($_pkgs)…"
    # shellcheck disable=SC2086
    run_install $_pkgs || echo "AVERTISSEMENT: gestionnaire de paquets en échec, nouvel essai de détection…"
    deps_ok || die "python3/pip/make toujours absents. Installe-les (paquets: $_pkgs) puis relance ./install.sh"
    echo "dépendances système: OK (après installation)"
}

# ---------------------------------------------------------------------------
# Bootstrap ziglang : venv local d'abord, pip utilisateur en secours.
# Évite de casser le Python système des distros modernes (PEP 668).
# ---------------------------------------------------------------------------
pip_install_zig() {
    if python3 -m pip --version >/dev/null 2>&1; then
        python3 -m pip install -q ziglang 2>/dev/null \
            || python3 -m pip install -q --user ziglang 2>/dev/null \
            || python3 -m pip install -q --user --break-system-packages ziglang
    else
        pip3 install -q --user ziglang 2>/dev/null \
            || pip3 install -q --user --break-system-packages ziglang
    fi
}

ensure_zig() {
    if [ -x "$PWD/.venv/bin/python3" ]; then
        PATH="$PWD/.venv/bin:$PATH"
        export PATH
    fi
    if python3 -c "import ziglang" >/dev/null 2>&1; then
        echo "ziglang: OK"
        return 0
    fi
    echo "ziglang: absent — bootstrap (venv local .venv/)…"
    rm -rf .venv
    if python3 -m venv .venv >/dev/null 2>&1 && "$PWD/.venv/bin/pip" install -q ziglang >/dev/null 2>&1; then
        PATH="$PWD/.venv/bin:$PATH"
        export PATH
        echo "ziglang: installé dans .venv/"
        return 0
    fi
    rm -rf .venv
    echo "ziglang: venv impossible ici — repli pip utilisateur…"
    pip_install_zig || die "impossible d'installer ziglang (réseau ?). Essaye: pip install ziglang"
    python3 -c "import ziglang" >/dev/null 2>&1 || die "ziglang installé mais introuvable par python3"
    echo "ziglang: OK (pip utilisateur)"
}

# ---------------------------------------------------------------------------
# Flash USB (uniquement après validation + confirmation tapée)
# ---------------------------------------------------------------------------
flash_usb() {
    validate_usb_dev "$FLASH_DEV" || exit 1
    [ -f build/cm1406-usb.img ] || die "build/cm1406-usb.img absent (build échoué ?)"
    echo "== écriture de l'image sur $FLASH_DEV (clé externe, sera effacée)"
    lsblk "$FLASH_DEV" 2>/dev/null || true
    if [ "${CM1406_FLASH_PRECONFIRMED:-0}" != "1" ]; then
        printf "Tape exactement FLASHER pour confirmer : "
        read -r _ans || _ans=""
        if [ "$_ans" != "FLASHER" ]; then
            echo "Annulé: confirmation FLASHER non reçue, rien n'a été écrit."
            return 0
        fi
    fi
    # Bureau (GNOME/KDE, Permux inclus) : l'automontage peut monter les
    # anciennes partitions de la clé ; on les démonte avant l'écriture brute.
    for _part in "$FLASH_DEV"*; do
        [ -b "$_part" ] || continue
        umount "$_part" 2>/dev/null || true
    done
    dd if=build/cm1406-usb.img of="$FLASH_DEV" bs=4M conv=fsync status=progress 2>/dev/null \
        || dd if=build/cm1406-usb.img of="$FLASH_DEV" bs=4M conv=fsync
    sync 2>/dev/null || true
    echo "== vérification de la clé flashée (GPT + début de KERN-A)"
    _probe=$(mktemp); _want=$(mktemp); _wantgpt=$(mktemp)
    dd if="$FLASH_DEV" of="$_probe" bs=512 skip=8192 count=4 2>/dev/null || true
    dd if=build/cm1406-usb.img of="$_want" bs=512 skip=8192 count=4 2>/dev/null || true
    dd if="$FLASH_DEV" of="$_wantgpt" bs=512 skip=1 count=1 2>/dev/null || true
    if ! cmp -s "$_probe" "$_want" || ! grep -aq "EFI PART" "$_wantgpt"; then
        rm -f "$_probe" "$_want" "$_wantgpt"
        die "vérification échouée : $FLASH_DEV ne contient pas l'image attendue (clé retirée ? écriture incomplète ?) — refais le flash"
    fi
    rm -f "$_probe" "$_want" "$_wantgpt"
    echo "   vérification OK : GPT présent, KERN-A identique à l'image (vblock depthcharge en place)"
    echo "== écriture terminée: $FLASH_DEV"
}

auto_flash() {
    echo "== détection automatique de la clé USB"
    CANDIDATES=$(sh installer/tools/detect_usb.sh 2>/dev/null || true)
    if [ -z "$CANDIDATES" ]; then
        echo "   aucune clé USB amovible détectée — branche-la puis relance, ou : ./install.sh --flash /dev/sdX"
        list_removable
        return 0
    fi
    if [ ! -t 0 ]; then
        echo "   stdin non interactif : flash sauté. Candidat(s) :"
        printf '%s\n' "$CANDIDATES"
        echo "   Relance en interactif, ou : ./install.sh --flash /dev/sdX"
        return 0
    fi
    COUNT=$(printf '%s\n' "$CANDIDATES" | grep -c '')
    if [ "$COUNT" -eq 1 ]; then
        FLASH_DEV=$(printf '%s\n' "$CANDIDATES" | awk '{print $1}')
        echo "   clé détectée : $CANDIDATES (elle sera EFFACÉE)"
        printf "Tape le nom exact (%s) pour flasher, Entrée pour annuler : " "$(basename -- "$FLASH_DEV")"
        read -r _a || _a=""
        if [ "$_a" != "$(basename -- "$FLASH_DEV")" ]; then
            echo "auto-flash annulé — rien n'a été écrit."
            return 0
        fi
    else
        echo "   plusieurs clés USB :"
        printf '%s\n' "$CANDIDATES"
        printf "Tape le chemin exact (/dev/sdX) ou Entrée pour annuler : "
        read -r _a || _a=""
        [ -n "$_a" ] || { echo "auto-flash annulé — rien n'a été écrit."; return 0; }
        FLASH_DEV=$_a
        validate_usb_dev "$FLASH_DEV" || return 0
    fi
    CM1406_FLASH_PRECONFIRMED=1
    export CM1406_FLASH_PRECONFIRMED
    flash_usb
}

list_removable() {
    echo "== périphériques amovibles détectés (branche ta clé USB puis relance avec --flash)"
    if command -v lsblk >/dev/null 2>&1; then
        lsblk -o NAME,TRAN,RM,SIZE,MODEL,TYPE 2>/dev/null | head -n 30 || true
    else
        echo "(lsblk absent: branche la clé et utilise /dev/sdX — vérifie avec dmesg)"
    fi
}

# ---------------------------------------------------------------------------
# Instructions finales (imprimées, jamais exécutées automatiquement)
# ---------------------------------------------------------------------------
print_instructions() {
    cat <<'EOF'

====================================================================
TERMINÉ — suite sur le CM1406 (rien de tout ceci n'est automatique :
le mode développeur Chromebook et le choix du périphérique de boot
sont des gestes physiques, voir docs/DUAL_BOOT.md)
====================================================================
1) Écrire la clé (si pas déjà fait) :
     ./install.sh --flash /dev/sdX        # /dev/sdX = TA clé USB externe
2) SAUVEGARDE tes fichiers Chromebook d'abord : le mode développeur
   efface le disque interne (powerwash).
3) Sur le CM1406, shell développeur (Ctrl+Alt+T puis "shell") :
     sudo crossystem dev_boot_usb=1 dev_boot_signed_only=0
4) Clé branchée, éteint, allume, Ctrl+U  => boot de la sonde stage0.
   Ctrl+D => retour ChromeOS sur le disque interne (dual-boot = ce
   choix à chaque démarrage ; il n'existe PAS de "priorité macOS"
   persistante sur Chromebook, et ChromeOS n'est JAMAIS supprimé
   automatiquement — voir docs/DUAL_BOOT.md).
5) Le verdict = le journal stage0 sur UART0 (docs/BOOT_PROCESS.md).
   Sans adaptateur série : écran noir/figé = comportement NORMAL de la
   sonde (aucune sortie écran dans cette phase). Envoie le journal.
   Écran "Invalid external disk" = format rejeté par depthcharge :
   clé flashée par une vieille version sans vblock -> Rafraîchis le
   dépôt (git pull) et refashe. Écran recovery rouge = dev_boot_usb
   pas encore posé (étape 3) ou clé non détectée (change de port/clé).
Restore des flags : sudo crossystem dev_boot_usb=0 dev_boot_signed_only=1
Audit graphiques : sh scripts/check_graphics.sh (docs/GRAPHICS_DRIVERS.md)
====================================================================
EOF
}

# ---------------------------------------------------------------------------
# Déroulé
# ---------------------------------------------------------------------------
detect_family
if [ "$SKIP_DEPS" -eq 0 ]; then
    ensure_deps
    ensure_zig
else
    echo "dépendances: sautées (--skip-deps)"
fi

echo "== tests (scripts/check.sh)"
sh scripts/check.sh

if [ "$CHECK_ONLY" -eq 1 ]; then
    echo "== --check-only: terminé, aucun build."
    exit 0
fi

echo "== build complet (scripts/build_all.sh)"
sh scripts/build_all.sh

echo "== audit des pilotes graphiques (scripts/check_graphics.sh)"
sh scripts/check_graphics.sh || true

if [ -n "$FLASH_DEV" ]; then
    flash_usb
else
    auto_flash
fi

print_instructions
if [ -n "${CM1406_KERNELCACHE:-}" ]; then
    cat <<'EOF'
Bundle macOS présent -> installateur appareil prêt : build/cm1406-device-installer.tar.gz
(aussi embarqué dans CM1406DATA de la clé). Sur le CM1406 (VT2, login chronos) :
  tar -xzf cm1406-device-installer.tar.gz
  sudo sh cm1406-device-installer/cm1406-device-install.sh            # dry-run
  sudo sh cm1406-device-installer/cm1406-device-install.sh --execute  # efface l'eMMC + installe
Détails, dangers, recovery : docs/INSTALLER_DEVICE.md
EOF
else
    echo "Image SONDE (sans bundle) : l'installateur appareil refusera d'effacer ChromeOS."
    echo "Installation interne : ./install.sh --with-mac-bundle <kernelcache> <adt> <boot_args>"
fi
echo "install.sh: terminé (artefacts dans build/)"
