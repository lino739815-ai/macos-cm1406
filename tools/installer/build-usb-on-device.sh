#!/bin/bash
# build-usb-on-device.sh — build a bootable installer USB for the CM1406
# using the STOCK ChromeOS kernel, re-signed with the developer keys.
#
# Why this method: depthcharge rejected our hand-made stage0 FIT on real
# hardware ("no valid image detected", first hardware test). The method that
# is proven on this board — boot-nixos-on-cm1406's install.sh (MIT) — does
# not ship a custom kernel at all: it extracts the running ChromeOS kernel
# blob from the internal eMMC, re-signs it with the public devkeys
# (`futility vbutil_kernel --repack ... --flags 0`), keeps the embedded
# ChromeOS initramfs, and lets that initramfs mount our rootfs from
# partition 2 of the stick (cmdline root=PARTUUID=%U/PARTNROFF=1).
#
# Adaptation for this project: the rootfs boots to an interactive shell
# (busybox sh on the stock console); the installer menu screen is the
# `installer` command there (stub functions). Nothing is written to the
# internal eMMC: the internal kernel partition and /lib/modules +
# /lib/firmware are only READ. Writes go to the .img file, and — only when
# --device is given — to that external USB stick.
# Crossystem dev-boot flags are NEVER written by this script (repo safety
# rule): it only verifies them read-only and prints the manual commands
# (protocol step 0, docs/PROTOCOLE_TEST_USB.md).
# The stock kernel binary never leaves the device and is never committed.
#
# Usage (on the CM1406, developer mode, VT2/root shell) — copy BOTH files
# into the same folder (Downloads):
#   build-usb-on-device.sh   mk_rootfs_image.py
#   sudo bash build-usb-on-device.sh             # dry-run: print the plan only
#   sudo bash build-usb-on-device.sh --execute --image ./cm1406-shell.img
#   sudo bash build-usb-on-device.sh --execute --image ./cm1406-shell.img --device /dev/sdX
#
# The deliverable is always a flashable .img file (GPT disk image: p1 signed
# stock kernel, p2 rootfs). It is assembled on-device because the stock
# kernel blob inside it must come from this machine — the method proven on
# this board; a synthetic-kernel .img was rejected by depthcharge twice.
# Flash the .img afterwards from anywhere: dd, balenaEtcher, Rufus...
#
# Status: DEVELOPMENT [EXPÉRIMENTAL]. The boot path (stock kernel + repack +
# embedded initramfs + our rootfs) follows a method demonstrated on this
# board by boot-nixos-on-cm1406; our rootfs/init/UI have not run on Tarkin
# yet — in particular the text console (fbcon) after switch_root is
# [THÉORIQUE] until tried. A boot log is kept on the stick at
# /var/log/installer-boot.log (partition 2) for diagnosis.
set -euo pipefail

PROG="$(basename "$0")"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
HELPER="$SCRIPT_DIR/mk_rootfs_image.py"
KERNEL_TYPE_GUID="fe3a2a5d-4f32-41a7-b725-accc3285a309"
DEVKEYS_DIR="/usr/share/vboot/devkeys"
MIN_USB_BYTES=$((8 * 1024 * 1024 * 1024))

# Disk layout of the produced .img (ChromeOS GPT, 512-byte sectors):
# p1 = signed stock kernel (64 MiB), p2 = INSTALLER rootfs (4 GiB),
# plus a 1 MiB end margin for the backup GPT.
P1_START=8192
P1_SECTORS=131072
P2_START=139264
P2_SECTORS=8388608
END_MARGIN_SECTORS=2048
TOTAL_SECTORS=$((P2_START + P2_SECTORS + END_MARGIN_SECTORS))
IMAGE_BYTES=$((TOTAL_SECTORS * 512))

# Stock-style kernel command line (ChromeOS initramfs finds the rootfs on the
# partition right after the kernel partition: PARTNROFF=1), plus our marker.
CMDLINE='console= loglevel=7 init=/sbin/init root=PARTUUID=%U/PARTNROFF=1 rootwait rw noinitrd net.ifnames=0 lsm=capability,landlock,yama,bpf cpuidle.governor=teo irqchip.gicv3_pseudo_nmi=1 cm1406.installer=j1'

die() { echo "error: $*" >&2; exit 1; }
warn() { echo "   [!] $*" >&2; }
info() { echo "$*"; }

