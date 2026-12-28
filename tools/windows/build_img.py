#!/usr/bin/env python3
"""Build the CM1406 installer .img from any PC (Windows double-click or CLI).

What it does (pure Python stdlib, no other tool required):

1. Downloads the official ChromeOS recovery image for ASUS CM14 (CM1406)
   -- board TARKIN -- from Google's servers (dl.google.com), resolving the
   current URL from recovery.conf (host/scheme validated), and verifies the
   zip MD5 from the same entry.
2. Extracts the stock kernel blob from the recovery image GPT and re-signs
   it with the public ChromeOS developer keys (downloaded from upstream
   vboot on GitHub), cmdline replaced -- the pure-Python equivalent of
   `futility vbutil_kernel --repack --flags 0`.
3. Extracts busybox, the kernel modules and the firmware matching that
   kernel from the recovery rootfs (pure-Python ext4 reader).
4. Assembles a minimal Linux rootfs (interactive shell, see _texts.py) and
   writes it as an ext2 image (pure-Python writer), then packs everything
   into a flashable GPT disk image: cm1406-shell.img (p1 signed stock
   kernel verified inside the image, p2 INSTALLER rootfs), with SHA-256.

Nothing from Google's image is committed to this repo: everything is
downloaded and processed locally at build time. Requires internet access
and ~10 GB of free disk space (recovery zip + .bin), removed afterwards
unless --keep is given. Then flash cm1406-shell.img to a >= 8 GiB USB
stick (balenaEtcher / Rufus / dd) and boot the CM1406 with Ctrl+U after
the manual crossystem step 0 (docs/PROTOCOLE_TEST_USB.md).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import struct
import tarfile
import sys
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import extfs
import gpt
import vboot
from _texts import INIT, INSTALLER_SH, INSTALL_LINUX

CMDLINE = ('console= loglevel=7 init=/sbin/init root=PARTUUID=%U/PARTNROFF=1 '
           'rootwait rw noinitrd net.ifnames=0 '
           'lsm=capability,landlock,yama,bpf cpuidle.governor=teo '
           'irqchip.gicv3_pseudo_nmi=1 cm1406.installer=j1')
RECOVERY_CONF_URL = "https://dl.google.com/dl/edgedl/chromeos/recovery/recovery.conf"
# Pinned fallback (ASUS CM14 / CM1406, board TARKIN) if recovery.conf is
# unreachable at build time. The live conf is preferred (always latest).
FALLBACK_ENTRY = {
    "url": "https://dl.google.com/dl/edgedl/chromeos/recovery/"
           "chromeos_16868.39.0_skywalker_recovery_stable-channel_SkywalkerMPKeys-v15.bin.zip",
    "md5": "1378fc6b00b76cd0d80208577b2a0fbf",
    "zipfilesize": "3032399492",
    "filesize": "6176433152",
}
DEVKEYS_FILES = ("kernel.keyblock", "kernel_data_key.vbprivk")
DEVKEYS_URL_TEMPLATES = [
    "https://raw.githubusercontent.com/coreboot/vboot/{branch}/tests/devkeys/{name}",
]
BUSYBOX_APPLETS = ("sh mount umount modprobe insmod rmmod lsmod depmod gzip zcat "
                   "sleep clear tee find ls cat mkdir mknod stty dmesg grep sed awk "
                   "head tail df lsblk blkid mountpoint poweroff reboot halt cp mv rm "
                   "sync dd tar env hostname uname id date ln touch chmod readlink "
                   "md5sum sha256sum pivot_root").split()

SCRIPT_DIR = Path(__file__).resolve().parent


def log(msg: str) -> None:
    print(msg, flush=True)


def download(url: str, dest: Path, expected_size: int = 0, label: str = "") -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "cm1406-img-builder"})
    log(f"  telechargement {label or url} ...")
    done = 0
    last_report = 0
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if done - last_report >= 256 * 1024 * 1024:
                last_report = done
                log(f"    {done // (1024*1024)} Mio recus...")
    log(f"  recu: {done} octets")
    if expected_size and done != expected_size:
        raise SystemExit(f"erreur: taille inattendue pour {dest.name}: "
                         f"{done} != {expected_size} (telechargement incomplet ?)")
    return dest


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------ recovery image


def resolve_recovery_entry() -> dict:
    """Latest TARKIN entry from Google's recovery.conf (validated URL)."""
    try:
        req = urllib.request.Request(RECOVERY_CONF_URL,
                                     headers={"User-Agent": "cm1406-img-builder"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            text = resp.read().decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - fall back to the pinned entry
        log(f"[!] recovery.conf inaccessible ({exc}); repli sur l'entree epinglee.")
        return dict(FALLBACK_ENTRY)
    blocks = text.replace("\r\n", "\n").split("\n\n")
    for block in blocks:
        entry = {}
        for line in block.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                entry[k.strip()] = v.strip()
        if entry.get("hwidmatch", "").startswith("^TARKIN"):
            url = entry.get("url", "")
            parsed = urllib.parse.urlparse(url)
            if (parsed.scheme != "https" or parsed.netloc != "dl.google.com"
                    or not parsed.path.startswith("/dl/edgedl/chromeos/recovery/")):
                raise SystemExit(f"erreur: URL recovery.conf non fiable refusee: {url}")
            log(f"  image recovery TARKIN: {entry.get('name', '?')}")
            log(f"  version {entry.get('version', '?')}, zip "
                f"{int(entry.get('zipfilesize', '0')) // (1024*1024)} Mio")
            return entry
    log("[!] aucune entree TARKIN dans recovery.conf; repli sur l'entree epinglee.")
    return dict(FALLBACK_ENTRY)


def extract_bin(zip_path: Path, bin_path: Path, expected_size: int = 0) -> Path:
    with zipfile.ZipFile(zip_path) as zf:
        candidates = [i for i in zf.infolist() if i.filename.endswith(".bin")]
        if not candidates:
            raise SystemExit("erreur: aucun fichier .bin dans le zip de recovery")
        info = max(candidates, key=lambda i: i.file_size)
        log(f"  extraction de {info.filename} ({info.file_size} octets)...")
        with zf.open(info) as src, open(bin_path, "wb") as out:
            shutil.copyfileobj(src, out, length=8 * 1024 * 1024)
    if expected_size and bin_path.stat().st_size != expected_size:
        raise SystemExit("erreur: taille du .bin extrait inattendue")
    return bin_path


def ensure_recovery(work: Path, recovery_arg: str, keep: bool = False) -> Path:
    if recovery_arg:
        p = Path(recovery_arg)
        if p.suffix == ".bin":
            return p
        if p.suffix == ".zip":
            bin_path = work / "recovery.bin"
            return extract_bin(p, bin_path)
        raise SystemExit("erreur: --recovery attend un fichier .bin ou .zip")
    bin_path = work / "recovery.bin"
    if bin_path.exists():
        log(f"  recovery.bin deja present: {bin_path}")
        return bin_path
    entry = resolve_recovery_entry()
    zip_path = work / "recovery.zip"
    if not zip_path.exists():
        download(entry["url"], zip_path,
                 expected_size=int(entry.get("zipfilesize", "0") or 0),
                 label="image de restauration ChromeOS (environ 3 Go)")
    expected_md5 = entry.get("md5", "")
    if expected_md5:
        # recovery.conf's md5 covers the downloaded .zip, not the inner
        # .bin (verified against the live TARKIN entry: zip size matches
        # zipfilesize exactly while the .bin md5 differs).
        log("  verification md5 du zip...")
        actual = md5_of(zip_path)
        if actual.lower() != expected_md5.lower():
            raise SystemExit(f"erreur: md5 du zip {actual} != attendu {expected_md5} "
                             f"(supprimez {zip_path} et relancez)")
        log("  md5 OK")
    extract_bin(zip_path, bin_path,
                expected_size=int(entry.get("filesize", "0") or 0))
    if not keep and zip_path.exists():
        # Free disk early (CI runners are space-limited): the .bin is enough.
        zip_path.unlink()
    return bin_path


def ensure_devkeys(work: Path) -> Path:
    keys_dir = work / "devkeys"
    keys_dir.mkdir(parents=True, exist_ok=True)
    for name in DEVKEYS_FILES:
        dest = keys_dir / name
        ok = False
        if dest.exists():
            try:
                if name == "kernel.keyblock":
                    vboot.parse_keyblock(dest.read_bytes())
                else:
                    vboot.parse_private_key(dest.read_bytes())
                ok = True
            except Exception:  # noqa: BLE001 - re-download below
                ok = False
        if not ok:
            last_exc = None
            for branch in ("main", "master"):
                url = DEVKEYS_URL_TEMPLATES[0].format(branch=branch, name=name)
                try:
                    download(url, dest, label=f"cle dev publique {name}")
                    last_exc = None
                    break
                except Exception as exc:  # noqa: BLE001
                    last_exc = exc
            if last_exc is not None:
                raise SystemExit(f"erreur: impossible de telecharger {name}: {last_exc}")
    kb = (keys_dir / "kernel.keyblock").read_bytes()
    priv = (keys_dir / "kernel_data_key.vbprivk").read_bytes()
    _s, alg_kb, n_kb = vboot.parse_keyblock(kb)
    alg_p, n_p, _e, _d = vboot.parse_private_key(priv)
    if alg_kb != alg_p or n_kb != n_p:
        raise SystemExit("erreur: les cles dev telechargees ne correspondent pas")
    return keys_dir


# ------------------------------------------------------------- kernel + rootfs


def find_stock_kernel(recovery_bin: Path, keys_dir: Path) -> bytes:
    kb = (keys_dir / "kernel.keyblock").read_bytes()
    priv = (keys_dir / "kernel_data_key.vbprivk").read_bytes()
    errors = []
    with open(recovery_bin, "rb") as f:
        parts = gpt.read_partitions(f)
        for part in parts:
            if part["type_guid"] != gpt.TYPE_CHROMEOS_KERNEL:
                continue
            size = min(part["sectors"] * gpt.SECTOR, 64 * 1024 * 1024)
            f.seek(part["first_lba"] * gpt.SECTOR)
            blob = f.read(size)
            try:
                # Structural parse only: MP/recovery keys are RSA8192 and
                # need not verify for the body to be repacked.
                info = vboot.parse_preamble(blob)
            except Exception as exc:  # noqa: BLE001 - try next slot
                errors.append(f"p{part['index']}: {exc}")
                continue
            trimmed = blob[:info["body_offset"] + info["body_size"]]
            alg_txt = (f"alg {info['algorithm']}" if info["algorithm"] is not None
                       else "alg MP/inconnu")
            log(f"  noyau stock: partition {part['index']} ({part['name']}), "
                f"{len(trimmed)} octets, version noyau vboot {info['kernel_version']}, {alg_txt}")
            new_blob = vboot.repack_blob(trimmed, kb, priv, CMDLINE.encode("ascii"))
            log(f"  noyau re-signe (cles dev, flags 0): {len(new_blob)} octets, "
                f"signatures verifiees")
            return new_blob
    raise SystemExit("erreur: aucun noyau stock valide trouve dans l'image de "
                     f"recovery ({'; '.join(errors) or 'aucune partition kernel'})")


BIN_DIRS = ("/bin", "/usr/bin", "/sbin", "/usr/sbin")
LIB_DIRS = ("/lib", "/usr/lib", "/lib64", "/usr/lib64")
TOOLS = ("mount", "umount", "mknod", "mkdir", "cat", "ls", "find", "uname",
         "sleep", "tee", "cp", "mv", "rm", "grep", "sed", "head", "tail",
         "dd", "tar", "df", "lsblk", "dmesg", "sync", "env", "hostname",
         "kill", "ps", "poweroff", "reboot", "halt", "gzip", "xargs", "tr",
         "cut", "sort", "wc", "ln", "touch", "basename", "dirname", "date",
         "id", "chmod", "stty", "clear", "which", "du", "md5sum", "sha256sum",
         "readlink", "pivot_root")


def _find_binary(fs: extfs.ExtFSReader, name: str):
    for d in BIN_DIRS:
        try:
            kind, _size = fs.stat(f"{d}/{name}")
        except Exception:  # noqa: BLE001 - try next dir
            continue
        if (kind & extfs.S_IFMT) in (extfs.S_IFREG, extfs.S_IFLNK):
            return f"{d}/{name}"
    return None


def _copy_userland(fs: extfs.ExtFSReader, staging: Path, extra_only: bool = False):
    """Rootfs without busybox (modern ChromeOS): copy dash + core tools
    and their full ELF library closure from the recovery rootfs itself.
    extra_only (busybox images): copy only the critical on-target
    installer binaries (cgpt, mkfs.ext4, vbutil_kernel) + their libs.
    Returns (modes, symlinks, n_tools, n_libs)."""
    modes = {}
    symlinks = {}
    stored = {}   # dest rel -> bytes (memory is fine: a few tens of MB)
    queue = []    # ("interp", absolute path) / ("soname", name)
    seen_sonames = set()

    def store(src: str, dest_rel: str) -> bytes:
        if dest_rel in stored:
            return stored[dest_rel]
        data = fs.read_bytes_follow(src)
        dst = staging / dest_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        stored[dest_rel] = data
        modes[dest_rel] = 0o755
        interp, needed = _elf_interp_and_needed(data)
        if interp:
            queue.append(("interp", interp))
        for n in needed:
            queue.append(("soname", n))
        return data

    n_tools = 0
    if not extra_only:
        shell_src = None
        for cand in ("dash", "ash", "sash", "bash"):
            shell_src = _find_binary(fs, cand)
            if shell_src:
                break
        if not shell_src:
            raise extfs.ExtFSError("aucun shell (dash/ash/bash) dans le rootfs")
        shell_name = shell_src.rsplit("/", 1)[-1]
        store(shell_src, f"bin/{shell_name}")
        if shell_name != "sh":
            symlinks["bin/sh"] = shell_name
        s_interp, s_needed = _elf_interp_and_needed(stored[f"bin/{shell_name}"])
        log(f"  shell: {shell_src} (interp={s_interp!r}, libs={s_needed})")
        for name in TOOLS:
            src = _find_binary(fs, name)
            if src and f"bin/{name}" not in stored:
                store(src, f"bin/{name}")
                n_tools += 1
        kmod_src = _find_binary(fs, "kmod")
        if kmod_src:
            store(kmod_src, "bin/kmod")
            for applet in ("insmod", "modprobe", "rmmod", "lsmod", "depmod"):
                symlinks[f"bin/{applet}"] = "kmod"
                modes.pop(f"bin/{applet}", None)
            log("  suite kmod: binaire kmod + liens insmod/modprobe/depmod/...")
        else:
            for name in ("insmod", "modprobe", "rmmod", "lsmod", "depmod"):
                src = _find_binary(fs, name)
                if src:
                    store(src, f"bin/{name}")
                    n_tools += 1
    # Critical on-target installer binaries (both modes): real binaries,
    # hunted in the recovery rootfs with their library closure.
    for name in ("cgpt", "vbutil_kernel"):
        src = _find_binary(fs, name)
        if src and f"bin/{name}" not in stored:
            store(src, f"bin/{name}")
            n_tools += 1
    if "bin/mkfs.ext4" not in stored:
        src = _find_binary(fs, "mkfs.ext4") or _find_binary(fs, "mke2fs")
        if src:
            store(src, "bin/mkfs.ext4")
            n_tools += 1
    n_libs = 0
    while queue:
        kind, val = queue.pop(0)
        if kind == "interp":
            if val.lstrip("/") not in stored:
                try:
                    store(val, val.lstrip("/"))
                    n_libs += 1
                except Exception as exc:  # noqa: BLE001
                    log(f"  [!] interp {val} illisible: {exc}")
            continue
        if val in seen_sonames:
            continue
        seen_sonames.add(val)
        done = False
        for d in LIB_DIRS:
            try:
                store(f"{d}/{val}", f"{d.lstrip('/')}/{val}")
                n_libs += 1
                done = True
                break
            except Exception:  # noqa: BLE001 - next lib dir
                continue
        if not done:
            log(f"  [!] bibliotheque {val} introuvable dans le rootfs")
    missing = [n for n in ("cgpt", "mkfs.ext4") if f"bin/{n}" not in stored]
    if not extra_only:  # busybox provides these as applets
        for n in ("pivot_root", "sha256sum", "tar", "gzip"):
            if f"bin/{n}" not in stored:
                missing.append(n)
    if missing:
        raise extfs.ExtFSError(
            "outils critiques absents du rootfs recovery: " + ", ".join(missing))
    log("  outils critiques installateur presents: cgpt, mkfs.ext4" +
        ("" if extra_only else f" (+{n_tools} outils userland)"))
    if not extra_only and n_tools < 8:
        raise extfs.ExtFSError(f"userland trop pauvre ({n_tools} outils)")
    return modes, symlinks, n_tools, n_libs


def extract_rootfs(recovery_bin: Path, staging: Path) -> dict:
    """Extract shell/tools + modules + firmware from the first working ROOT slot."""
    errors = []
    with open(recovery_bin, "rb") as f:
        parts = gpt.read_partitions(f)
        log("  table GPT de l'image de recovery:")
        for part in parts:
            log(f"    p{part['index']} {part['name']} type={part['type_guid']} "
                f"first_lba={part['first_lba']} sectors={part['sectors']}")
        for part in parts:
            if part["type_guid"] != gpt.TYPE_CHROMEOS_ROOTFS:
                continue
            base = part["first_lba"] * gpt.SECTOR
            try:
                fs = extfs.ExtFSReader(f, base=base,
                                       max_bytes=part["sectors"] * gpt.SECTOR)
                log(f"  p{part['index']} ({part['name']}): fs lu "
                    f"(bs={fs.block_size}, blocs={fs.blocks_count}, "
                    f"inodes={fs.inodes_count})")
                kver = _pick_kver(fs)
                log(f"  p{part['index']}: version modules {kver}")
                mode = "busybox"
                tool_modes = {}
                symlinks: dict = {}
                try:
                    busybox = _read_busybox(fs)
                except Exception:  # noqa: BLE001 - modern rootfs: no busybox
                    busybox = None
                if busybox:
                    log(f"  p{part['index']}: busybox lu ({len(busybox)} octets)")
                    bin_dir = staging / "bin"
                    bin_dir.mkdir(parents=True, exist_ok=True)
                    (bin_dir / "busybox").write_bytes(busybox)
                    tool_modes, _xl, _nt, _nl = _copy_userland(
                        fs, staging, extra_only=True)
                else:
                    mode = "userland"
                    tool_modes, extra_links, n_tools, n_libs = \
                        _copy_userland(fs, staging)
                    symlinks.update(extra_links)
                    log(f"  userland du rootfs: {n_tools} outils + "
                        f"{n_libs} libs/interp copies")
                log(f"  racine recovery: partition {part['index']} "
                    f"({part['name']}), noyau {kver}, shell mode {mode}")
                mod_dst = staging / "lib" / "modules" / kver
                sub = fs.extract_tree(f"/lib/modules/{kver}", mod_dst)
                for rel, tgt in sub.items():
                    symlinks[f"lib/modules/{kver}/{rel}"] = tgt
                fw_dst = staging / "lib" / "firmware"
                try:
                    sub = fs.extract_tree("/lib/firmware", fw_dst)
                    for rel, tgt in sub.items():
                        symlinks[f"lib/firmware/{rel}"] = tgt
                except extfs.ExtFSError as exc:
                    log(f"[!] /lib/firmware non extrait ({exc}); "
                        f"les modules reseau risquent de manquer du firmware.")
                ko_count = sum(1 for _ in mod_dst.rglob("*.ko*"))
                if ko_count < 10:
                    raise extfs.ExtFSError(f"trop peu de modules extraits ({ko_count})")
                log(f"  modules: {ko_count} fichiers .ko* extraits (noyau {kver})")
                if not (mod_dst / "modules.dep").exists():
                    log("  [!] modules.dep absent apres extraction; "
                        "l'init le regenerera avec depmod si kmod est present.")
                return {"kver": kver, "symlinks": symlinks, "mode": mode,
                        "tool_modes": tool_modes}
            except Exception as exc:  # noqa: BLE001 - try next ROOT slot
                errors.append(f"p{part['index']}: {exc}")
                log(f"  [!] p{part['index']} ({part['name']}) rejete: {exc}")
                continue
    _dump_probe(recovery_bin, parts)
    raise SystemExit("erreur: aucun rootfs recovery exploitable "
                     f"({'; '.join(errors) or 'aucune partition rootfs'})")

def _dump_probe(recovery_bin: Path, parts) -> None:
    """Failure-path diagnostics (kept short so it fits CI annotations):
    re-open the first ROOT slot, summarize its superblock and try a
    couple of directory listings to localize the reader failure."""
    targets = [q for q in parts if q["type_guid"] == gpt.TYPE_CHROMEOS_ROOTFS][:1]
    for part in targets:
        base = part["first_lba"] * gpt.SECTOR
        with open(recovery_bin, "rb") as f:
            try:
                fs = extfs.ExtFSReader(
                    f, base=base, max_bytes=part["sectors"] * gpt.SECTOR)
            except Exception as exc:  # noqa: BLE001
                log(f"diag p{part['index']}: init impossible: {exc}")
                continue
            log(f"diag p{part['index']}: fs bs={fs.block_size} "
                f"blocs={fs.blocks_count} inodes={fs.inodes_count} "
                f"ipg={fs.inodes_per_group} desc={fs.desc_size}")
            def _names(path):
                try:
                    return [n for n, _i, _t in fs.listdir(path)]
                except Exception as exc:  # noqa: BLE001
                    return [f"ECHEC {exc}"]
            lib = _names("/lib")
            log(f"diag /lib ({len(lib)}): {lib[:30]}")
            mods = _names("/lib/modules")
            log(f"diag /lib/modules: {mods[:8]}")
            if mods and not mods[0].startswith("ECHEC"):
                sub = _names(f"/lib/modules/{mods[0]}")
                log(f"diag /lib/modules/{mods[0]} ({len(sub)}): {sub[:12]}")
            for probe_path in ("/lib/firmware", "/usr/lib/firmware"):
                log(f"diag {probe_path}: {len(_names(probe_path))} entrees")
            allbin = set(_names("/bin")) | set(_names("/usr/bin")) \
                | set(_names("/sbin")) | set(_names("/usr/sbin"))
            wanted = ["mkdir", "cat", "ls", "cp", "find", "uname", "tee",
                      "df", "head", "tail", "dd", "gzip", "hostname", "env",
                      "tr", "kill", "ps", "true", "false", "test", "[",
                      "insmod", "modprobe", "rmmod", "lsmod", "depmod",
                      "kmod", "poweroff", "reboot", "halt", "sync"]
            log(f"diag presents: {[w for w in wanted if w in allbin]}")
            binall = _names("/bin")
            log(f"diag /bin A: {binall[:58]}")
            log(f"diag /bin B: {binall[58:]}")
            for probe_bin in ("/bin/dash", "/bin/mount", "/bin/cat"):
                try:
                    head = fs.read_bytes_follow(probe_bin)[:262144]
                    interp, needed = _elf_interp_and_needed(head)
                    log(f"diag ELF {probe_bin}: interp={interp!r} needed={needed}")
                except Exception as exc:  # noqa: BLE001
                    log(f"diag ELF {probe_bin}: ECHEC {exc}")



def _elf_interp_and_needed(data: bytes):
    """(interp, [DT_NEEDED...]) for an ELF64-LE binary; ([], []) fallback
    fields: interp is None when static/no PT_INTERP."""
    if len(data) < 64 or data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        return None, []
    phoff = struct.unpack_from("<Q", data, 32)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 54)
    loads = []
    interp = None
    dyn = None
    for i in range(phnum):
        off = phoff + i * phentsize
        if off + 56 > len(data):
            break
        p_type, _flags, p_offset, p_vaddr, _paddr, p_filesz = struct.unpack_from(
            "<IIQQQQ", data, off)
        if p_type == 1:
            loads.append((p_vaddr, p_offset, p_filesz))
        elif p_type == 3:
            interp = data[p_offset:p_offset + p_filesz].split(b"\0")[0].decode(
                "utf-8", "surrogateescape")
        elif p_type == 2:
            dyn = (p_offset, p_filesz)

    def va2off(va):
        for vaddr, poff, fsz in loads:
            if vaddr <= va < vaddr + fsz:
                return poff + (va - vaddr)
        return None

    needed = []
    if dyn:
        strtab_va = None
        entries = []
        doff, dsz = dyn
        for j in range(dsz // 16):
            tag, val = struct.unpack_from("<qQ", data, doff + j * 16)
            if tag == 0:
                break
            entries.append((tag, val))
            if tag == 3:
                strtab_va = val
        soff = va2off(strtab_va) if strtab_va is not None else None
        if soff is not None:
            for tag, val in entries:
                if tag == 1:
                    end = data.find(b"\0", soff + val)
                    needed.append(data[soff + val:end].decode(
                        "utf-8", "surrogateescape"))
    return interp, needed


def _read_busybox(fs: extfs.ExtFSReader) -> bytes:
    errors = []
    for cand in ("/bin/busybox", "/usr/bin/busybox",
                 "/bin/busybox-static", "/usr/bin/busybox-static",
                 "/sbin/busybox", "/usr/sbin/busybox"):
        try:
            data = fs.read_bytes_follow(cand)
            if data:
                return data
            errors.append(f"{cand}: vide")
        except Exception as exc:  # noqa: BLE001 - next candidate path
            errors.append(f"{cand}: {exc}")
    raise extfs.ExtFSError(
        "busybox introuvable (" + "; ".join(errors) + ")")


def _pick_kver(fs: extfs.ExtFSReader) -> str:
    kvers = []
    for name, _ino, ftype in fs.listdir("/lib/modules"):
        if ftype == 2:  # directory
            try:
                fs.stat(f"/lib/modules/{name}/modules.dep")
                kvers.append(name)
            except extfs.ExtFSError:
                continue
    if not kvers:
        raise extfs.ExtFSError("aucun /lib/modules/*/modules.dep")
    return sorted(kvers)[0]


# ------------------------------------------------------------------ assembly


def _build_system_tarball(staging: Path, modes: dict, symlinks: dict) -> Path:
    """Write usr/local/share/cm1406/system.tar.gz (+ .sha256) from the
    staging tree — the single verified artifact (like NixOS' rootfs
    tarball) that the on-target install-linux unpacks onto a freshly
    partitioned target. Modes come from the plan (host modes are
    unreliable); symlinks come from the plan map. The share dir itself
    is excluded (the tarball lives there)."""
    share_rel = "usr/local/share"

    def _pruned(rel: str) -> bool:
        return rel == share_rel or rel.startswith(share_rel + "/")

    entries = []  # (arcname, kind, mode, payload path|link target)
    for dirpath, dirnames, filenames in os.walk(staging):
        rel_dir = os.path.relpath(dirpath, staging)
        rel_dir = "" if rel_dir == "." else Path(rel_dir).as_posix()
        keep = []
        for d in dirnames:
            rel = f"{rel_dir}/{d}" if rel_dir else d
            if _pruned(rel):
                continue
            keep.append(d)
            entries.append((rel, "dir", modes.get(rel, 0o755), None))
        dirnames[:] = keep
        for fn in filenames:
            rel = f"{rel_dir}/{fn}" if rel_dir else fn
            if _pruned(rel):
                continue
            entries.append((rel, "file", modes.get(rel, 0o644), Path(dirpath, fn)))
    for rel, tgt in symlinks.items():
        if not _pruned(rel):
            entries.append((rel, "link", 0o777, tgt))
    entries.sort(key=lambda e: e[0])
    share_dir = staging / "usr" / "local" / "share" / "cm1406"
    share_dir.mkdir(parents=True, exist_ok=True)
    tar_path = share_dir / "system.tar.gz"
    with tarfile.open(tar_path, "w:gz", format=tarfile.PAX_FORMAT) as tf:
        for name, kind, mode, payload in entries:
            ti = tarfile.TarInfo(name)
            ti.mtime = 0
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            ti.mode = mode
            if kind == "dir":
                ti.type = tarfile.DIRTYPE
                tf.addfile(ti)
            elif kind == "link":
                ti.type = tarfile.SYMTYPE
                ti.linkname = payload
                tf.addfile(ti)
            else:
                data = Path(payload).read_bytes()
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
    digest = hashlib.sha256(tar_path.read_bytes()).hexdigest()
    (share_dir / "system.tar.gz.sha256").write_text(
        f"{digest}  system.tar.gz\n", encoding="utf-8")
    return tar_path


def build_staging(staging: Path, symlinks: dict, tool_modes=None,
                  with_busybox: bool = True) -> dict:
    for rel in ("proc", "sys", "dev", "run", "var/log", "etc", "sbin",
                "usr/local/bin", "lib/modules", "lib/firmware", "bin"):
        (staging / rel).mkdir(parents=True, exist_ok=True)
    (staging / "sbin" / "init").write_text(INIT, encoding="utf-8", newline="\n")
    (staging / "usr" / "local" / "bin" / "installer.sh").write_text(
        INSTALLER_SH, encoding="utf-8", newline="\n")
    (staging / "usr" / "local" / "bin" / "install-linux.sh").write_text(
        INSTALL_LINUX, encoding="utf-8", newline="\n")
    (staging / "etc" / "cm1406-installer").write_text("installer\n", encoding="utf-8")
    merged = dict(symlinks)
    modes = {}
    if with_busybox:
        for applet in BUSYBOX_APPLETS:
            merged[f"bin/{applet}"] = "busybox"
        modes["bin/busybox"] = 0o755
    if tool_modes:
        modes.update(tool_modes)
    modes.update({"sbin/init": 0o755, "usr/local/bin/installer.sh": 0o755,
                  "usr/local/bin/install-linux.sh": 0o755})
    # Installed-system artifact (NixOS-style): one verified tarball the
    # on-target install-linux script unpacks onto a fresh partition.
    tar_path = _build_system_tarball(staging, modes, merged)
    log(f"  artefact systeme: {tar_path.name} ({tar_path.stat().st_size} octets)")
    return {"symlinks": merged, "modes": modes}


def assemble(staging: Path, plan: dict, work: Path, out_img: Path,
             kernel_blob: bytes) -> None:
    p2_path = work / "p2.img"
    writer = extfs.Ext2Writer(staging, p2_path, symlinks_extra=plan["symlinks"],
                              mode_overrides=plan["modes"],
                              volume_label="INSTALLER")
    blocks = writer.build()
    log(f"  rootfs p2: {blocks} blocs de 4 Kio ({blocks * 4096} octets)")
    p2_sectors = blocks * (extfs.BLOCK_SIZE // gpt.SECTOR)  # 4096-byte blocks -> 512-byte sectors
    total = gpt.create_image(out_img, p2_sectors)
    log(f"  image {out_img.name}: {total * gpt.SECTOR} octets "
        f"({total * gpt.SECTOR // (1024*1024)} Mio), GPT ChromeOS")
    with open(out_img, "r+b") as img, open(p2_path, "rb") as p2:
        img.seek(gpt.KERNEL_BEGIN * gpt.SECTOR)
        img.write(kernel_blob)
        img.seek(gpt.ROOT_BEGIN * gpt.SECTOR)
        shutil.copyfileobj(p2, img, length=8 * 1024 * 1024)
        img.flush()
    # verification: re-read the GPT and the kernel from inside the .img
    with open(out_img, "rb") as f:
        parts = gpt.read_partitions(f)
        kern = [p for p in parts if p["name"] == "KERN-A"]
        if not kern:
            raise SystemExit("erreur: partition KERN-A absente de l'image produite")
        f.seek(kern[0]["first_lba"] * gpt.SECTOR)
        blob = f.read(min(kern[0]["sectors"] * gpt.SECTOR, 64 * 1024 * 1024))
        vboot.parse_and_verify(blob)
    digest = sha256_of(out_img)
    log(f"  verification OK: noyau relu dans le .img, signatures valides")
    log(f"  sha256({out_img.name}) = {digest}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Construire cm1406-shell.img depuis l'image de restauration "
                    "ChromeOS officielle (TARKIN). Voir README.md.")
    ap.add_argument("--out", default="cm1406-shell.img",
                    help="fichier .img a produire (defaut: ./cm1406-shell.img)")
    ap.add_argument("--workdir", default=str(SCRIPT_DIR / "cm1406-work"),
                    help="dossier de travail (telechargements, ~10 Go)")
    ap.add_argument("--recovery", default="",
                    help="image recovery .bin ou .zip deja telechargee")
    ap.add_argument("--keep", action="store_true",
                    help="garder l'image de recovery telechargee apres le build")
    ap.add_argument("--force", action="store_true",
                    help="ecraser --out s'il existe deja")
    args = ap.parse_args(argv)

    out_img = Path(args.out)
    if str(out_img).startswith("/dev/"):
        print("erreur: --out doit etre un fichier regulier, pas un peripherique")
        return 2
    if out_img.exists() and not args.force:
        print(f"erreur: {out_img} existe deja (utilisez --force pour ecraser)")
        return 2
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    staging = work / "rootfs"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    log("== CM1406 .img builder (depuis ce PC) ==")
    log("[1/5] cles dev publiques (upstream vboot)...")
    keys_dir = ensure_devkeys(work)
    log("[2/5] image de restauration ChromeOS TARKIN...")
    recovery_bin = ensure_recovery(work, args.recovery, keep=args.keep)
    log("[3/5] noyau stock extrait et re-signe (Python pur)...")
    kernel_blob = find_stock_kernel(recovery_bin, keys_dir)
    log("[4/5] extraction shell/outils + modules + firmware du rootfs recovery...")
    extracted = extract_rootfs(recovery_bin, staging)
    if not args.keep and not args.recovery:
        downloaded_bin = work / "recovery.bin"
        if downloaded_bin.exists():
            log(f"  suppression de {downloaded_bin} ({downloaded_bin.stat().st_size} octets)")
            downloaded_bin.unlink()
    plan = build_staging(staging, extracted["symlinks"],
                           extracted.get("tool_modes"),
                           extracted.get("mode") == "busybox")
    log("[5/5] assemblage du .img (ext2 pur Python + GPT)...")
    assemble(staging, plan, work, out_img, kernel_blob)

    if not args.keep and not args.recovery:
        for name in ("recovery.bin", "recovery.zip"):
            p = work / name
            if p.exists():
                log(f"  suppression de {p} ({p.stat().st_size} octets)")
                p.unlink()
    for name in ("p2.img",):
        p = work / name
        if p.exists():
            p.unlink()
    print()
    print(f"[+] .img pret: {out_img}")
    print("    Flashez-le sur une cle USB >= 8 Go (balenaEtcher, Rufus ou dd),")
    print("    puis sur le CM1406: etape 0 (crossystem dev_boot_usb=1,")
    print("    dev_boot_signed_only=0), extinction, cle branchee, Ctrl+U.")
    print("    Un shell interactif doit demarrer (prompt cm1406:~#).")
    print("    Journal de boot: partition INSTALLER, /var/log/installer-boot.log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
