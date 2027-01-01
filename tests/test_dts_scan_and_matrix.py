import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "device-tree"))
from dts_scan import scan_file  # noqa: E402

FIXTURE = """
/ {
    gic: interrupt-controller@c000000 {
        compatible = "arm,gic-v3";
        reg = <0 0xc000000 0 0x40000>, <0 0xc040000 0 0x200000>;
        interrupts = <GIC_PPI 9 IRQ_TYPE_LEVEL_HIGH 0>;
    };
    mmc0: mmc@11230000 {
        compatible = "mediatek,mt8189-mmc";
        reg = <0 0x11230000 0 0x10000>;
        interrupts = <GIC_SPI 387 IRQ_TYPE_LEVEL_HIGH 0>;
        status = "okay";
    };
    rt5650: audio-codec@1a {
        compatible = "realtek,rt5650";
        reg = <0x1a>;
    };
};
"""


class TestDtsScan(unittest.TestCase):
    def test_scan_fixture_real_addresses(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "mt8189.dtsi"
            p.write_text(FIXTURE)
            nodes = {n["label"]: n for n in scan_file(str(p)) if n["label"]}
        self.assertEqual(nodes["gic"]["compatible"], "arm,gic-v3")
        self.assertIn("0xc000000", nodes["gic"]["reg_first"])
        self.assertEqual(nodes["mmc0"]["status"], "okay")
        self.assertIn("387", nodes["mmc0"]["interrupts_first"])
        self.assertEqual(nodes["rt5650"]["compatible"], "realtek,rt5650")


class TestMatrix(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "hardware" / "compatibility.json").read_text())
        self.by_id = {c["id"]: c for c in self.data["components"]}

    def test_board_and_uniqueness(self):
        self.assertEqual(self.data["board"], "google,tarkin")
        self.assertEqual(len(self.by_id), len(self.data["components"]))

    def test_statuses_allowed(self):
        allowed = {"NOT STARTED", "RESEARCH", "DEVELOPMENT", "TESTING", "WORKING", "PARTIAL", "BLOCKED", "NOT POSSIBLE"}
        for c in self.data["components"]:
            self.assertIn(c["status"], allowed, c["id"])

    def test_source_and_hardware_present(self):
        for c in self.data["components"]:
            self.assertTrue(c.get("source"), c["id"])
            self.assertTrue(c.get("hardware"), c["id"])

    def test_gpu_blocked_sep_not_possible(self):
        self.assertEqual(self.by_id["gpu"]["status"], "BLOCKED")
        self.assertEqual(self.by_id["sep"]["status"], "NOT POSSIBLE")

    def test_no_working_without_evidence(self):
        # Règle du dépôt : rien n'est WORKING tant qu'aucun journal de boot
        # matériel n'existe. Le jour où un composant passera WORKING, ce
        # test devra être mis à jour AVEC le journal dans le même commit.
        working = [c["id"] for c in self.data["components"] if c["status"] == "WORKING"]
        self.assertEqual(working, [])


if __name__ == "__main__":
    unittest.main()