EXECUTE=0
FORCE=0
USB_DEV=""
IMAGE_PATH="cm1406-shell.img"
ARGS=("$@")
i=0
while (( i < ${#ARGS[@]} )); do
  arg="${ARGS[$i]}"
  case "$arg" in
    --execute) EXECUTE=1 ;;
    --force) FORCE=1 ;;
    --image)
      i=$((i + 1))
      (( i < ${#ARGS[@]} )) || die "--image needs a file path (e.g. --image ./cm1406-shell.img)."
      IMAGE_PATH="${ARGS[$i]}" ;;
    --device)
      i=$((i + 1))
      (( i < ${#ARGS[@]} )) || die "--device needs a device path (e.g. --device /dev/sdX)."
      USB_DEV="${ARGS[$i]}" ;;
    -h|--help)
      echo "Usage: sudo bash $PROG [--execute] [--image FILE] [--device /dev/sdX] [--force]"
      echo "  (no args)         dry-run: detect and print the plan, write nothing"
      echo "  --execute         build the flashable .img (default: ./cm1406-shell.img)"
      echo "  --image FILE      .img path to build (regular file, never a /dev path)"
      echo "  --device DEV      also flash the .img to DEV (external USB only, erased)"
      echo "  --force           overwrite the .img if it already exists"
      exit 0 ;;
    /dev/*) USB_DEV="$arg" ;;
    *) echo "error: unknown argument: $arg (try --help)" >&2; exit 2 ;;
  esac
  i=$((i + 1))
done

# The deliverable is a regular .img file — never write the image onto a device path.
case "$IMAGE_PATH" in
  /dev/*|"") die "--image must be a regular file path, not a device: '${IMAGE_PATH:-<empty>}'." ;;
esac

partition_path() { # disk, index -> partition device path
  if [[ "$1" =~ [0-9]$ ]]; then printf '%sp%s\n' "$1" "$2"; else printf '%s%s\n' "$1" "$2"; fi
}

# ---------------------------------------------------------------- detection
INFO_LINES=()
MISSING_TOOLS=()
for t in futility cgpt blockdev dd md5sum sha256sum python3 df du truncate; do
  command -v "$t" >/dev/null 2>&1 || MISSING_TOOLS+=("$t")
done

RUNNING_DISK=""; RUNNING_ROOT=""; ROOT_NUM=""; KERN_PART=""; KVER="$(uname -r 2>/dev/null || echo unknown)"
if command -v rootdev >/dev/null 2>&1; then
  RUNNING_DISK="$(rootdev -s -d 2>/dev/null || true)"
  RUNNING_ROOT="$(rootdev -s 2>/dev/null || true)"
  ROOT_NUM="${RUNNING_ROOT##*[!0-9]}"
  if [[ "$ROOT_NUM" =~ ^[0-9]+$ ]] && (( ROOT_NUM >= 3 )); then
    KERN_PART="$(partition_path "$RUNNING_DISK" $((ROOT_NUM - 1)))"
  fi
else
  warn "rootdev not found: cannot detect the running ChromeOS layout (expected on a Chromebook)."
fi
[[ -d "/lib/modules/$KVER" ]] || warn "/lib/modules/$KVER not found (expected on the CM1406 ChromeOS rootfs)."
[[ -f "$DEVKEYS_DIR/kernel.keyblock" && -f "$DEVKEYS_DIR/kernel_data_key.vbprivk" ]] \
  || warn "ChromeOS devkeys missing under $DEVKEYS_DIR (expected on the CM1406)."
[[ -d /lib/firmware ]] || warn "/lib/firmware not found (expected on the CM1406)."

BUSYBOX=""
for p in /bin/busybox /usr/bin/busybox /sbin/busybox /usr/sbin/busybox; do
  [[ -x "$p" ]] && { BUSYBOX="$p"; break; }
done
[[ -n "$BUSYBOX" ]] || warn "busybox not found in /bin, /usr/bin, /sbin, /usr/sbin (needed for the installer rootfs)."

KMOD_SRC=""
for c in kmod modprobe depmod insmod; do
  p="$(command -v "$c" 2>/dev/null || true)"
  if [ -n "$p" ]; then
    KMOD_SRC="$(readlink -f "$p" 2>/dev/null || printf '%s' "$p")"
    break
  fi
done
[[ -n "$KMOD_SRC" ]] || warn "kmod not found on this system: module loading will use busybox fallbacks (less reliable)."

tarkin_usb_boot_flags() {
  local n
  for n in dev_boot_external dev_boot_usb; do
    crossystem "$n" >/dev/null 2>&1 && printf '%s\n' "$n"
  done
  return 0
}
USB_FLAG=""
SIGNED_ONLY=""
if command -v crossystem >/dev/null 2>&1; then
  USB_FLAG="$(tarkin_usb_boot_flags | head -n 1)"
  SIGNED_ONLY="$(crossystem dev_boot_signed_only 2>/dev/null || true)"
else
  warn "crossystem not found (expected on the CM1406)."
fi

# ------------------------------------------------------------------- safety
check_usb_device() {
  local dev="$1" base size sysfs
  [[ -n "$dev" ]] || die "no USB device given (--device /dev/sdX required)."
  [[ -b "$dev" ]] || die "$dev is not a block device."
  case "$dev" in
    *mmcblk0*) die "$dev looks like the internal eMMC — refused." ;;
  esac
  [[ "$dev" != "$RUNNING_DISK" ]] || die "$dev is the disk ChromeOS runs from — refused."
  base="$(basename "$dev")"
  sysfs="$(readlink -f "/sys/class/block/$base" 2>/dev/null || true)"
  [[ "$sysfs" == *"/usb"* ]] || die "$dev does not look like a USB disk (/sys/class/block/$base = ${sysfs:-unknown}) — refused."
  size="$(blockdev --getsize64 "$dev" 2>/dev/null || echo 0)"
  (( size >= MIN_USB_BYTES )) || die "$dev is ${size} bytes; a >= 8 GiB stick is required (firmware/modules copy). Replug a bigger stick."
  (( size >= IMAGE_BYTES )) || die "$dev (${size} bytes) is smaller than the .img (${IMAGE_BYTES} bytes). Replug a bigger stick."
  info "USB device : $dev (${size} bytes) — will be ERASED by the flash step." 
}

print_flag_instructions() {
  echo "Set them yourself in this shell, then re-run (protocol step 0):" >&2
  printf '  sudo crossystem %s=%s\n' "dev_boot_usb" "1" >&2
  printf '  sudo crossystem %s=%s\n' "dev_boot_signed_only" "0" >&2
  echo "  (use dev_boot_external instead of dev_boot_usb if that is your build's name)" >&2
}

# READ-ONLY: verifies the flags set manually by the user; never writes them.
check_usb_boot_flags() {
  local flags=() v signed
  mapfile -t flags < <(tarkin_usb_boot_flags)
  if (( ${#flags[@]} == 0 )); then
    echo "crossystem knows neither dev_boot_external nor dev_boot_usb." >&2
    print_flag_instructions
    exit 1
  fi
  v="$(crossystem "${flags[0]}" 2>/dev/null || true)"
  signed="$(crossystem dev_boot_signed_only 2>/dev/null || true)"
  if [[ "$v" != 1 || "$signed" != 0 ]]; then
    echo "USB boot flags not set (${flags[0]}=$v, signed_only=$signed)." >&2
    print_flag_instructions
    exit 1
  fi
  info "USB boot flags OK: ${flags[0]}=1, signed_only off (verified readback)."
}

# --------------------------------------------------------------------- plan
echo "== CM1406 installer USB builder (.img built on-device from the stock kernel) =="
echo "   mode            : $([[ $EXECUTE -eq 1 ]] && echo EXECUTE || echo 'DRY-RUN (nothing will be written)')"
echo "   running root    : ${RUNNING_ROOT:-unknown} on ${RUNNING_DISK:-unknown}"
echo "   active kernel   : ${KERN_PART:-unknown} (read-only source of the stock blob)"
echo "   kernel release  : $KVER"
echo "   devkeys         : $DEVKEYS_DIR/kernel.keyblock + kernel_data_key.vbprivk"
echo "   busybox         : ${BUSYBOX:-not found}"
echo "   kmod            : ${KMOD_SRC:-not found}"
echo "   usb boot flag   : ${USB_FLAG:-none detected} (signed_only lu : ${SIGNED_ONLY:-inconnu})"
echo "   kernel cmdline  : $CMDLINE"
echo "   signing         : futility vbutil_kernel --repack --flags 0 (devkeys)"
echo "   output .img     : $IMAGE_PATH (${IMAGE_BYTES} bytes logical, sparse file)"
echo "   flash too       : ${USB_DEV:-no (--device /dev/sdX to also flash the stick)}"
if (( ${#MISSING_TOOLS[@]} > 0 )); then
  echo "   missing tools   : ${MISSING_TOOLS[*]} (present on the CM1406; required to EXECUTE)"
fi

if (( EXECUTE == 0 )); then
  cat <<'PLAN'
== Dry-run plan (nothing written) ==
  1. crossystem flags verified READ-ONLY (set them manually first: protocol step 0)
  2. dd the stock kernel blob (active KERN partition -> /var/tmp) and repack:
       futility vbutil_kernel --repack kernel.bin --oldblob stock.bin \
         --keyblock <devkeys>/kernel.keyblock --signprivate <devkeys>/kernel_data_key.vbprivk \
         --config cmdline --flags 0
     then --verify and a <= 64 MiB size check
  3. create the flashable .img (sparse file, ChromeOS GPT via cgpt):
       p1 kernel  8192..139263          (64 MiB, KERN-A, -S 1 -T 1 -P 15)
       p2 data    139264..+4GiB         (INSTALLER, ext4)
  4. rootfs on p2: /sbin/init + interactive shell (embedded below), busybox,
     ChromeOS modules (/lib/modules/$KVER) and firmware copied from the running system
  5. dd the rootfs image and the signed kernel into the .img at the partition
     offsets; extract p1 back out of the .img, md5 + futility --verify; sha256sum
  6. optional (--device /dev/sdX): flash the .img to the stick (ERASED) and
     re-verify the kernel partition read back from the stick
To build the .img:  sudo bash build-usb-on-device.sh --execute --image ./cm1406-shell.img
(flash it afterwards from any OS: dd if=cm1406-shell.img of=STICK bs=4M, or Etcher/Rufus)
PLAN
  exit 0
fi

# ------------------------------------------------------------------ execute
(( EUID == 0 )) || die "EXECUTE needs root: re-run with sudo."
if [[ -e "$IMAGE_PATH" && $FORCE -eq 0 ]]; then
  die "$IMAGE_PATH already exists (use --force to overwrite, or choose another --image path)."
fi
if [[ -n "$USB_DEV" ]]; then
  check_usb_device "$USB_DEV"
  printf 'Type the device path (%s) to ERASE it and continue: ' "$USB_DEV"
  read -r CONFIRM_DEV || true
  [[ "$CONFIRM_DEV" == "$USB_DEV" ]] || die "confirmation mismatch — nothing was written."
fi
(( ${#MISSING_TOOLS[@]} == 0 )) || die "missing tools: ${MISSING_TOOLS[*]}"
[[ -b "$KERN_PART" ]] || die "active ChromeOS kernel partition not found: ${KERN_PART:-?}"
[[ -f "$DEVKEYS_DIR/kernel.keyblock" && -f "$DEVKEYS_DIR/kernel_data_key.vbprivk" ]] \
  || die "ChromeOS developer signing keys are missing ($DEVKEYS_DIR)."
[[ -d "/lib/modules/$KVER" ]] || die "ChromeOS kernel modules not found in /lib/modules/$KVER."
[[ -n "$BUSYBOX" ]] || die "busybox not found (searched /bin, /usr/bin, /sbin, /usr/sbin)."

[[ -f "$HELPER" ]] || die "mk_rootfs_image.py not found next to $0 (copy both files together)."
check_usb_boot_flags

# Free-space preflight: staging copy + image file coexist in /var/tmp.
MOD_MB="$(du -sm "/lib/modules/$KVER" 2>/dev/null | awk '{print $1}')"
FW_MB="$(du -sm /lib/firmware 2>/dev/null | awk '{print $1}')"
NEED_MB=$(( (${MOD_MB:-0} + ${FW_MB:-0}) * 2 + 2048 ))
AVAIL_MB="$(df -m /var/tmp 2>/dev/null | awk 'NR==2{print $4}')"
if [ "${AVAIL_MB:-0}" -lt "$NEED_MB" ]; then
  die "/var/tmp: ${AVAIL_MB:-?} MiB free, ~${NEED_MB} MiB needed (modules+firmware staging + image). Free space first."
fi
info "Free space OK: ${AVAIL_MB} MiB in /var/tmp (need ~${NEED_MB})."

WORK="$(mktemp -d /var/tmp/cm1406-installer.XXXXXX)"
ROOTFS="$WORK/rootfs"
mkdir -p "$ROOTFS"
echo "Work directory: $WORK"

echo "== Reading the stock kernel blob from $KERN_PART (read-only)..."
dd if="$KERN_PART" of="$WORK/stock.bin" bs=1M status=none
printf '%s\n' "$CMDLINE" > "$WORK/cmdline"

echo "== Re-signing the stock kernel with the developer keys (flags 0)..."
futility vbutil_kernel --repack "$WORK/kernel.bin" --oldblob "$WORK/stock.bin" \
  --keyblock "$DEVKEYS_DIR/kernel.keyblock" \
  --signprivate "$DEVKEYS_DIR/kernel_data_key.vbprivk" \
  --config "$WORK/cmdline" --flags 0
futility vbutil_kernel --verify "$WORK/kernel.bin"
(( $(stat -c %s "$WORK/kernel.bin") <= 64 * 1024 * 1024 )) \
  || die "signed kernel exceeds the 64 MiB kernel partition."

echo "== Creating the flashable .img $IMAGE_PATH (sparse, ChromeOS GPT: p1 kernel, p2 rootfs)..."
truncate -s "$IMAGE_BYTES" "$IMAGE_PATH"
cgpt create "$IMAGE_PATH"
cgpt boot -p "$IMAGE_PATH"
cgpt add -i 1 -t kernel -b "$P1_START" -s "$P1_SECTORS" -l KERN-A -S 1 -T 1 -P 15 "$IMAGE_PATH"
cgpt add -i 2 -t data -b "$P2_START" -s "$P2_SECTORS" -l INSTALLER "$IMAGE_PATH"
cgpt show "$IMAGE_PATH"

P2_BYTES=$((P2_SECTORS * 512))

echo "== Assembling the installer rootfs..."
mkdir -p "$ROOTFS/sbin" "$ROOTFS/bin" "$ROOTFS/usr/local/bin" "$ROOTFS/etc" \
         "$ROOTFS/proc" "$ROOTFS/sys" "$ROOTFS/dev" "$ROOTFS/run" "$ROOTFS/tmp" \
         "$ROOTFS/var/log" "$ROOTFS/lib/modules" "$ROOTFS/lib/firmware"

cat > "$ROOTFS/usr/local/bin/installer.sh" <<'CM1406_INSTALLER_UI_EOF'
#!/bin/sh
# CM1406 Installer Shell (J1) -- text UI on the stock-kernel console.
# Full installer-looking screen; every entry is a stub except item 5
# (reboot), which is the only way out besides power-off. Nothing is
# written to any disk by this script. POSIX sh, ASCII only (stock
# console font safety).
PATH=/bin:/sbin:/usr/bin:/usr/sbin
export PATH

size=$(stty size 2>/dev/null || echo "")
case "$size" in
  *\ *) COLS=${size%% *}; LINES=${size##* } ;;
  *) COLS=80; LINES=24 ;;
esac
case "$COLS" in ''|*[!0-9]*) COLS=80 ;; esac
case "$LINES" in ''|*[!0-9]*) LINES=24 ;; esac
[ "$COLS" -lt 40 ] && COLS=40
[ "$COLS" -gt 200 ] && COLS=200
[ "$LINES" -lt 20 ] && LINES=20
INNER=$((COLS - 2))
ESC=$(printf '\033')

border() {
  b="+"
  i=0
  while [ "$i" -lt "$INNER" ]; do b="${b}-"; i=$((i + 1)); done
  printf '%s+\n' "$b"
}

# line TEXT [rev] : one bordered, padded/truncated line
line() {
  txt=$1
  while [ "${#txt}" -gt "$INNER" ]; do txt=${txt%?}; done
  if [ "${2:-}" = "rev" ]; then
    printf '%s|%-*s|%s\n' "$ESC[7m" "$INNER" "$txt" "$ESC[0m"
  else
    printf '|%-*s|\n' "$INNER" "$txt"
  fi
}

clear_screen() { printf '%s[2J%s[H' "$ESC" "$ESC"; }

show_menu() {
  clear_screen
  border
  line " INSTALLER CM1406 - SHELL D INTERFACE (JALON J1)" rev
  border
  line ""
  line " ETAPES DE L INSTALLATION"
  line ""
  line "   > 1. INSTALLER MACOS"
  line "     2. UTILITAIRE DE DISQUE"
  line "     3. TERMINAL"
  line "     4. DIAGNOSTICS J1"
  line "     5. REDEMARRER (SEULE ACTION ACTIVE)"
  line ""
  line " INSTALLATION DE MACOS : fonction non implementee (shell J1)."
  line " AUCUNE ECRITURE SUR LE DISQUE INTERNE N A ETE EFFECTUEE."
  line ""
  border
  line " Choix (1-5) puis ENTREE :"
  border
}

show_stub() {
  clear_screen
  border
  line " INSTALLER CM1406" rev
  border
  line ""
  line " $1"
  line ""
  line " FONCTION NON IMPLEMENTEE DANS LE SHELL J1."
  line " L interface est presente, pas les fonctions."
  line ""
  line " AUCUNE ECRITURE SUR LE DISQUE INTERNE."
  line ""
  border
  line " ENTREE pour revenir au menu."
  border
  printf ' > '
  read -r _dummy || true
}

while true; do
  show_menu
  printf ' Choix : '
  if ! read -r choice; then
    choice=5
  fi
  case "$choice" in
    1) show_stub "1. INSTALLER MACOS" ;;
    2) show_stub "2. UTILITAIRE DE DISQUE" ;;
    3) show_stub "3. TERMINAL" ;;
    4) show_stub "4. DIAGNOSTICS J1" ;;
    5)
      clear_screen
      printf '\nRedemarrage (seule action active du shell J1)...\n'
      exit 0
      ;;
    *)
      printf '\nChoix invalide : %s\n' "$choice"
      sleep 1
      ;;
  esac
done
CM1406_INSTALLER_UI_EOF

cat > "$ROOTFS/sbin/init" <<'CM1406_INIT_EOF'
#!/bin/sh
# CM1406 minimal Linux init (pid 1): mounts, loads stock display/input
# modules (best effort, logged), then interactive shells on the consoles.
# Boot log: /var/log/installer-boot.log (partition 2 of the stick).
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
LOG=/var/log/installer-boot.log
if [ -f /etc/cm1406-installed ]; then MODE=installed; else MODE=installer; fi
mkdir -p /proc /sys /dev /run /var/log 2>/dev/null
mount -t proc proc /proc 2>/dev/null
mount -t sysfs sysfs /sys 2>/dev/null
mount -t devtmpfs devtmpfs /dev 2>/dev/null || mount -t tmpfs tmpfs /dev 2>/dev/null
[ -e /dev/console ] || mknod /dev/console c 5 1 2>/dev/null
[ -e /dev/null ] || mknod /dev/null c 1 3 2>/dev/null
[ -e /dev/tty0 ] || mknod /dev/tty0 c 4 0 2>/dev/null
[ -e /dev/tty1 ] || mknod /dev/tty1 c 4 1 2>/dev/null
[ -e /dev/tty2 ] || mknod /dev/tty2 c 4 2 2>/dev/null

logmsg() {
  if command -v tee >/dev/null 2>&1; then
    echo "[init] $*" | tee -a "$LOG"
  else
    echo "[init] $*" >>"$LOG" 2>/dev/null
    echo "[init] $*"
  fi
}

{
  echo "=== cm1406 minimal linux boot ==="
  echo "uname: $(uname -a 2>/dev/null)"
  echo "cmdline: $(cat /proc/cmdline 2>/dev/null)"
  echo "-- fb/dri devices --"
  ls -l /dev/fb* /dev/dri 2>&1
  echo "-- vtconsole bindings --"
  for f in /sys/class/vtconsole/*/bind; do echo "$f=$(cat $f 2>/dev/null)"; done
} >>"$LOG" 2>&1

loadmod() {
  logmsg "modprobe $1"
  modprobe "$1" >>"$LOG" 2>&1 || logmsg "modprobe $1 FAILED (see $LOG)"
}
for m in mediatek-drm panel-edp panel-simple cros-ec-keyb cros_ec_keyb; do
  loadmod "$m"
done
if [ ! -e /dev/fb0 ]; then
  for ko in $(find /lib/modules -name 'mediatek-drm.ko*' 2>/dev/null); do
    logmsg "insmod $ko"
    insmod "$ko" >>"$LOG" 2>&1 || true
  done
fi
ls -l /dev/fb* >>"$LOG" 2>&1

cat > /etc/shrc <<'SHRC'
PS1='cm1406:~# '
alias installer='sh /usr/local/bin/installer.sh'
alias install-linux='sh /usr/local/bin/install-linux.sh'
alias ll='ls -l'
SHRC

banner() {
  echo ""
  if [ "$MODE" = installed ]; then
    echo "CM1406 Linux (installe sur cette cle USB, noyau ChromeOS stock)"
  else
    echo "CM1406 - Linux minimal (noyau ChromeOS stock, J1)"
    echo "  install-linux      installe CM1406 Linux sur cette cle (vt2)"
  fi
  echo "Shell interactif : tapez vos commandes."
  echo "  installer          ecran d installation J1 (menu, fonctions stub)"
  echo "  lsblk / df -h      partitions et espace"
  echo "  reboot / poweroff  quitter"
  echo "Journal de boot : /var/log/installer-boot.log"
  echo "Ctrl+Alt+F2 / F3 : shells supplementaires"
  echo ""
}

spawn_shell() {
  tty=$1
  while true; do
    ENV=/etc/shrc sh -i </dev/$tty >/dev/$tty 2>&1
    echo "shell $tty termine, respawn..." >>"$LOG" 2>&1
    sleep 1
  done
}

banner
( spawn_shell tty1 ) &
( spawn_shell tty2 ) &
spawn_shell console
CM1406_INIT_EOF

cat > "$ROOTFS/usr/local/bin/install-linux.sh" <<'CM1406_INSTALL_LINUX_EOF'
#!/bin/sh
# install-linux — installe CM1406 Linux sur la cle USB de boot, lance depuis
# le shell interactif (vt2). Flow inspire de install.sh (boot-nixos-on-cm1406) :
# preflight strict, validation de la cible, confirmation explicite tapee,
# copie du systeme, verification, sync. Cible unique : la partition racine
# de la cle de boot (layout GPT inchange : le noyau deja signe demarre le
# systeme installe au reboot). Aucune ecriture sur disque interne.
set -eu
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
MARKER=/etc/cm1406-installer
INSTALLED_MARKER=/etc/cm1406-installed
PAYLOAD=/usr/local/share/cm1406/system

log() { echo "[install-linux] $*"; }
die() { echo "[install-linux] ERREUR: $*" >&2; exit 1; }

# --- preflight -------------------------------------------------------------
case "$(id -u 2>/dev/null)" in 0|"") : ;; *) die "root requis (shell root de vt2)" ;; esac
[ -f "$MARKER" ] || die "pas en mode installer (marqueur $MARKER absent) ; deja installe ?"
[ ! -e "$INSTALLED_MARKER" ] || die "CM1406 Linux deja installe sur cette cle"
[ -d "$PAYLOAD" ] || die "payload systeme absent ($PAYLOAD) : .img a reconstruire"
[ -x "$PAYLOAD/sbin/init" ] || die "payload incomplet : $PAYLOAD/sbin/init absent"
[ -x "$PAYLOAD/bin/sh" ] || die "payload incomplet : shell absent ($PAYLOAD/bin/sh)"
for t in cp rm mkdir mount sync sed; do
  command -v "$t" >/dev/null 2>&1 || die "outil requis absent du shell : $t"
done
case " $(cat /proc/cmdline 2>/dev/null) " in
  *" cm1406.installer=j1 "*) : ;;
  *) die "cmdline inattendue : pas le boot USB CM1406, refus (rien n'a ete modifie)" ;;
