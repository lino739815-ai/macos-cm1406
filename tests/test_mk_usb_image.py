"""Unit tests for tools/installer/mk_usb_image.py (raw USB image builder).

The GPT structures are re-parsed here with struct/zlib, independently of the
builder's own read_layout(), so a bug in the writer cannot hide behind the
reader. All images are synthetic files in a temp directory: no device is
ever written (the builder refuses /dev/* by design), and no image produced
here is signed or bootable -- signing needs futility + the ChromeOS devkeys
on the target machine (see docs/INSTALLER_USB.md).
"""

from __future__ import annotations

import hashlib
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tools" / "installer"
sys.path.insert(0, str(INSTALLER))

import mk_usb_image as mk  # noqa: E402

SECTOR = 512
TOTAL_SECTORS = 80 * 2048  # 80 MiB test image


def parse_header(buf: bytes):
    fields = struct.unpack("<8sIIIIQQQQ16sQIII", buf[:92])
    keys = ("sig", "rev", "size", "crc", "res", "my_lba", "alt_lba",
            "first", "last", "disk_guid", "entries_lba", "n_entries",
            "entry_size", "entries_crc")
    return dict(zip(keys, fields))


def header_crc_ok(hdr92: bytes, stored_crc: int) -> bool:
    zeroed = hdr92[:16] + b"\x00\x00\x00\x00" + hdr92[20:92]
    return zlib.crc32(zeroed) & 0xFFFFFFFF == stored_crc


class BuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "test.img"
        self.payload = self.dir / "payload.bin"
        self.payload.write_bytes(b"FAKE-PAYLOAD" + bytes(range(256)) * 8)
        self.summary = mk.build_image(
            self.out, TOTAL_SECTORS, payload=self.payload)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def raw(self) -> bytes:
        return self.out.read_bytes()

    def test_file_size_and_sparseness(self) -> None:
        st = self.out.stat()
        self.assertEqual(st.st_size, TOTAL_SECTORS * SECTOR)
        # sparse: allocated blocks must be far below the apparent size
        self.assertLess(st.st_blocks * SECTOR, st.st_size // 4)

    def test_pmbr(self) -> None:
        pmbr = self.raw()[:SECTOR]
        self.assertEqual(pmbr[510:512], b"\x55\xaa")
        self.assertEqual(pmbr[450], 0xEE)  # protective type
        self.assertEqual(struct.unpack_from("<I", pmbr, 454)[0], 1)
        self.assertEqual(struct.unpack_from("<I", pmbr, 458)[0],
                         min(TOTAL_SECTORS - 1, 0xFFFFFFFF))

    def test_primary_header(self) -> None:
        hdr = parse_header(self.raw()[SECTOR:SECTOR + 92])
        self.assertEqual(hdr["sig"], b"EFI PART")
        self.assertEqual(hdr["my_lba"], 1)
        self.assertEqual(hdr["alt_lba"], TOTAL_SECTORS - 1)
        self.assertEqual(hdr["first"], 34)
        self.assertEqual(hdr["last"], TOTAL_SECTORS - 34)
        self.assertEqual(hdr["entries_lba"], 2)
        self.assertEqual(hdr["n_entries"], 128)
        self.assertEqual(hdr["entry_size"], 128)
        self.assertTrue(header_crc_ok(
            self.raw()[SECTOR:SECTOR + 92], hdr["crc"]))

    def test_backup_header(self) -> None:
        off = (TOTAL_SECTORS - 1) * SECTOR
        hdr = parse_header(self.raw()[off:off + 92])
        self.assertEqual(hdr["sig"], b"EFI PART")
        self.assertEqual(hdr["my_lba"], TOTAL_SECTORS - 1)
        self.assertEqual(hdr["alt_lba"], 1)
        self.assertEqual(hdr["entries_lba"], TOTAL_SECTORS - 33)
        self.assertTrue(header_crc_ok(self.raw()[off:off + 92], hdr["crc"]))

    def test_entries_crc_and_backup_entries_match(self) -> None:
        data = self.raw()
        primary = data[2 * SECTOR:2 * SECTOR + 128 * 128]
        backup_off = (TOTAL_SECTORS - 33) * SECTOR
        backup = data[backup_off:backup_off + 128 * 128]
        self.assertEqual(primary, backup)
        hdr = parse_header(data[SECTOR:SECTOR + 92])
        self.assertEqual(zlib.crc32(primary) & 0xFFFFFFFF, hdr["entries_crc"])

    def test_partition_entries(self) -> None:
        data = self.raw()
        entries = data[2 * SECTOR:2 * SECTOR + 128 * 128]

        def entry(i: int):
            e = entries[i * 128:(i + 1) * 128]
            t, u, begin, end, attrs = struct.unpack("<16s16sQQQ", e[:56])
            name = e[56:128].decode("utf-16-le").split("\x00")[0]
            return str(uuid.UUID(bytes_le=t)), begin, end, attrs, name

        ktype, kbegin, kend, kattrs, kname = entry(0)
        self.assertEqual(ktype, "fe3a2a5d-4f32-41a7-b725-accc3285a309")
        self.assertEqual(kname, "KERN-A")
        self.assertEqual((kbegin, kend), (8192, 8192 + 131072 - 1))
        self.assertEqual(kattrs, (15 << 48) | (1 << 52) | (1 << 56))

        rtype, rbegin, rend, rattrs, rname = entry(1)
        self.assertEqual(rtype, "ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")
        self.assertEqual(rname, "MACUSB")
        self.assertEqual(rbegin, 139264)
        self.assertEqual(rend, TOTAL_SECTORS - 2048 - 1)
        self.assertEqual(rattrs, 0)

        # every other entry is zeroed
        self.assertEqual(entries[2 * 128:], b"\x00" * (126 * 128))

    def test_payload_lands_in_kernel_partition(self) -> None:
        data = self.raw()
        off = 8192 * SECTOR
        self.assertEqual(data[off:off + self.payload.stat().st_size],
                         self.payload.read_bytes())
        # and nothing before it was touched
        self.assertEqual(data[34 * SECTOR:off], b"\x00" * (off - 34 * SECTOR))

    def test_sidecar_sha256(self) -> None:
        sidecar = (self.dir / "test.img.sha256").read_text(encoding="utf-8")
        stored = sidecar.split()[0]
        computed = hashlib.sha256(self.out.read_bytes()).hexdigest()
        self.assertEqual(stored, computed)
        self.assertEqual(stored, self.summary["sha256"])

    def test_read_layout_roundtrip(self) -> None:
        layout = mk.read_layout(self.out)
        labels = [p["label"] for p in layout["partitions"]]
        self.assertEqual(labels, ["KERN-A", "MACUSB"])


class RefusalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_device_path_refused(self) -> None:
        with self.assertRaises(mk.ImageError):
            mk.build_image(Path("/dev/null"), TOTAL_SECTORS)

    def test_overwrite_refused_without_force(self) -> None:
        out = self.dir / "x.img"
        mk.build_image(out, TOTAL_SECTORS)
        with self.assertRaises(mk.ImageError):
            mk.build_image(out, TOTAL_SECTORS)
        mk.build_image(out, TOTAL_SECTORS, force=True)  # must not raise

    def test_too_small_refused(self) -> None:
        with self.assertRaises(mk.ImageError):
            mk.build_image(self.dir / "tiny.img", 4096)

    def test_oversized_payload_refused(self) -> None:
        big = self.dir / "big.bin"
        with open(big, "wb") as f:
            f.truncate(mk.KERNEL_SIZE * mk.SECTOR + 1)
        with self.assertRaises(mk.ImageError):
            mk.build_image(self.dir / "y.img", TOTAL_SECTORS, payload=big)

    def test_rootfs_type_selection(self) -> None:
        out = self.dir / "r.img"
        mk.build_image(out, TOTAL_SECTORS, root_type=mk.TYPE_CHROMEOS_ROOTFS)
        parts = {p["label"]: p for p in mk.read_layout(out)["partitions"]}
        self.assertEqual(parts["MACUSB"]["type"],
                         "3cb8e202-3b7e-47dd-8a3c-7ff2a13cfcec")

    def test_corrupted_entries_detected(self) -> None:
        out = self.dir / "c.img"
        mk.build_image(out, TOTAL_SECTORS)
        data = bytearray(out.read_bytes())
        data[2 * SECTOR + 60] ^= 0xFF  # inside entry 0 name/type area
        out.write_bytes(bytes(data))
        with self.assertRaises(mk.ImageError):
            mk.read_layout(out)


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(INSTALLER / "mk_usb_image.py"), *args],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(ROOT), timeout=120,
        )

    def test_self_test(self) -> None:
        result = self.run_cli("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_build_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cli.img"
            result = self.run_cli("--out", str(out), "--size-mib", "80")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("WARNING: this image boots only if", result.stdout)
        self.assertIn("sign_offdevice.py", result.stdout)

    def test_missing_out_is_an_error(self) -> None:
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)

    def test_device_path_via_cli_is_an_error(self) -> None:
        result = self.run_cli("--out", "/dev/null", "--size-mib", "80")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("error", result.stderr)


if __name__ == "__main__":
    unittest.main()
