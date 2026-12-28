"""Unit tests for tools/installer/mk_rootfs_image.py.

The helper builds an ext4 image FILE from a staging rootfs directory (the
shell builder on the CM1406 dd's it onto partition 2). Refusals (device
paths, missing directory, overwrite without --force) are tested without
needing e2fsprogs; the actual image build is tested only when mkfs.ext4 is
available on the host (it is on the CM1406, not necessarily elsewhere).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "installer"))

import mk_rootfs_image as helper  # noqa: E402

MKFS = shutil.which("mkfs.ext4")


class TestRefusals(unittest.TestCase):
    def test_device_path_refused_even_with_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "root"
            src.mkdir()
            with self.assertRaises(helper.ImageError):
                helper.build_image(src, Path("/dev/null"), helper.MIN_BYTES,
                                   "TEST", force=True)

    def test_missing_source_dir_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(helper.ImageError):
                helper.build_image(Path(tmp) / "nope", Path(tmp) / "o.img",
                                   helper.MIN_BYTES, "TEST", force=True)

    def test_overwrite_refused_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "root"
            src.mkdir()
            out = Path(tmp) / "o.img"
            out.write_bytes(b"x")
            with self.assertRaises(helper.ImageError):
                helper.build_image(src, out, helper.MIN_BYTES, "TEST",
                                   force=False)

    def test_bad_sizes_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "root"
            src.mkdir()
            out = Path(tmp) / "o.img"
            with self.assertRaises(helper.ImageError):  # too small
                helper.build_image(src, out, 1024, "TEST", force=True)
            with self.assertRaises(helper.ImageError):  # not block-aligned
                helper.build_image(src, out, helper.MIN_BYTES + 512, "TEST",
                                   force=True)


@unittest.skipUnless(MKFS, "mkfs.ext4 not available on this host")
class TestBuildImage(unittest.TestCase):
    def test_builds_exact_size_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "root"
            (src / "usr" / "local" / "bin").mkdir(parents=True)
            (src / "hello.txt").write_text("cm1406\n", encoding="utf-8")
            (src / "usr" / "local" / "bin" / "installer.sh").write_text(
                "#!/bin/sh\n", encoding="utf-8")
            out = Path(tmp) / "p2.img"
            info = helper.build_image(src, out, helper.MIN_BYTES, "INSTALLER",
                                      force=True)
            self.assertEqual(out.stat().st_size, helper.MIN_BYTES)
            self.assertEqual(info["blocks"], helper.MIN_BYTES // helper.BLOCK)

    def test_self_test_cli(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "installer" / "mk_rootfs_image.py"),
             "--self-test"],
            capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("self-test: OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