esac
ROOTDEV=""
while read -r dev mnt _rest; do
  if [ "$mnt" = "/" ]; then ROOTDEV=$dev; break; fi
done < /proc/mounts
[ -n "$ROOTDEV" ] || die "partition racine introuvable dans /proc/mounts"
case "$ROOTDEV" in
  /dev/sd*|/dev/mmcblk*|/dev/nvme*) : ;;
  *) die "device racine inattendu : $ROOTDEV" ;;
esac
DISK=${ROOTDEV#/dev/}
case "$DISK" in
  sd*) DISK=$(printf '%s' "$DISK" | sed 's/[0-9]*$//') ;;
  mmcblk*|nvme*) DISK=$(printf '%s' "$DISK" | sed 's/p[0-9]*$//') ;;
esac
if [ -e "/sys/class/block/$DISK" ]; then
  LINK=$(readlink "/sys/class/block/$DISK" 2>/dev/null || true)
  case "$LINK" in
    *usb*) : ;;
    *) die "disque racine $DISK pas sur USB (sysfs) : refus, regle du depot" ;;
  esac
fi

cat <<EOF2
================================================================
 CM1406 Linux — installation sur la cle USB de boot
 Cible : $ROOTDEV (partition racine actuelle, disque $DISK)
 Effet : le contenu installateur est remplace par le systeme
         CM1406 Linux installe ; au reboot, meme noyau signe,
         meme layout GPT, shell au prompt cm1406:~#.
         Aucun autre disque n'est touche.
