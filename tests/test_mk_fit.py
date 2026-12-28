"""Unit tests for tools/installer/mk_fit.py (FIT builder for stage0).

The FIT blobs built here are re-parsed with tools/device-tree/fdt.py (the
project's independent FDT reader), never with the builder's own code, and
the embedded payload / DTB / SHA-256 hashes are compared byte for byte.

These tests prove the *structure* of the FIT. They do not prove that
depthcharge accepts a non-Linux kernel entry -- that question is still
open (docs/BOOT_PROCESS.md S4) and can only be settled on the target.
"""

from __future__ import annotations

import hashlib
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

import mk_fit  # noqa: E402
import fdt  # noqa: E402
import fdtbuilder  # noqa: E402


def synthetic_dtb() -> bytes:
    return fdtbuilder.build(fdtbuilder.tarkin_like_tree())


PAYLOAD = b"STAGE0-TEST-PAYLOAD" + bytes(range(256)) * 4


class FitStructureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dtb = synthetic_dtb()
        self.blob = mk_fit.make_fit(PAYLOAD, self.dtb, 0x40080000)
        self.root = fdt.parse(self.blob)

    def test_root_properties(self) -> None:
        self.assertEqual(self.root.u32("#address-cells"), [1])
        self.assertEqual(self.root.u32("#size-cells"), [1])
        self.assertIn("MEDIATEK MAC", self.root.string("description"))

    def test_kernel_image_node(self) -> None:
        node = fdt.find_path(self.root, "/images/kernel@1")
        self.assertIsNotNone(node)
        self.assertEqual(node.get("data").value, PAYLOAD)
        self.assertEqual(node.string("type"), "kernel")
        self.assertEqual(node.string("arch"), "arm64")
        self.assertEqual(node.string("os"), "linux")
        self.assertEqual(node.string("compression"), "none")
        self.assertEqual(node.u32("load"), [0x40080000])
        self.assertEqual(node.u32("entry"), [0x40080000])
        self.assertEqual(node.u32("phandle"), [1])

    def test_kernel_hash_matches_payload(self) -> None:
        node = fdt.find_path(self.root, "/images/kernel@1/hash@1")
        self.assertIsNotNone(node)
        self.assertEqual(node.string("algo"), "sha256")
        self.assertEqual(node.get("value").value,
                         hashlib.sha256(PAYLOAD).digest())

    def test_fdt_image_node(self) -> None:
        node = fdt.find_path(self.root, "/images/fdt@1")
        self.assertIsNotNone(node)
        self.assertEqual(node.get("data").value, self.dtb)
        self.assertEqual(node.string("type"), "flat_dt")
        self.assertEqual(node.string("arch"), "arm64")
        self.assertEqual(node.u32("phandle"), [2])
        h = fdt.find_path(self.root, "/images/fdt@1/hash@1")
        self.assertEqual(h.get("value").value,
                         hashlib.sha256(self.dtb).digest())

    def test_configuration_references(self) -> None:
        configs = fdt.find_path(self.root, "/configurations")
        self.assertEqual(configs.string("default"), "config@1")
        cfg = fdt.find_path(self.root, "/configurations/config@1")
        self.assertIsNotNone(cfg)
        self.assertEqual(cfg.u32("kernel"), [1])   # == kernel@1 phandle
        self.assertEqual(cfg.u32("fdt"), [2])      # == fdt@1 phandle

    def test_custom_addresses(self) -> None:
        blob = mk_fit.make_fit(PAYLOAD, self.dtb, 0x40200000,
                               entry_addr=0x40200100)
        root = fdt.parse(blob)
        node = fdt.find_path(root, "/images/kernel@1")
        self.assertEqual(node.u32("load"), [0x40200000])
        self.assertEqual(node.u32("entry"), [0x40200100])

    def test_deterministic(self) -> None:
        again = mk_fit.make_fit(PAYLOAD, self.dtb, 0x40080000)
        self.assertEqual(again, self.blob)


class FitRefusalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.payload = self.dir / "payload.bin"
        self.payload.write_bytes(PAYLOAD)
        self.dtb_path = self.dir / "board.dtb"
        self.dtb_path.write_bytes(synthetic_dtb())

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_empty_payload_refused(self) -> None:
        with self.assertRaises(mk_fit.FitError):
            mk_fit.make_fit(b"", synthetic_dtb(), 0x40080000)

    def test_bad_dtb_magic_refused(self) -> None:
        with self.assertRaises(mk_fit.FitError):
            mk_fit.make_fit(PAYLOAD, b"NOT-A-DTB!", 0x40080000)

    def test_oversized_inputs_refused(self) -> None:
        with self.assertRaises(mk_fit.FitError):
            mk_fit.make_fit(b"\x00" * (64 * 1024 * 1024 + 1),
                            synthetic_dtb(), 0x40080000)

    def test_device_path_refused(self) -> None:
        with self.assertRaises(mk_fit.FitError):
            mk_fit.build_fit(Path("/dev/null"), self.payload, self.dtb_path)

    def test_overwrite_refused_without_force(self) -> None:
        out = self.dir / "x.itb"
        mk_fit.build_fit(out, self.payload, self.dtb_path)
        with self.assertRaises(mk_fit.FitError):
            mk_fit.build_fit(out, self.payload, self.dtb_path)
        mk_fit.build_fit(out, self.payload, self.dtb_path, force=True)

    def test_sidecar_sha256(self) -> None:
        out = self.dir / "s.itb"
        summary = mk_fit.build_fit(out, self.payload, self.dtb_path)
        stored = (self.dir / "s.itb.sha256").read_text(encoding="utf-8").split()[0]
        self.assertEqual(stored, summary["sha256"])
        self.assertEqual(stored, hashlib.sha256(out.read_bytes()).hexdigest())


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(INSTALLER / "mk_fit.py"), *args],
            capture_output=True, text=True, encoding="utf-8",
            cwd=str(ROOT), timeout=120,
        )

    def test_self_test(self) -> None:
        result = self.run_cli("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_build_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "p.bin").write_bytes(PAYLOAD)
            (d / "b.dtb").write_bytes(synthetic_dtb())
            out = d / "o.itb"
            result = self.run_cli(
                "--payload", str(d / "p.bin"), "--dtb", str(d / "b.dtb"),
                "--out", str(out), "--load-addr", "0x40080000")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("unsigned FIT", result.stdout)
            root = fdt.parse(out.read_bytes())
            node = fdt.find_path(root, "/images/kernel@1")
            self.assertEqual(node.u32("load"), [0x40080000])

    def test_missing_args_is_an_error(self) -> None:
        result = self.run_cli("--payload", "x.bin")
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
