"""Consistency tests for hardware/compatibility.json and docs/HARDWARE.md."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import gen_matrix  # noqa: E402


class SchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = gen_matrix.load()

    def test_schema_is_valid(self) -> None:
        self.assertEqual(gen_matrix.validate(self.data), [])

    def test_every_component_has_evidence_and_source(self) -> None:
        for comp in self.data["components"]:
            with self.subTest(component=comp.get("id")):
                self.assertTrue(comp.get("evidence"), "evidence is mandatory")
                self.assertTrue(comp.get("source"), "source is mandatory")
                self.assertTrue(comp.get("next_step"), "next_step is mandatory")

    def test_no_unproven_working_status(self) -> None:
        working = [c["id"] for c in self.data["components"] if c["status"] == "WORKING"]
        self.assertEqual(working, [], "WORKING requires a reproducible proof (AGENTS.md §2)")

    def test_core_components_present(self) -> None:
        ids = {c["id"] for c in self.data["components"]}
        for required in (
            "cpu",
            "gpu",
            "storage_emmc",
            "wifi",
            "display_panel",
            "keyboard",
            "touchpad",
            "boot_firmware",
            "sep_features",
        ):
            self.assertIn(required, ids)

    def test_gpu_is_blocked_not_working(self) -> None:
        gpu = next(c for c in self.data["components"] if c["id"] == "gpu")
        self.assertEqual(gpu["status"], "BLOCKED")

    def test_sep_is_not_possible(self) -> None:
        sep = next(c for c in self.data["components"] if c["id"] == "sep_features")
        self.assertEqual(sep["status"], "NOT POSSIBLE")


class GeneratedDocTests(unittest.TestCase):
    def test_doc_is_in_sync(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "gen_matrix.py"), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_doc_contains_markers(self) -> None:
        doc = (ROOT / "docs" / "HARDWARE.md").read_text(encoding="utf-8")
        self.assertIn(gen_matrix.BEGIN, doc)
        self.assertIn(gen_matrix.END, doc)

    def test_every_component_row_appears_in_doc(self) -> None:
        doc = (ROOT / "docs" / "HARDWARE.md").read_text(encoding="utf-8")
        for comp in gen_matrix.load()["components"]:
            self.assertIn(f"**{comp['name']}**", doc)


class ValidationTests(unittest.TestCase):
    def test_bad_status_is_rejected(self) -> None:
        data = gen_matrix.load()
        data["components"][0]["status"] = "MOSTLY WORKS"
        self.assertTrue(gen_matrix.validate(data))

    def test_working_without_proof_is_rejected(self) -> None:
        data = gen_matrix.load()
        data["components"][0]["status"] = "WORKING"
        problems = gen_matrix.validate(data)
        self.assertTrue(any("WORKING" in p for p in problems))

    def test_duplicate_id_is_rejected(self) -> None:
        data = gen_matrix.load()
        data["components"].append(dict(data["components"][0]))
        problems = gen_matrix.validate(data)
        self.assertTrue(any("duplicate" in p for p in problems))

    def test_json_is_utf8_and_parseable(self) -> None:
        raw = (ROOT / "hardware" / "compatibility.json").read_bytes()
        json.loads(raw.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
