"""Tests for tools/handoff/macho.py using synthetic images only."""

from __future__ import annotations

import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "handoff"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import macho  # noqa: E402
import machobuilder as mb  # noqa: E402


class HeaderTests(unittest.TestCase):
    def test_rejects_non_macho(self) -> None:
        with self.assertRaises(macho.MachOError):
            macho.parse(b"\x7fELF" + b"\x00" * 60)

    def test_rejects_truncated(self) -> None:
        with self.assertRaises(macho.MachOError):
            macho.parse(b"\xcf\xfa\xed\xfe" + b"\x00" * 8)

    def test_rejects_absurd_ncmds(self) -> None:
        blob = struct.pack("<IiiIIIII", mb.MH_MAGIC_64, mb.CPU_TYPE_ARM64, 0, 2, 99_999, 0, 0, 0)
        with self.assertRaises(macho.MachOError):
            macho.parse(blob)

    def test_rejects_bad_cmdsize(self) -> None:
        cmd = struct.pack("<II", mb.LC_UUID, 6)  # not a multiple of 8
        blob = mb.image([cmd])
        with self.assertRaises(macho.MachOError):
            macho.parse(blob)


class ArchTests(unittest.TestCase):
    def test_arm64_detected(self) -> None:
        result = macho.parse(mb.simple_executable())
        self.assertEqual(result["format"], "thin")
        self.assertEqual(result["image"]["arch"], "arm64")
        self.assertTrue(result["image"]["is_arm64"])

    def test_arm64e_subtype(self) -> None:
        img = mb.image([mb.segment64("__TEXT", 0x1000, 0x1000, 0, 0x100)],
                       cpusubtype=mb.CPU_SUBTYPE_ARM64E, payload=b"\x00" * 0x100)
        self.assertEqual(macho.parse(img)["image"]["arch"], "arm64e")

    def test_x86_64_is_reported_as_such(self) -> None:
        img = mb.image([mb.segment64("__TEXT", 0x1000, 0x1000, 0, 0x100)],
                       cputype=mb.CPU_TYPE_X86_64, payload=b"\x00" * 0x100)
        result = macho.parse(img)["image"]
        self.assertEqual(result["arch"], "x86_64")
        self.assertFalse(result["is_arm64"])


class LoadCommandTests(unittest.TestCase):
    def test_segments_and_entry(self) -> None:
        image = macho.parse(mb.simple_executable())["image"]
        names = [seg["name"] for seg in image["segments"]]
        self.assertEqual(names, ["__TEXT", "__DATA"])
        self.assertEqual(image["entry"], "0x100001234")
        self.assertTrue(image["code_signature"])

    def test_uuid_is_formatted(self) -> None:
        image = macho.parse(mb.simple_executable())["image"]
        self.assertEqual(image["uuid"], "00010203-0405-0607-0809-0a0b0c0d0e0f")

    def test_lc_main_entry(self) -> None:
        img = mb.image([mb.segment64("__TEXT", 0, 0x1000, 0, 0x100), mb.main_command(0x80)],
                       payload=b"\x00" * 0x100)
        self.assertEqual(macho.parse(img)["image"]["entry"], "0x80")

    def test_segment_past_eof_rejected(self) -> None:
        img = mb.image([mb.segment64("__TEXT", 0x1000, 0x1000, 0x2000, 0x4000)])
        with self.assertRaises(macho.MachOError):
            macho.parse(img)


class FilesetTests(unittest.TestCase):
    def test_kernelcache_fileset_entries(self) -> None:
        result = macho.parse(mb.fileset_with_kexts())
        entries = result["image"]["fileset"]
        self.assertEqual([e["id"] for e in entries],
                         ["com.apple.kpi.bsd", "com.apple.driver.Fixture"])
        self.assertEqual(entries[0]["arch"], "arm64")
        self.assertEqual(entries[0]["segments"], 1)

    def test_fileset_entry_id_beyond_command_is_rejected(self) -> None:
        bad = struct.pack("<IIQQII", mb.LC_FILESET_ENTRY, 32, 0x2000, 0x1000, 4096, 0)
        img = mb.image([bad])
        with self.assertRaises(macho.MachOError):
            macho.parse(img)


class FatTests(unittest.TestCase):
    def test_two_slices(self) -> None:
        arm = mb.simple_executable()
        x86 = mb.image([mb.segment64("__TEXT", 0x1000, 0x1000, 0, 0x100)],
                       cputype=mb.CPU_TYPE_X86_64, payload=b"\x00" * 0x100)
        blob = mb.fat([(mb.CPU_TYPE_ARM64, 0, arm), (mb.CPU_TYPE_X86_64, 3, x86)])
        result = macho.parse(blob)
        self.assertEqual(result["format"], "fat")
        self.assertEqual([s["arch"] for s in result["slices"]], ["arm64", "x86_64"])

    def test_slice_past_eof_rejected(self) -> None:
        arm = mb.simple_executable()
        blob = bytearray(mb.fat([(mb.CPU_TYPE_ARM64, 0, arm)]))
        struct.pack_into(">I", blob, 8 + 12, 0xFFFF)  # size field
        with self.assertRaises(macho.MachOError):
            macho.parse(bytes(blob))


class CliTests(unittest.TestCase):
    def test_cli_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kernel.bin"
            path.write_bytes(mb.simple_executable())
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "handoff" / "macho.py"), str(path)],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("arch      : arm64", proc.stdout)
        self.assertIn("__TEXT", proc.stdout)

    def test_cli_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kernel.bin"
            path.write_bytes(mb.fileset_with_kexts())
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "handoff" / "macho.py"), str(path), "--json"],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(len(data["image"]["fileset"]), 2)

    def test_cli_error_on_garbage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.bin"
            path.write_bytes(b"not a mach-o at all")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "handoff" / "macho.py"), str(path)],
                capture_output=True, text=True, check=False,
            )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("error:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