================================================================
EOF2
printf "Tapez INSTALLER (exactement) pour continuer : "
read -r answer || die "lecture de la confirmation impossible"
[ "$answer" = "INSTALLER" ] || die "confirmation non recue : abandon, rien n'a ete modifie"

# --- payload en RAM (tmpfs), outils ensuite utilises depuis la RAM ---------
WORK=/run/cm1406-install
mkdir -p "$WORK"
mount -t tmpfs -o size=1024m tmpfs "$WORK" 2>/dev/null \
  || die "tmpfs $WORK impossible (RAM insuffisante ?)"
log "copie du payload vers la RAM ($WORK/system)..."
cp -a "$PAYLOAD" "$WORK/system" || die "copie du payload echouee"
SYS="$WORK/system"
for t in cp rm mkdir sync; do
  [ -x "$SYS/bin/$t" ] || die "outil manquant dans le payload : $t"
done
export PATH="$SYS/bin:/bin:/sbin:/usr/bin:/usr/sbin"
CP="$SYS/bin/cp"
RM="$SYS/bin/rm"

# --- installation : overlay du payload sur la racine ------------------------
# Les binaires en cours d'execution sont retires avant copie : unlink est
# sans danger (l'inode reste ouvert jusqu'a la sortie du processus).
for d in bin sbin lib usr etc var; do
  [ -d "$SYS/$d" ] || continue
  log "installation de /$d ..."
  $RM -rf "/$d"
  $CP -a "$SYS/$d" "/$d" || die "copie de /$d echouee"
