"""Unit tests for tools/installer/mk_release_bundle.py (J1 boot-test kit).

The bundle is verified from the outside: checksums recomputed, the FIT
inside re-parsed with the project's FDT reader, the template image
decompressed and re-read with the GPT reader. Synthetic payloads only --
the real stage0.bin is a build artifact that is never committed.
"""

from __future__ import annotations

import hashlib
import lzma
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tools" / "installer"
DEVICE_TREE = ROOT / "tools" / "device-tree"
sys.path.insert(0, str(INSTALLER))
sys.path.insert(0, str(DEVICE_TREE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mk_release_bundle as bundle  # noqa: E402
import mk_usb_image  # noqa: E402
import fdt  # noqa: E402
import fdtbuilder  # noqa: E402

PAYLOAD = b"TEST-PAYLOAD-" + bytes(range(256)) * 2


class BundleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.payload = self.dir / "payload.bin"
        self.payload.write_bytes(PAYLOAD)
        self.out = self.dir / "bundle"
        self.summary = bundle.build_bundle(
            self.out, payload=self.payload, size_mib=80)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_exact_file_set(self) -> None:
        names = {p.name for p in self.out.iterdir()}
        self.assertEqual(
            names,
            {"usb-template.img.xz", "stage0.itb", "SHA256SUMS", "RELEASE_NOTES.md"},
        )

    def test_checksums_verify(self) -> None:
        for line in (self.out / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            stored, name = line.split()
            computed = hashlib.sha256((self.out / name).read_bytes()).hexdigest()
            self.assertEqual(stored, computed, name)

    def test_notes_are_honest(self) -> None:
        notes = (self.out / "RELEASE_NOTES.md").read_text(encoding="utf-8")
        self.assertIn("NON SIGNÉ", notes)
        self.assertIn("synthétique", notes)  # synthetic DTB was used
        self.assertIn(hashlib.sha256(PAYLOAD).hexdigest(), notes)
        self.assertIn("mmcblk0", notes)  # the never-touch warning is present

    def test_fit_payload_and_synthetic_dtb(self) -> None:
        root = fdt.parse((self.out / "stage0.itb").read_bytes())
        kernel = fdt.find_path(root, "/images/kernel@1")
        self.assertEqual(kernel.get("data").value, PAYLOAD)
        dtb_node = fdt.find_path(root, "/images/fdt@1")
        inner = fdt.parse(dtb_node.get("data").value)
        self.assertIn("SYNTHETIC", inner.string("model"))
        # Board compatible on purpose (depthcharge matching); tree stays synthetic.
        self.assertEqual(inner.string("compatible"), "google,tarkin")

    def test_template_image_layout_and_empty_kernel_partition(self) -> None:
        raw = lzma.decompress((self.out / "usb-template.img.xz").read_bytes())
        img = self.dir / "template.img"
        img.write_bytes(raw)
        layout = mk_usb_image.read_layout(img)
        labels = [p["label"] for p in layout["partitions"]]
        self.assertEqual(labels, ["KERN-A", "MACUSB"])
        off = mk_usb_image.KERNEL_BEGIN * mk_usb_image.SECTOR
        self.assertEqual(raw[off:off + 4096], b"\x00" * 4096)

    def test_provided_dtb_is_not_labelled_synthetic(self) -> None:
        real = self.dir / "real.dtb"
        real.write_bytes(fdtbuilder.build(fdtbuilder.tarkin_like_tree()))
        out2 = self.dir / "bundle2"
        summary = bundle.build_bundle(
            out2, payload=self.payload, dtb=real, size_mib=80)
        self.assertFalse(summary["synthetic_dtb"])
        notes = (out2 / "RELEASE_NOTES.md").read_text(encoding="utf-8")
        self.assertNotIn("**DTB synthétique**", notes)

    def test_no_payload_means_no_fit(self) -> None:
        out3 = self.dir / "bundle3"
        bundle.build_bundle(out3, size_mib=80)
        self.assertFalse((out3 / "stage0.itb").exists())
        self.assertTrue((out3 / "usb-template.img.xz").is_file())


class RefusalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_device_path_refused(self) -> None:
        with self.assertRaises(mk_usb_image.ImageError):
            bundle.build_bundle(Path("/dev/null"), size_mib=80)

    def test_nonempty_dir_refused_without_force(self) -> None:
        out = self.dir / "b"
        bundle.build_bundle(out, size_mib=80)
        with self.assertRaises(mk_usb_image.ImageError):
            bundle.build_bundle(out, size_mib=80)
        bundle.build_bundle(out, size_mib=80, force=True)  # must not raise


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(INSTALLER / "mk_release_bundle.py"), *args],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(ROOT), timeout=300,
        )

    def test_self_test(self) -> None:
        result = self.run_cli("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_build_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "p.bin").write_bytes(PAYLOAD)
            out = d / "kit"
            result = self.run_cli(
                "--out-dir", str(out), "--payload", str(d / "p.bin"),
                "--size-mib", "80")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((out / "stage0.itb").is_file())
            self.assertIn("nothing boots as-is", result.stdout)


if __name__ == "__main__":
    unittest.main()
