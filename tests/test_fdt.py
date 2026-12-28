"""Unit tests for tools/device-tree/fdt.py and dts_scan.py (no hardware needed)."""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools" / "device-tree"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fdt  # noqa: E402
import dts_scan  # noqa: E402
import fdtbuilder  # noqa: E402


class ParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.blob = fdtbuilder.build(fdtbuilder.tarkin_like_tree())
        self.root = fdt.parse(self.blob)

    def test_root_identity(self) -> None:
        self.assertEqual(self.root.path, "/")
        self.assertEqual(self.root.string("model"), "Test Chromebook (fixture)")
        self.assertEqual(self.root.compatible(), ["test,tarkin-fixture", "test,skywalker"])

    def test_bus_cells(self) -> None:
        self.assertEqual(self.root.cells(True), 2)
        self.assertEqual(self.root.cells(False), 2)

    def test_memory_regions(self) -> None:
        memory = [n for n in self.root.walk() if n.basename == "memory"]
        self.assertEqual(len(memory), 1)
        self.assertEqual(memory[0].reg(), [(0x40000000, 0x80000000)])

    def test_reg_uses_parent_cells(self) -> None:
        mmc = fdt.find_path(self.root, "/mmc@11230000")
        assert mmc is not None
        self.assertEqual(mmc.reg(), [(0x11230000, 0x1000)])

    def test_basename_strips_unit_address(self) -> None:
        mmc = fdt.find_path(self.root, "/mmc@11230000")
        assert mmc is not None
        self.assertEqual(mmc.basename, "mmc")

    def test_compatible_lookup(self) -> None:
        found = fdt.find_nodes(self.root, "arm,gic-v3")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].path, "/interrupt-controller@c000000")

    def test_boolean_property_is_empty_bytes(self) -> None:
        gic = fdt.find_path(self.root, "/interrupt-controller@c000000")
        assert gic is not None
        prop = gic.get("interrupt-controller")
        assert prop is not None
        self.assertEqual(prop.value, b"")

    def test_path_lookup_missing(self) -> None:
        self.assertIsNone(fdt.find_path(self.root, "/nope@0"))

    def test_walk_visits_every_node(self) -> None:
        paths = {node.path for node in self.root.walk()}
        self.assertIn("/reserved-memory/ramoops@b0000000", paths)
        self.assertIn("/serial@11002000", paths)


class ScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.blob = fdtbuilder.build(fdtbuilder.tarkin_like_tree())
        self.report = dts_scan.summarize(fdt.parse(self.blob))

    def test_gic_generation_v3(self) -> None:
        self.assertEqual(self.report["interrupt_controller"]["generation"], "v3")

    def test_gic_generation_v2(self) -> None:
        report = dts_scan.summarize(fdt.parse(fdtbuilder.build(fdtbuilder.gicv2_tree())))
        self.assertEqual(report["interrupt_controller"]["generation"], "v2")

    def test_memory_reported_as_hex(self) -> None:
        self.assertEqual(self.report["memory"][0]["regions"][0]["base"], hex(0x40000000))

    def test_wifi_and_storage_detected(self) -> None:
        self.assertTrue(self.report["wifi"], "wifi node should be detected")
        self.assertEqual(self.report["wifi"][0]["path"], "/wifi@18000000")
        self.assertTrue(self.report["mmc"])
        self.assertEqual(self.report["mmc"][0]["bus_width"], [8])

    def test_usb_and_i2c_detected(self) -> None:
        self.assertTrue(self.report["usb"])
        self.assertTrue(self.report["i2c"])

    def test_ramoops_detected(self) -> None:
        self.assertEqual(len(self.report["ramoops"]), 1)
        self.assertEqual(self.report["ramoops"][0]["reg"][0]["base"], hex(0xB0000000))

    def test_chosen_bootargs(self) -> None:
        self.assertEqual(self.report["chosen"]["bootargs"], "console=ttyS0,115200")
        self.assertEqual(self.report["chosen"]["stdout-path"], "/serial@11002000")

    def test_serial_detected_via_ns16550(self) -> None:
        self.assertTrue(self.report["serial"])

    def test_json_serialisable(self) -> None:
        import json

        json.dumps(self.report)  # must not raise


class ErrorTests(unittest.TestCase):
    def test_bad_magic(self) -> None:
        blob = bytearray(fdtbuilder.build(fdtbuilder.gicv2_tree()))
        struct.pack_into(">I", blob, 0, 0xDEADBEEF)
        with self.assertRaises(fdt.FdtError):
            fdt.parse(bytes(blob))

    def test_truncated_header(self) -> None:
        with self.assertRaises(fdt.FdtError):
            fdt.parse(b"\xd0\x0d")

    def test_totalsize_beyond_blob(self) -> None:
        blob = bytearray(fdtbuilder.build(fdtbuilder.gicv2_tree()))
        struct.pack_into(">I", blob, 4, len(blob) + 4096)
        with self.assertRaises(fdt.FdtError):
            fdt.parse(bytes(blob))

    def test_alignment_with_odd_length_property(self) -> None:
        tree = {
            "name": "",
            "props": {"#address-cells": ("u32", [1]), "#size-cells": ("u32", [1])},
            "children": [
                {"name": "odd", "props": {"weird": b"abc"}},  # 3 bytes -> padding needed
                {"name": "after", "props": {"x": ("u32", [7])}},
            ],
        }
        root = fdt.parse(fdtbuilder.build(tree))
        after = fdt.find_path(root, "/after")
        assert after is not None
        self.assertEqual(after.u32("x"), [7])


class CliTests(unittest.TestCase):
    def test_cli_prints_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.dtb"
            path.write_bytes(fdtbuilder.build(fdtbuilder.tarkin_like_tree()))
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "dts_scan.py"), str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('"generation": "v3"', proc.stdout)

    def test_cli_reports_invalid_blob(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.dtb"
            path.write_bytes(b"not a device tree at all")
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "dts_scan.py"), str(path)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("error:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