done
mkdir -p /proc /sys /dev /run /var/log 2>/dev/null || true
# Bascule installer -> installe APRES l'overlay (le payload contient encore
# le marqueur installer fige au moment du build).
$RM -f "$MARKER"
printf 'installed\n' > "$INSTALLED_MARKER"

# --- verification -----------------------------------------------------------
[ -x /sbin/init ] || die "verification echouee : /sbin/init absent apres copie"
[ -x /bin/sh ] || die "verification echouee : /bin/sh absent apres copie"
[ -f "$INSTALLED_MARKER" ] || die "verification echouee : marqueur installe absent"
[ ! -e "$MARKER" ] || die "verification echouee : marqueur installer encore present"
sync
log "CM1406 Linux installe sur $ROOTDEV (verification OK)."
printf "Redemarrer maintenant ? [o/N] : "
read -r rb || rb=N
case "$rb" in
  o|O|oui|Oui)
    log "redemarrage..."
    if command -v reboot >/dev/null 2>&1; then reboot; fi
    log "commande reboot introuvable ou retour immediat : tapez reboot"
    ;;
  *) log "Termine. Relancez 'reboot' quand vous voulez demarrer le systeme installe." ;;
esac
CM1406_INSTALL_LINUX_EOF
printf 'installer\n' > "$ROOTFS/etc/cm1406-installer"
chmod 755 "$ROOTFS/sbin/init" "$ROOTFS/usr/local/bin/installer.sh" "$ROOTFS/usr/local/bin/install-linux.sh"

