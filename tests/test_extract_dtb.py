"""Tests for tools/device-tree/extract_dtb.py — no real image needed."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools" / "device-tree"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import extract_dtb  # noqa: E402
import fdtbuilder  # noqa: E402


def make_image() -> tuple[bytes, int, int]:
    """A fake 'recovery image' with two DTBs surrounded by noise."""
    dtb_a = fdtbuilder.build(fdtbuilder.tarkin_like_tree())
    dtb_b = fdtbuilder.build(fdtbuilder.gicv2_tree())
    noise = bytes(range(256)) * 4
    image = bytearray()
    image += noise
    offset_a = len(image)
    image += dtb_a
    image += b"\xaa" * 300
    offset_b = len(image)
    image += dtb_b
    image += noise
    return bytes(image), offset_a, offset_b


class FindTests(unittest.TestCase):
    def setUp(self) -> None:
        self.image, self.offset_a, self.offset_b = make_image()

    def test_finds_both_blobs(self) -> None:
        found = extract_dtb.find_candidates(self.image)
        self.assertEqual(len(found), 2)
        self.assertEqual(found[0][0], self.offset_a)
        self.assertEqual(found[1][0], self.offset_b)

    def test_reports_model_and_compatible(self) -> None:
        size = extract_dtb._plausible(self.image, self.offset_a)
        self.assertIsNotNone(size)
        info = extract_dtb.describe(self.image[self.offset_a : self.offset_a + size])
        self.assertIn("fixture", info["model"])
        self.assertTrue(info["compatible"])
        self.assertNotIn("error", info)

    def test_ignores_truncated_blob(self) -> None:
        truncated = self.image[: self.offset_b - 40]
        found = extract_dtb.find_candidates(truncated)
        self.assertEqual([off for off, _ in found], [self.offset_a])

    def test_respects_min_size(self) -> None:
        found = extract_dtb.find_candidates(self.image, min_size=1_000_000)
        self.assertEqual(found, [])

    def test_respects_limit(self) -> None:
        found = extract_dtb.find_candidates(self.image, limit=1)
        self.assertEqual(len(found), 1)

    def test_no_magic_at_all(self) -> None:
        self.assertEqual(extract_dtb.find_candidates(b"\x00" * 4096), [])


class ExtractTests(unittest.TestCase):
    def test_writes_files(self) -> None:
        image, offset_a, _ = make_image()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bin"
            src.write_bytes(image)
            out = Path(tmp) / "dtb"
            results = extract_dtb.extract(src, out, min_size=128, limit=8)
            self.assertEqual(len(results), 2)
            for entry in results:
                self.assertTrue(Path(entry["file"]).is_file())
            self.assertTrue((out / f"dtb-{offset_a:08x}.dtb").is_file())

    def test_without_out_dir_writes_nothing(self) -> None:
        image, _, _ = make_image()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bin"
            src.write_bytes(image)
            results = extract_dtb.extract(src, None, min_size=128, limit=8)
            self.assertEqual(len(results), 2)
            self.assertNotIn("file", results[0])


class CliTests(unittest.TestCase):
    def test_cli_json_and_exit_code(self) -> None:
        image, _, _ = make_image()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bin"
            src.write_bytes(image)
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "extract_dtb.py"), str(src)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = json.loads(proc.stdout)
        self.assertEqual(len(parsed), 2)

    def test_cli_no_dtb_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bin"
            src.write_bytes(b"\x00" * 2048)
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "extract_dtb.py"), str(src)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("no device tree found", proc.stderr)

    def test_cli_refuses_dev_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "image.bin"
            src.write_bytes(b"\x00" * 64)
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "extract_dtb.py"), str(src), "--out", "/dev/null"],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
