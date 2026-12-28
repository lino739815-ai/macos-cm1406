"""The documents are part of the deliverable, so they are tested too."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_DOCS = [
    "docs/FEASIBILITY.md",
    "docs/HARDWARE.md",
    "docs/PROJECT_COMPARISON.md",
    "docs/ARCHITECTURE.md",
    "docs/BOOT_PROCESS.md",
    "docs/GRAPHICS.md",
    "docs/ROADMAP.md",
    "docs/ALTERNATIVES.md",
    "docs/ANATHEMA_TRANSFER.md",
]

STATUS_WORDS = (
    "NOT STARTED",
    "RESEARCH",
    "DEVELOPMENT",
    "TESTING",
    "WORKING",
    "PARTIAL",
    "BLOCKED",
    "NOT POSSIBLE",
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class PresenceTests(unittest.TestCase):
    def test_required_docs_exist_and_are_substantial(self) -> None:
        for rel in REQUIRED_DOCS:
            with self.subTest(doc=rel):
                text = read(rel)
                self.assertGreaterEqual(
                    len(text.splitlines()), 40, f"{rel} is too thin to be a deliverable"
                )

    def test_each_doc_states_its_status(self) -> None:
        for rel in REQUIRED_DOCS:
            with self.subTest(doc=rel):
                self.assertIn("Statut", read(rel))

    def test_top_level_files(self) -> None:
        for rel in ("README.md", "AGENTS.md", "CONTRIBUTING.md", "LICENSE"):
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file())


class ContentTests(unittest.TestCase):
    def test_feasibility_covers_the_four_gates(self) -> None:
        text = read("docs/FEASIBILITY.md")
        for gate in ("V1", "V2", "V3", "V4"):
            self.assertIn(gate, text)

    def test_feasibility_has_a_conclusion(self) -> None:
        self.assertIn("Conclusion", read("docs/FEASIBILITY.md"))

    def test_comparison_uses_all_four_verdicts(self) -> None:
        text = read("docs/PROJECT_COMPARISON.md")
        for verdict in ("REUTILISABLE", "ADAPTABLE", "INCOMPATIBLE", "NON VERIFIE"):
            self.assertIn(verdict, text)

    def test_roadmap_defines_every_status(self) -> None:
        text = read("docs/ROADMAP.md")
        for word in STATUS_WORDS:
            self.assertIn(word, text)

    def test_graphics_does_not_promise_metal(self) -> None:
        text = read("docs/GRAPHICS.md").lower()
        self.assertIn("blocked", text)
        self.assertIn("mali", text)

    def test_no_apple_binaries_referenced_as_committed(self) -> None:
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in ("*.kernelcache", "firmware/", "inputs/"):
            self.assertIn(pattern, gitignore)


class HonestyTests(unittest.TestCase):
    """Guard against the most damaging failure mode: claiming unproven success."""

    def test_no_doc_claims_a_successful_boot(self) -> None:
        forbidden = (
            "macOS démarre sur le CM1406",
            "macOS boote sur le CM1406",
            "nous avons démarré macOS",
        )
        for rel in REQUIRED_DOCS:
            text = read(rel)
            for phrase in forbidden:
                with self.subTest(doc=rel, phrase=phrase):
                    self.assertNotIn(phrase, text)

    def test_agents_rules_forbid_destructive_actions(self) -> None:
        rules = read("AGENTS.md")
        self.assertIn("flashrom", rules)
        self.assertIn("mmcblk0", rules)
        self.assertIn("WORKING", rules)


if __name__ == "__main__":
    unittest.main()