echo "== Copying busybox..."
install -m 755 "$BUSYBOX" "$ROOTFS/bin/busybox"
for a in sh mount umount modprobe insmod rmmod lsmod depmod gzip zcat sleep clear tee \
         find ls cat mkdir mknod stty dmesg grep sed awk head tail df lsblk blkid \
         mountpoint poweroff reboot halt cp mv rm sync dd tar env hostname uname id \
         date ln touch chmod readlink; do
  ln -sf busybox "$ROOTFS/bin/$a" 2>/dev/null || true
done
# Real kmod multicall when the host provides it (ChromeOS does): proper
# dependency resolution (modprobe/depmod) for the stock module tree — the
# same role kmod + depmod-at-boot play in the NixOS boot (tarkin-modules).
if [ -n "$KMOD_SRC" ] && [ -f "$KMOD_SRC" ]; then
  install -m 755 "$KMOD_SRC" "$ROOTFS/bin/kmod"
  for a in modprobe depmod insmod lsmod rmmod; do
    ln -sf kmod "$ROOTFS/bin/$a"
  done
  echo "   kmod copied: $KMOD_SRC"
else
  echo "   [i] no kmod on host: busybox modprobe/insmod fallbacks will be used."
fi
# Carry loader/libraries for dynamically linked busybox/kmod copies.
copy_libs() {
  local bin=$1 lib
  command -v ldd >/dev/null 2>&1 || return 0
  ldd "$bin" 2>/dev/null | awk '/=> \//{print $3} /^\//{print $1}' | while read -r lib; do
    [[ -f "$lib" ]] || continue
    mkdir -p "$ROOTFS$(dirname "$lib")"
    cp -a "$lib" "$ROOTFS$lib" 2>/dev/null || true
  done || true
}
copy_libs "$BUSYBOX"
[ -n "$KMOD_SRC" ] && [ -f "$ROOTFS/bin/kmod" ] && copy_libs "$ROOTFS/bin/kmod"

