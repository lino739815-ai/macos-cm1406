"""Unit tests for tools/windows/ (the .bat -> .img builder).

Everything runs offline with synthetic fixtures:

* vboot repack: a fake "stock" blob is packed with the project's other
  implementation (tools/installer/sign_offdevice.py) under a throwaway
  RSA key, then repacked with the Windows builder's vboot.py under a
  second throwaway key, and verified by BOTH implementations (cross-check
  of the futility --repack layout, cmdline config-area surgery included);
* GPT write/read round-trip;
* ext2 writer -> ext4/ext2 reader round-trip (incl. double-indirect file);
* ext4 reader against a hand-crafted extent + indexed-directory (dx)
  volume, independent of the writer;
* _texts.py drift guard vs the on-device builder heredocs;
* CLI refusals of build_img.py.

Nothing here downloads Google's recovery image or proves the on-device
boot: the Windows-built .img stays [EXPÉRIMENTAL] until tried on a CM1406.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "tools" / "windows"
INST = ROOT / "tools" / "installer"
sys.path.insert(0, str(WIN))
sys.path.insert(0, str(INST))

import _texts  # noqa: E402
import build_img  # noqa: E402
import extfs  # noqa: E402
import gpt  # noqa: E402
import sign_offdevice  # noqa: E402
import vboot  # noqa: E402


# ------------------------------------------------------------ test key helper


def make_keypair(prime_bits: int = 512):
    """Throwaway RSA1024 keypair (algorithm 1) as sign_offdevice expects."""
    n, e, d = sign_offdevice._generate_test_key(prime_bits)
    n_bytes = (n.bit_length() + 7) // 8
    arrsize = n_bytes // 4
    n0inv = (-pow(n & 0xFFFFFFFF, -1, 1 << 32)) % (1 << 32)
    blob = (struct.pack("<II", arrsize, n0inv)
            + n.to_bytes(n_bytes, "little") + b"\x00" * n_bytes)
    packed_key = struct.pack("<IIIIIIII", 32, 0, len(blob), 0, 1, 0, 1, 0)
    keyblock = bytearray(80 + 32 + len(blob))
    keyblock[0:8] = sign_offdevice.KEYBLOCK_MAGIC
    struct.pack_into("<II", keyblock, 8, 2, 1)
    struct.pack_into("<I", keyblock, 16, len(keyblock))
    keyblock[80:112] = packed_key
    keyblock[112:112 + len(blob)] = blob
    priv = struct.pack("<II", 1, 0) + sign_offdevice._der_encode_rsa_private(n, e, d)
    return bytes(keyblock), priv


def fake_fit(size: int = 8192) -> bytes:
    """Minimal FDT-looking body start: magic + totalsize + zeros."""
    fit = bytearray(size)
    struct.pack_into(">II", fit, 0, 0xD00DFEED, size)
    return bytes(fit)


class TestVbootRepack(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kb_stock, cls.priv_stock = make_keypair()
        cls.kb_dev, cls.priv_dev = make_keypair()
        fit = fake_fit()
        cls.old_blob = sign_offdevice.pack_blob(
            fit, cls.kb_stock, cls.priv_stock,
            config=b"root=PARTUUID=OLD console=tty0", version=7)
        cls.new_cmdline = b"root=PARTUUID=%U/PARTNROFF=1 cm1406.installer=j1"

    def test_stock_blob_verifies_with_windows_parser(self) -> None:
        info = vboot.parse_and_verify(self.old_blob)
        self.assertEqual(info["kernel_version"], 7)

    def test_repack_preserves_body_except_config(self) -> None:
        new_blob = vboot.repack_blob(self.old_blob, self.kb_dev, self.priv_dev,
                                     self.new_cmdline)
        old_info = vboot.parse_and_verify(self.old_blob)
        new_info = vboot.parse_and_verify(new_blob)
        old_body = self.old_blob[old_info["body_offset"]:
                                  old_info["body_offset"] + old_info["body_size"]]
        new_body = new_blob[new_info["body_offset"]:
                             new_info["body_offset"] + new_info["body_size"]]
        self.assertEqual(len(old_body), len(new_body))
        cfg = sign_offdevice._roundup(8192)
        self.assertEqual(old_body[:cfg], new_body[:cfg])
        self.assertEqual(old_body[cfg + 4096:], new_body[cfg + 4096:])
        self.assertTrue(new_body[cfg:].startswith(self.new_cmdline))
        self.assertEqual(new_body[cfg + len(self.new_cmdline):cfg + 4096],
                         b"\x00" * (4096 - len(self.new_cmdline)))
        self.assertEqual(new_info["flags"], 0)
        self.assertEqual(new_info["kernel_version"], 7)

    def test_repack_output_verifies_with_sign_offdevice(self) -> None:
        new_blob = vboot.repack_blob(self.old_blob, self.kb_dev, self.priv_dev,
                                     self.new_cmdline)
        summary = sign_offdevice.verify_blob(new_blob)
        self.assertEqual(summary["flags"], 0)

    def test_tampered_body_rejected(self) -> None:
        new_blob = bytearray(vboot.repack_blob(
            self.old_blob, self.kb_dev, self.priv_dev, self.new_cmdline))
        info = vboot.parse_and_verify(bytes(new_blob))
        new_blob[info["body_offset"] + 100] ^= 0xFF
        with self.assertRaises(vboot.VbootError):
            vboot.parse_and_verify(bytes(new_blob))

    def test_unknown_old_algorithm_still_repacks(self) -> None:
        # Recovery/MP stock blobs use RSA8192 keys (alg 8 in the wild):
        # signature verification of the OLD blob must not block repacking.
        patched = bytearray(self.old_blob)
        struct.pack_into("<I", patched, 80 + 16, 8)  # data-key algorithm = 8
        with self.assertRaises(vboot.VbootError):
            vboot.parse_and_verify(bytes(patched))
        new_blob = vboot.repack_blob(bytes(patched), self.kb_dev,
                                     self.priv_dev, self.new_cmdline)
        vboot.parse_and_verify(new_blob)
        sign_offdevice.verify_blob(new_blob)

    def test_mismatched_devkey_rejected(self) -> None:
        with self.assertRaises(vboot.VbootError):
            vboot.repack_blob(self.old_blob, self.kb_dev, self.priv_stock,
                              self.new_cmdline)


class TestGpt(unittest.TestCase):
    def test_create_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "x.img"
            total = gpt.create_image(img, p2_sectors=1048576)
            self.assertEqual(total, gpt.ROOT_BEGIN + 1048576 + gpt.TAIL_RESERVE)
            marker = b"CM1406MARKER"
            with open(img, "r+b") as f:
                f.seek(gpt.KERNEL_BEGIN * gpt.SECTOR)
                f.write(marker)
                f.seek(0)
                parts = gpt.read_partitions(f)
            by_name = {p["name"]: p for p in parts}
            self.assertEqual(by_name["KERN-A"]["first_lba"], 8192)
            self.assertEqual(by_name["KERN-A"]["sectors"], 131072)
            self.assertEqual(by_name["KERN-A"]["type_guid"], gpt.TYPE_CHROMEOS_KERNEL)
            self.assertEqual(by_name["KERN-A"]["attrs"], gpt.KERNEL_ATTRS)
            self.assertEqual(by_name["INSTALLER"]["first_lba"], 139264)
            self.assertEqual(by_name["INSTALLER"]["sectors"], 1048576)
            with open(img, "rb") as f:
                f.seek(gpt.KERNEL_BEGIN * gpt.SECTOR)
                self.assertEqual(f.read(len(marker)), marker)


class TestExt2RoundTrip(unittest.TestCase):
    def test_write_then_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "staging"
            (staging / "bin").mkdir(parents=True)
            (staging / "sub" / "deep").mkdir(parents=True)
            (staging / "lib").mkdir(parents=True)
            small = b"hello cm1406\n"
            (staging / "hello.txt").write_bytes(small)
            big = (b"0123456789abcdef" * (5 * 1024 * 1024 // 16)) + b"tail!"
            (staging / "big.bin").write_bytes(big)
            (staging / "sub" / "deep" / "file.ko").write_bytes(b"\x7fELF fake module")
            (staging / "bin" / "busybox").write_bytes(b"FAKEBUSYBOX" * 100)
            out = Path(tmp) / "p2.img"
            writer = extfs.Ext2Writer(
                staging, out,
                symlinks_extra={"bin/sh": "busybox", "lib/link": "../hello.txt"},
                mode_overrides={"bin/busybox": 0o755})
            blocks = writer.build()
            self.assertTrue(out.exists())
            self.assertEqual(out.stat().st_size, blocks * 4096)
            with open(out, "rb") as f:
                fs = extfs.ExtFSReader(f)
                self.assertEqual(fs.read_bytes("/hello.txt"), small)
                got_big = fs.read_bytes("/big.bin")
                self.assertEqual(hashlib.sha256(got_big).hexdigest(),
                                 hashlib.sha256(big).hexdigest())
                self.assertEqual(fs.read_bytes("/sub/deep/file.ko"),
                                 b"\x7fELF fake module")
                self.assertEqual(fs.read_bytes("/bin/busybox"), b"FAKEBUSYBOX" * 100)
                mode, _sz = fs.stat("/bin/busybox")
                self.assertEqual(mode & 0o777, 0o755)
                self.assertEqual(fs.readlink("/bin/sh"), "busybox")
                self.assertEqual(fs.readlink("/lib/link"), "../hello.txt")
                root_names = {n for n, _i, _t in fs.listdir("/")}
                self.assertTrue({"hello.txt", "big.bin", "sub", "bin", "lib",
                                 "lost+found"} <= root_names)
                sub_names = {n for n, _i, _t in fs.listdir("/sub")}
                self.assertEqual(sub_names, {"deep"})


def _dir_block(entries, size: int = 4096) -> bytes:
    """Pack (name, ino, ftype) linear dirents into one block."""
    blk = bytearray(size)
    off = 0
    for idx, (name, ino, ftype) in enumerate(entries):
        nb = name if isinstance(name, bytes) else name.encode()
        elen = (8 + len(nb) + 3) & ~3
        if idx == len(entries) - 1:
            elen = size - off
        struct.pack_into("<IHBB", blk, off, ino, elen, len(nb), ftype)
        blk[off + 8:off + 8 + len(nb)] = nb
        off += elen if idx < len(entries) - 1 else 0
    return bytes(blk)


def build_handmade_ext4(path: Path) -> None:
    """Minimal ext4: block=4096, inodes/group=16, extents, dx root dir."""
    bs = 4096
    total_blocks = 64
    img = bytearray(total_blocks * bs)
    # superblock at byte 1024
    sb = 1024
    struct.pack_into("<I", img, sb + 0, 16)          # inodes_count
    struct.pack_into("<I", img, sb + 4, total_blocks)  # blocks_count_lo
    struct.pack_into("<I", img, sb + 24, 2)          # log block size (4096)
    struct.pack_into("<I", img, sb + 32, 32768)      # blocks_per_group
    struct.pack_into("<I", img, sb + 40, 16)         # inodes_per_group
    struct.pack_into("<H", img, sb + 56, 0xEF53)     # s_magic
    struct.pack_into("<I", img, sb + 76, 1)          # rev_level dynamic
    struct.pack_into("<H", img, sb + 88, 128)       # s_inode_size
    struct.pack_into("<I", img, sb + 96, 0x40)       # s_feature_incompat: EXTENTS
    # group descriptor (block 1): bb=2, ib=3, itable=4
    struct.pack_into("<III", img, bs, 2, 3, 4)
    itable = 4 * bs

    def inode(ino, mode, size, flags, blocks512, iblock60):
        off = itable + (ino - 1) * 128
        struct.pack_into("<HHI", img, off, mode, 0, size)
        struct.pack_into("<H", img, off + 26, 1)     # links
        struct.pack_into("<I", img, off + 28, blocks512)
        struct.pack_into("<I", img, off + 32, flags)
        img[off + 40:off + 100] = iblock60

    def extent_iblock(phys, length=1):
        ib = bytearray(60)
        struct.pack_into("<HHHHI", ib, 0, 0xF30A, 1, 4, 0, 0)
        struct.pack_into("<IHHI", ib, 12, 0, length, 0, phys)  # ee_block, ee_len, ee_start_hi, ee_start_lo
        return bytes(ib)

    # dx root block at phys 10 (kernel/e2fsck layout): '.'(12) +
    # '..'(rec_len=bs-12) + dx_root_info@24 + dx_countlimit@32 +
    # dx_entry[1]@40 {hash=0, block=1}; leaf dirents in logical block 1.
    root = bytearray(bs)
    struct.pack_into("<IHBB", root, 0, 2, 12, 1, 2)
    root[8:9] = b"."
    struct.pack_into("<IHBB", root, 12, 2, bs - 12, 2, 2)
    root[20:22] = b".."
    root[29] = 8  # dx_root_info.info_length
    struct.pack_into("<II", root, 32, (bs - 32) // 8, 2)  # countlimit {limit, count}
    struct.pack_into("<II", root, 40, 0, 1)  # dx_entry[1]: hash 0 -> leaf block 1
    img[10 * bs:11 * bs] = root
    # leaf block (logical 1) at phys 11
    img[11 * bs:12 * bs] = _dir_block(
        [(b"hello.txt", 3, 1), (b"sub", 4, 2), (b"link", 5, 7)])
    inode(2, 0o40755, 2 * bs, 0x80000 | 0x1000, 16, extent_iblock(10, 2))
    # hello.txt data at phys 12
    img[12 * bs:12 * bs + 10] = b"cm1406-ok\n"
    inode(3, 0o100644, 10, 0x80000, 8, extent_iblock(12))
    # sub dir at phys 13 (linear)
    img[13 * bs:14 * bs] = _dir_block([(b".", 4, 2), (b"..", 2, 2), (b"inner", 6, 1)])
    inode(4, 0o40755, bs, 0x80000, 8, extent_iblock(13))
    # fast symlink inode 5
    ib = bytearray(60)
    ib[:9] = b"hello.txt"
    inode(5, 0o120777, 9, 0, 0, bytes(ib))
    # sub/inner data at phys 14
    img[14 * bs:14 * bs + 3] = b"abc"
    inode(6, 0o100644, 3, 0x80000, 8, extent_iblock(14))
    path.write_bytes(bytes(img))


class TestExt4ReaderHandmade(unittest.TestCase):
    def test_extents_and_dx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "hand4.img"
            build_handmade_ext4(img)
            with open(img, "rb") as f:
                fs = extfs.ExtFSReader(f)
                self.assertEqual(fs.read_bytes("/hello.txt"), b"cm1406-ok\n")
                self.assertEqual(fs.readlink("/link"), "hello.txt")
                self.assertEqual(fs.read_bytes("/sub/inner"), b"abc")
                names = {n for n, _i, _t in fs.listdir("/")}
                self.assertEqual(names, {"hello.txt", "sub", "link"})


class TestTextsDrift(unittest.TestCase):
    def test_texts_match_builder_heredocs(self) -> None:
        src = (INST / "build-usb-on-device.sh").read_text(encoding="utf-8")

        def extract(marker: str) -> str:
            m = re.search(r"<<'%s'\n(.*?)\n%s$" % (marker, marker), src, re.S | re.M)
            self.assertIsNotNone(m, marker)
            return m.group(1) + "\n"

        self.assertEqual(_texts.INIT, extract("CM1406_INIT_EOF"))
        self.assertEqual(_texts.INSTALLER_SH, extract("CM1406_INSTALLER_UI_EOF"))
        self.assertEqual(_texts.INSTALL_LINUX, extract("CM1406_INSTALL_LINUX_EOF"))


class TestInstallLinuxStaging(unittest.TestCase):
    """The vt2 install-linux script and its verified system tarball."""

    def _staging(self, tmp: str, busybox_mode: bool):
        staging = Path(tmp) / "rootfs"
        (staging / "bin").mkdir(parents=True)
        if busybox_mode:
            (staging / "bin" / "busybox").write_bytes(b"\x7fELF-fake-busybox")
            return staging, build_img.build_staging(staging, {}, None, True)
        (staging / "bin" / "dash").write_bytes(b"\x7fELF-fake-dash")
        (staging / "bin" / "cp").write_bytes(b"\x7fELF-fake-cp")
        modes = {"bin/dash": 0o755, "bin/cp": 0o755}
        return staging, build_img.build_staging(
            staging, {"bin/sh": "dash"}, modes, False)

    def _tar_members(self, staging: Path):
        tar_path = staging / "usr/local/share/cm1406/system.tar.gz"
        self.assertTrue(tar_path.is_file())
        sha_file = staging / "usr/local/share/cm1406/system.tar.gz.sha256"
        digest = hashlib.sha256(tar_path.read_bytes()).hexdigest()
        self.assertEqual(sha_file.read_text().split()[0], digest)
        with tarfile.open(tar_path, "r:gz") as tf:
            return {m.name: m for m in tf.getmembers()}

    def test_script_marker_and_tarball_busybox_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            staging, plan = self._staging(tmp, busybox_mode=True)
            script = (staging / "usr/local/bin/install-linux.sh").read_text()
            self.assertEqual(script, _texts.INSTALL_LINUX)
            self.assertTrue((staging / "etc/cm1406-installer").is_file())
            members = self._tar_members(staging)
            self.assertIn("sbin/init", members)
            self.assertIn("usr/local/bin/install-linux.sh", members)
            self.assertIn("etc/cm1406-installer", members)
            self.assertEqual(members["bin/busybox"].mode, 0o755)
            self.assertTrue(members["bin/cp"].issym())
            self.assertEqual(members["bin/cp"].linkname, "busybox")
            self.assertEqual(plan["symlinks"]["bin/cp"], "busybox")

    def test_tarball_userland_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            staging, plan = self._staging(tmp, busybox_mode=False)
            members = self._tar_members(staging)
            self.assertIn("bin/dash", members)
            self.assertEqual(members["bin/dash"].mode, 0o755)
            self.assertTrue(members["bin/sh"].issym())
            self.assertEqual(members["bin/sh"].linkname, "dash")
            self.assertNotIn("bin/busybox", plan["symlinks"])

    def test_script_static_guards(self) -> None:
        text = _texts.INSTALL_LINUX
        for needle in ("cm1406-installer", "cm1406-installed", "INSTALLER",
                       "/proc/cmdline", "/proc/mounts", "google,tarkin",
                       "cm1406.installer=j1", "system.tar.gz", "sha256sum -c",
                       "gzip -t", "cgpt", "pivot_root", "mkfs.ext4",
                       "/sys/class/block/"):
            self.assertIn(needle, text)
        for banned in ("of=/dev/", "mmcblk0", "dev_boot_signed_only",
                       "curl", "flashrom"):
            self.assertNotIn(banned, text)
        # sha256 verification must precede any unpacking
        self.assertLess(text.index("sha256sum -c"), text.index("tar xf -"))

    def test_script_posix_sh_syntax(self) -> None:
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh available")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "install-linux.sh"
            script.write_text(_texts.INSTALL_LINUX)
            proc = subprocess.run([sh, "-n", str(script)], capture_output=True,
                                  text=True, timeout=60, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)

class TestBuildImgCli(unittest.TestCase):
    def run_builder(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(WIN / "build_img.py"), *args],
                              capture_output=True, text=True, timeout=60, check=False)

    def test_out_must_be_regular_file(self) -> None:
        proc = self.run_builder("--out", "/dev/null")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("fichier regulier", proc.stdout + proc.stderr)

    def test_out_existing_refused_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cm1406-shell.img"
            out.write_bytes(b"x")
            proc = self.run_builder("--out", str(out))
            self.assertEqual(proc.returncode, 2)
            self.assertIn("existe deja", proc.stdout + proc.stderr)

    def test_fallback_entry_is_official_https(self) -> None:
        self.assertTrue(build_img.FALLBACK_ENTRY["url"].startswith(
            "https://dl.google.com/dl/edgedl/chromeos/recovery/"))
        self.assertTrue(build_img.FALLBACK_ENTRY["md5"])


class TestFallbackDocs(unittest.TestCase):
    def test_bat_and_readme_exist(self) -> None:
        self.assertTrue((WIN / "build.bat").exists())
        readme = (WIN / "README.md").read_text(encoding="utf-8")
        self.assertIn("build.bat", readme)
        self.assertIn("cm1406-shell.img", readme)


class TestEndToEndSynthetic(unittest.TestCase):
    """Fake recovery .bin -> repack -> extract -> assemble -> verify .img."""

    def test_full_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            kb_stock, priv_stock = make_keypair()
            kb_dev, priv_dev = make_keypair()
            keys_dir = tmp / "devkeys"
            keys_dir.mkdir()
            (keys_dir / "kernel.keyblock").write_bytes(kb_dev)
            (keys_dir / "kernel_data_key.vbprivk").write_bytes(priv_dev)
            stock_blob = sign_offdevice.pack_blob(
                fake_fit(), kb_stock, priv_stock,
                config=b"root=PARTUUID=OLD", version=3)
            # --- fake ChromeOS rootfs (ROOT-A content) via our ext2 writer
            root_staging = tmp / "chrome_root"
            (root_staging / "bin").mkdir(parents=True)
            (root_staging / "lib" / "modules" / "6.6.0-test").mkdir(parents=True)
            (root_staging / "lib" / "firmware" / "mt7925").mkdir(parents=True)
            (root_staging / "bin" / "busybox.real").write_bytes(b"BUSYBOXBYTES" * 50)
            (root_staging / "bin" / "cgpt").write_bytes(b"FAKECGPT" * 10)
            (root_staging / "bin" / "mkfs.ext4").write_bytes(b"FAKEMKFS" * 10)
            (root_staging / "lib" / "modules" / "6.6.0-test" / "modules.dep").write_bytes(b"ko: dep\n")
            (root_staging / "lib" / "modules" / "6.6.0-test" / "x.ko").write_bytes(b"\x7fELFko")
            for i in range(12):
                (root_staging / "lib" / "modules" / "6.6.0-test" / f"m{i}.ko").write_bytes(b"\x7fELFko")
            (root_staging / "lib" / "firmware" / "mt7925" / "fw.bin").write_bytes(b"FIRMWARE")
            root_img = tmp / "root_a.img"
            extfs.Ext2Writer(
                root_staging, root_img,
                symlinks_extra={"bin/busybox": "busybox.real",
                                "lib/modules/6.6.0-test/build": "/usr/src/k"},
                mode_overrides={"bin/busybox.real": 0o755}).build()
            root_bytes = root_img.read_bytes()
            root_sectors = (len(root_bytes) + 511) // 512
            # --- assemble a fake recovery.bin (GPT: KERN-A + ROOT-A)
            total = gpt.ROOT_BEGIN + root_sectors + gpt.TAIL_RESERVE
            rec = tmp / "recovery.bin"
            disk_guid = uuid_bytes = None
            import uuid as _uuid
            import zlib as _zlib
            disk_guid = _uuid.UUID(int=0xC1406000000000000000000000000099)
            entries = bytearray(gpt.ENTRIES_COUNT * gpt.ENTRY_SIZE)
            entries[0:gpt.ENTRY_SIZE] = gpt._entry_bytes(
                gpt.TYPE_CHROMEOS_KERNEL,
                _uuid.UUID(int=0xC1406000000000000000000000000002),
                gpt.KERNEL_BEGIN, gpt.KERNEL_SIZE, gpt.KERNEL_ATTRS, "KERN-A")
            entries[gpt.ENTRY_SIZE:2 * gpt.ENTRY_SIZE] = gpt._entry_bytes(
                gpt.TYPE_CHROMEOS_ROOTFS,
                _uuid.UUID(int=0xC1406000000000000000000000000003),
                gpt.ROOT_BEGIN, root_sectors, 0, "ROOT-A")
            crc = _zlib.crc32(bytes(entries)) & 0xFFFFFFFF
            last_usable = total - 1 - (gpt.ENTRY_ARRAY_SECTORS + 1)
            backup_lba = total - 1 - gpt.ENTRY_ARRAY_SECTORS
            with open(rec, "w+b") as f:
                f.truncate(total * gpt.SECTOR)
                f.seek(0)
                f.write(gpt._pmbr_bytes(total, disk_guid))
                f.seek(gpt.SECTOR)
                f.write(gpt._header_bytes(1, total - 1, disk_guid, crc,
                                          gpt.FIRST_USABLE, last_usable, 2))
                f.seek(2 * gpt.SECTOR)
                f.write(bytes(entries))
                f.seek(backup_lba * gpt.SECTOR)
                f.write(bytes(entries))
                f.seek((total - 1) * gpt.SECTOR)
                f.write(gpt._header_bytes(total - 1, 1, disk_guid, crc,
                                          gpt.FIRST_USABLE, last_usable, backup_lba))
                f.seek(gpt.KERNEL_BEGIN * gpt.SECTOR)
                f.write(stock_blob)
                f.seek(gpt.ROOT_BEGIN * gpt.SECTOR)
                f.write(root_bytes)
            # --- pipeline pieces
            new_blob = build_img.find_stock_kernel(rec, keys_dir)
            info = vboot.parse_and_verify(new_blob)
            body = new_blob[info["body_offset"]:info["body_offset"] + info["body_size"]]
            self.assertIn(b"PARTNROFF=1", body)
            staging = tmp / "staging"
            staging.mkdir()
            extracted = build_img.extract_rootfs(rec, staging)
            self.assertEqual(extracted["kver"], "6.6.0-test")
            self.assertEqual((staging / "bin" / "busybox").read_bytes(),
                             b"BUSYBOXBYTES" * 50)
            self.assertEqual(extracted["symlinks"].get("lib/modules/6.6.0-test/build"),
                             "/usr/src/k")
            plan = build_img.build_staging(staging, extracted["symlinks"])
            out_img = tmp / "cm1406-shell.img"
            build_img.assemble(staging, plan, tmp / "work", out_img, new_blob)
            with open(out_img, "rb") as f:
                parts = gpt.read_partitions(f)
                kern = [p for p in parts if p["name"] == "KERN-A"][0]
                f.seek(kern["first_lba"] * gpt.SECTOR)
                vboot.parse_and_verify(f.read(64 * 1024 * 1024))
                root_part = [p for p in parts if p["name"] == "INSTALLER"][0]
                fs = extfs.ExtFSReader(f, base=root_part["first_lba"] * gpt.SECTOR)
                self.assertTrue(fs.read_bytes("/sbin/init").startswith(b"#!/bin/sh"))
                self.assertEqual(fs.readlink("/bin/sh"), "busybox")
                self.assertEqual(
                    fs.read_bytes("/lib/modules/6.6.0-test/x.ko"), b"\x7fELFko")
                self.assertEqual(
                    fs.read_bytes("/lib/firmware/mt7925/fw.bin"), b"FIRMWARE")


def build_merged_usr_ext4(path: Path) -> None:
    """Minimal ext4 with merged-/usr layout: /bin -> usr/bin symlink."""
    bs = 4096
    total_blocks = 64
    img = bytearray(total_blocks * bs)
    sb = 1024
    struct.pack_into("<I", img, sb + 0, 16)
    struct.pack_into("<I", img, sb + 4, total_blocks)
    struct.pack_into("<I", img, sb + 24, 2)
    struct.pack_into("<I", img, sb + 32, 32768)
    struct.pack_into("<I", img, sb + 40, 16)
    struct.pack_into("<H", img, sb + 56, 0xEF53)
    struct.pack_into("<I", img, sb + 76, 1)
    struct.pack_into("<H", img, sb + 88, 128)
    struct.pack_into("<I", img, sb + 96, 0x40)
    struct.pack_into("<III", img, bs, 2, 3, 4)
    itable = 4 * bs

    def inode(ino, mode, size, flags, blocks512, iblock60):
        off = itable + (ino - 1) * 128
        struct.pack_into("<HHI", img, off, mode, 0, size)
        struct.pack_into("<H", img, off + 26, 1)
        struct.pack_into("<I", img, off + 28, blocks512)
        struct.pack_into("<I", img, off + 32, flags)
        img[off + 40:off + 100] = iblock60

    def extent_iblock(phys):
        ib = bytearray(60)
        struct.pack_into("<HHHHI", ib, 0, 0xF30A, 1, 4, 0, 0)
        struct.pack_into("<IHHI", ib, 12, 0, 1, 0, phys)
        return bytes(ib)

    img[10 * bs:11 * bs] = _dir_block(
        [(b".", 2, 2), (b"..", 2, 2), (b"usr", 7, 2), (b"bin", 10, 7)])
    inode(2, 0o40755, bs, 0x80000, 8, extent_iblock(10))
    img[11 * bs:12 * bs] = _dir_block(
        [(b".", 7, 2), (b"..", 2, 2), (b"bin", 8, 2)])
    inode(7, 0o40755, bs, 0x80000, 8, extent_iblock(11))
    img[12 * bs:13 * bs] = _dir_block(
        [(b".", 8, 2), (b"..", 7, 2), (b"busybox", 9, 1)])
    inode(8, 0o40755, bs, 0x80000, 8, extent_iblock(12))
    img[13 * bs:13 * bs + 8] = b"BUSYBOX!"
    inode(9, 0o100755, 8, 0x80000, 8, extent_iblock(13))
    ib = bytearray(60)
    ib[:7] = b"usr/bin"
    inode(10, 0o120777, 7, 0, 0, bytes(ib))
    path.write_bytes(bytes(img))


class TestShiftedSuperblock(unittest.TestCase):
    def test_probe_finds_padded_filesystem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "plain.img"
            build_handmade_ext4(plain)
            data = plain.read_bytes()
            for pad in (4096, 8192, 1048576):
                shifted = Path(tmp) / f"shifted{pad}.img"
                shifted.write_bytes(b"\x00" * pad + data)
                with open(shifted, "rb") as f:
                    fs = extfs.ExtFSReader(f, base=0)
                    self.assertEqual(fs.read_bytes("/hello.txt"), b"cm1406-ok\n")


class TestElfParser(unittest.TestCase):
    def test_interp_and_needed(self) -> None:
        # Minimal ELF64-LE: header + PT_LOAD(whole file) + PT_INTERP +
        # PT_DYNAMIC(DT_STRTAB, 2x DT_NEEDED, DT_NULL).
        interp = b"/lib/ld-linux-aarch64.so.1\0"
        strtab = b"\0libc.so.6\0libmount.so.1\0"
        phnum = 3
        phoff = 64
        phsize = phnum * 56
        interp_off = phoff + phsize
        dyn_off = interp_off + len(interp)
        dyn_off = (dyn_off + 7) & ~7
        strtab_off = dyn_off + 4 * 16
        total = strtab_off + len(strtab)
        img = bytearray(total)
        img[0:4] = b"\x7fELF"
        img[4] = 2  # 64-bit
        img[5] = 1  # little-endian
        struct.pack_into("<HHI", img, 16, 2, 0xB7, 1)  # ET_EXEC, aarch64, v1
        struct.pack_into("<QQQ", img, 24, 0, phoff, 0)
        struct.pack_into("<IHHHHHH", img, 48, 0, 64, 56, phnum, 64, 0, 0)
        base = 0x400000

        def phdr(i, p_type, p_offset, p_filesz):
            struct.pack_into("<IIQQQQQQ", img, phoff + i * 56,
                             p_type, 5, p_offset, base + p_offset,
                             base + p_offset, p_filesz, p_filesz, 0x1000)
        phdr(0, 1, 0, total)                    # PT_LOAD
        phdr(1, 3, interp_off, len(interp))     # PT_INTERP
        phdr(2, 2, dyn_off, 4 * 16)             # PT_DYNAMIC
        img[interp_off:interp_off + len(interp)] = interp
        struct.pack_into("<qQ", img, dyn_off + 0 * 16, 3, base + strtab_off)
        struct.pack_into("<qQ", img, dyn_off + 1 * 16, 1, 1)   # libc.so.6
        struct.pack_into("<qQ", img, dyn_off + 2 * 16, 1, 11)  # libmount.so.1
        struct.pack_into("<qQ", img, dyn_off + 3 * 16, 0, 0)
        img[strtab_off:strtab_off + len(strtab)] = strtab
        interp_out, needed = build_img._elf_interp_and_needed(bytes(img))
        self.assertEqual(interp_out, "/lib/ld-linux-aarch64.so.1")
        self.assertEqual(needed, ["libc.so.6", "libmount.so.1"])
        self.assertEqual(build_img._elf_interp_and_needed(b"pas un ELF"),
                         (None, []))


class TestMergedUsrLookup(unittest.TestCase):
    def test_symlink_intermediate_components(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "merged.img"
            build_merged_usr_ext4(img)
            with open(img, "rb") as f:
                fs = extfs.ExtFSReader(f)
                self.assertEqual(fs.read_bytes("/bin/busybox"), b"BUSYBOX!")
                mode, _sz = fs.stat("/bin/busybox")
                self.assertEqual(mode & extfs.S_IFMT, extfs.S_IFREG)
                self.assertEqual([n for n, _i, _t in fs.listdir("/bin")],
                                 ["busybox"])
                self.assertEqual(fs.readlink("/bin"), "usr/bin")


if __name__ == "__main__":
    unittest.main()