echo "== Copying ChromeOS kernel modules ($KVER) and firmware..."
cp -a "/lib/modules/$KVER" "$ROOTFS/lib/modules/"
DEPMOD=""
if command -v depmod >/dev/null 2>&1; then
  DEPMOD="$(command -v depmod)"
elif [ -e "$ROOTFS/bin/depmod" ]; then
  DEPMOD="$ROOTFS/bin/depmod"
fi
if [ -n "$DEPMOD" ]; then
  # Decompress, then rebuild the module index (the stock modules.dep refers
  # to the compressed names) — mirrors NixOS' tarkin-modules service.
  find "$ROOTFS/lib/modules/$KVER" -name '*.ko.gz' -type f -exec gzip -df {} + 2>/dev/null || true
  find "$ROOTFS/lib/modules/$KVER" -name '*.ko.xz' -type f -exec xz -df {} + 2>/dev/null || true
  LD_LIBRARY_PATH="$ROOTFS/lib/x86_64-linux-gnu:$ROOTFS/usr/lib/x86_64-linux-gnu:$ROOTFS/lib64:$ROOTFS/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
    "$DEPMOD" -b "$ROOTFS" "$KVER" 2>/dev/null \
    || warn "depmod failed; module autoloading may be incomplete (init tries insmod fallbacks)."
else
  echo "   [i] no depmod available: modules left compressed, copied index reused (kernel insmod decompresses)."
fi
cp -a /lib/firmware/. "$ROOTFS/lib/firmware/"
find "$ROOTFS/lib/firmware" -type f -name '*.xz' -exec xz -df {} + 2>/dev/null || true
find "$ROOTFS/lib/firmware" -type f -name '*.zst' -exec zstd -dfq --rm {} + 2>/dev/null || true
[ -e "$ROOTFS/dev/console" ] || mknod -m 600 "$ROOTFS/dev/console" c 5 1
[ -e "$ROOTFS/dev/null" ] || mknod -m 666 "$ROOTFS/dev/null" c 1 3
[ -e "$ROOTFS/dev/tty0" ] || mknod -m 666 "$ROOTFS/dev/tty0" c 4 0 2>/dev/null || true
sync

echo "== Snapshotting the installed-system payload (usr/local/share/cm1406/system)..."
mkdir -p "$ROOTFS/usr/local/share/cm1406/system"
(cd "$ROOTFS" && tar cf - --exclude='./usr/local/share' .) \
  | (cd "$ROOTFS/usr/local/share/cm1406/system" && tar xf -) \
  || die "payload snapshot failed."
sync

echo "== Building the partition-2 filesystem image (regular file)..."
python3 "$HELPER" --from-dir "$ROOTFS" --out "$WORK/p2.img" \
  --size-bytes "$P2_BYTES" --label INSTALLER --force
echo "== Writing the rootfs image into $IMAGE_PATH partition 2 (offset $P2_START sectors)..."
dd if="$WORK/p2.img" of="$IMAGE_PATH" bs=4M seek=17 conv=notrunc,sparse,fsync status=progress
sync

echo "== Writing the signed kernel into $IMAGE_PATH partition 1 (offset $P1_START sectors)..."
dd if="$WORK/kernel.bin" of="$IMAGE_PATH" bs=512 seek="$P1_START" conv=notrunc,sparse,fsync status=progress
sync
KSIZE="$(stat -c %s "$WORK/kernel.bin")"
dd if="$IMAGE_PATH" of="$WORK/readback.bin" bs=1M skip=4 count=$(( (KSIZE + 1048575) / 1048576 )) status=none
head -c "$KSIZE" "$WORK/readback.bin" > "$WORK/readback.trim"
[[ "$(md5sum < "$WORK/readback.trim" | awk '{print $1}')" == "$(md5sum < "$WORK/kernel.bin" | awk '{print $1}')" ]] \
  || die "the kernel inside $IMAGE_PATH differs from what was written."
futility vbutil_kernel --verify "$WORK/readback.trim" >/dev/null || die "the kernel inside $IMAGE_PATH does not verify."
IMG_SHA256="$(sha256sum "$IMAGE_PATH" | awk '{print $1}')"
info "Image verified: kernel inside the .img matches (md5 + futility --verify)."
info "sha256($IMAGE_PATH) = $IMG_SHA256"

FLASHED=""
if [[ -n "$USB_DEV" ]]; then
  echo "== Flashing $IMAGE_PATH to $USB_DEV (ERASES the stick)..."
  dd if="$IMAGE_PATH" of="$USB_DEV" bs=4M conv=fsync status=progress
  sync
  PART1="$(partition_path "$USB_DEV" 1)"
  for _ in $(seq 1 15); do
    [[ -b "$PART1" ]] && break
    sleep 1
  done
  [[ -b "$PART1" ]] || die "kernel partition did not appear on $USB_DEV after flashing. Replug the stick and check with cgpt show $USB_DEV."
  dd if="$PART1" of="$WORK/devreadback.bin" bs=1M count=$(( (KSIZE + 1048575) / 1048576 )) status=none
  head -c "$KSIZE" "$WORK/devreadback.bin" > "$WORK/devreadback.trim"
  [[ "$(md5sum < "$WORK/devreadback.trim" | awk '{print $1}')" == "$(md5sum < "$WORK/kernel.bin" | awk '{print $1}')" ]] \
    || die "the kernel read back from $USB_DEV differs from the .img. Try another USB port or stick."
  futility vbutil_kernel --verify "$WORK/devreadback.trim" >/dev/null || die "the kernel on $USB_DEV does not verify."
  cgpt show "$USB_DEV"
  sync
  FLASHED=" (also flashed to $USB_DEV and verified there)"
fi

cat <<DONE

[+] Installer .img ready: $IMAGE_PATH$FLASHED
    sha256: $IMG_SHA256
    1. Flash it to a >= 8 GiB USB stick if not flashed already, e.g.:
         sudo dd if=$IMAGE_PATH of=STICK bs=4M status=progress conv=fsync
       (STICK = your USB stick device, e.g. /dev/sdX — check with lsblk, never
        the internal disk; or use balenaEtcher/Rufus)
    2. Power off, plug the stick in, power on. At "OS verification is OFF" press Ctrl+U.
    3. The stock ChromeOS kernel boots (embedded initramfs), mounts this stick as
       root, and an interactive shell appears (prompt cm1406:~#): type commands.
       'installer' shows the J1 menu screen (entries 1-4 are stubs, 5 reboots);
       Ctrl+Alt+F2/F3 give more shells. Power-off also leaves it.
       On vt2, 'install-linux' installs CM1406 Linux onto this stick.
    4. Boot log of the session: partition 2 of the stick, /var/log/installer-boot.log
       (readable from ChromeOS by mounting the INSTALLER partition).
    5. Work files kept for inspection: $WORK (stock.bin read copy, kernel.bin, p2.img).
    6. Afterwards, restore normal flags if desired (ChromeOS dev shell):
         sudo crossystem dev_boot_usb=0 dev_boot_signed_only=1   (or dev_boot_external=0)
DONE
