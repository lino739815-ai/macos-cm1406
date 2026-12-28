"""Unit tests for tools/diagnostics/journal.py (MMAC1 journal parser).

All journals here are SYNTHETIC fixtures built in code: no capture from a real
CM1406 exists yet (the stage0 payload has never been compiled or executed).
These tests pin the documented format and the ARM bit-field semantics used by
the gate decoder; they prove nothing about the target hardware.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIAG = ROOT / "tools" / "diagnostics"
sys.path.insert(0, str(DIAG))

import journal  # noqa: E402


def variant(**replacements: str) -> str:
    """The synthetic sample with single-line substitutions applied."""
    text = journal.emit_sample()
    for old, new in replacements.items():
        assert old in text, f"fixture line not found: {old}"
        text = text.replace(old, new)
    return text


class ParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.j = journal.parse_journal(journal.emit_sample())

    def test_header(self) -> None:
        self.assertEqual(self.j.tag, "MMAC1")
        self.assertEqual(self.j.stage, "stage0")
        self.assertTrue(self.j.has_end)
        self.assertEqual(self.j.malformed_lines, [])

    def test_hex_and_decimal_coercion(self) -> None:
        self.assertEqual(self.j.get_int("dtb"), 0x40000000)
        self.assertEqual(self.j.get_int("cntfrq"), 24000000)
        self.assertEqual(self.j.get_int("current_el"), 2)

    def test_placeholder_hex_becomes_canonical_string(self) -> None:
        # README "Journal attendu" shows unmeasured digits as dots.
        self.assertEqual(self.j.fields["midr"], "0x410fd400")
        j = journal.parse_journal("MMAC1 stage0\ndtb=0x00000000........\nEND\n")
        self.assertEqual(j.fields["dtb"], "0x0000000000000000")
        self.assertEqual(j.get_int("dtb"), 0)

    def test_value_with_spaces_is_kept_whole(self) -> None:
        self.assertEqual(self.j.fields["model"], "Google Tarkin")

    def test_two_pairs_on_one_line(self) -> None:
        self.assertEqual(self.j.get_int("memory_base"), 0x40000000)
        self.assertEqual(self.j.get_int("memory_size"), 0x80000000)

    def test_real_stage0_emission_shape(self) -> None:
        # One pair per line, 16 hex digits: what log.c actually writes.
        text = (
            "MMAC1 stage0\n"
            "current_el=2\n"
            "dtb=0x0000000040080000\n"
            "midr=0x00000000410fd401\n"
            "id_aa64isar0=0x0000000000000000\n"
            "id_aa64isar1=0x0000000000000010\n"
            "id_aa64mmfr0=0x0000000000101122\n"
            "irq_controller=arm,gic-v3\n"
            "log_bytes=512\n"
            "log_overflow=0\n"
            "END\n"
        )
        j = journal.parse_journal(text)
        self.assertEqual(j.get_int("midr"), 0x410FD401)
        self.assertEqual(journal.decode_gates(j)["V3"]["verdict"], "FAVORABLE")

    def test_ramoops_double_magic_preamble(self) -> None:
        # main.c ramoops_emit(): lone "MMAC1\n" magic, then the log buffer
        # which itself starts with "MMAC1 stage0".
        j = journal.parse_journal("MMAC1\n" + journal.emit_sample())
        self.assertEqual(j.tag, "MMAC1")
        self.assertEqual(j.stage, "stage0")
        self.assertEqual(j.preamble_lines, ["MMAC1"])
        self.assertEqual(j.get_int("current_el"), 2)

    def test_architecture_header_variant(self) -> None:
        # docs/ARCHITECTURE.md S4 proposed header (key=value tokens, no stage).
        j = journal.parse_journal(
            variant(
                **{
                    "MMAC1 stage0": "MMAC1 build=abc123 at=2026-12-28T00:00:00Z board=google,tarkin"
                }
            )
        )
        self.assertEqual(j.tag, "MMAC1")
        self.assertEqual(j.stage, "")
        self.assertEqual(j.fields["build"], "abc123")
        self.assertEqual(j.fields["board"], "google,tarkin")
        self.assertEqual(j.get_int("current_el"), 2)

    def test_stage_and_header_pairs_combined(self) -> None:
        j = journal.parse_journal(variant(**{"MMAC1 stage0": "MMAC1 stage0 build=abc123"}))
        self.assertEqual(j.stage, "stage0")
        self.assertEqual(j.fields["build"], "abc123")

    def test_missing_end_is_tolerated_but_recorded(self) -> None:
        j = journal.parse_journal(journal.emit_sample().replace("\nEND\n", "\n"))
        self.assertFalse(j.has_end)
        self.assertEqual(j.get_int("current_el"), 2)

    def test_malformed_body_line_is_recorded_not_fatal(self) -> None:
        j = journal.parse_journal(
            variant(**{"log_overflow=0\n": "log_overflow=0\nsome garbage line\n"})
        )
        self.assertIn("some garbage line", j.malformed_lines)
        self.assertTrue(j.has_end)

    def test_bad_header_raises(self) -> None:
        with self.assertRaises(journal.JournalError):
            journal.parse_journal("not a journal\ncurrent_el=2\n")

    def test_empty_input_raises(self) -> None:
        with self.assertRaises(journal.JournalError):
            journal.parse_journal("   \n\n")
        with self.assertRaises(journal.JournalError):
            journal.parse_journal("MMAC1\n")  # preamble only, no header

    def test_validate_reports_missing_required_fields(self) -> None:
        self.assertEqual(self.j.validate(), [])
        j = journal.parse_journal("MMAC1 stage0\ncurrent_el=1\nEND\n")
        missing = j.validate()
        self.assertIn("midr", missing)
        self.assertNotIn("current_el", missing)

    def test_unknown_keys_are_preserved(self) -> None:
        j = journal.parse_journal(
            variant(**{"log_overflow=0\n": "log_overflow=0\nfuture_key=hello\n"})
        )
        self.assertEqual(j.fields["future_key"], "hello")


class GateTests(unittest.TestCase):
    """V1-V4 verdicts from docs/FEASIBILITY.md S9.2. Gate readings, not statuses."""

    def gates(self, text: str) -> dict:
        return journal.decode_gates(journal.parse_journal(text))

    def test_sample_gates(self) -> None:
        g = self.gates(journal.emit_sample())
        self.assertEqual(g["V1"]["verdict"], "FAVORABLE")
        self.assertEqual(g["V2"]["verdict"], "FAVORABLE")
        self.assertEqual(g["V3"]["verdict"], "FAVORABLE")
        # V4 is outside stage0's reach by construction.
        self.assertEqual(g["V4"]["verdict"], "UNKNOWN")

    def test_v1_el1_is_partial(self) -> None:
        g = self.gates(variant(**{"current_el=2": "current_el=1"}))
        self.assertEqual(g["V1"]["verdict"], "PARTIAL")

    def test_v1_missing_is_unknown(self) -> None:
        g = self.gates(variant(**{"current_el=2\n": ""}))
        self.assertEqual(g["V1"]["verdict"], "UNKNOWN")

    def test_v2_gic400_is_partial(self) -> None:
        g = self.gates(
            variant(**{"irq_controller=arm,gic-v3": "irq_controller=arm,gic-400"})
        )
        self.assertEqual(g["V2"]["verdict"], "PARTIAL")

    def test_v2_not_found_is_blocked(self) -> None:
        g = self.gates(
            variant(**{"irq_controller=arm,gic-v3": "irq_controller=not-found"})
        )
        self.assertEqual(g["V2"]["verdict"], "BLOCKED")

    def test_v2_unclassified_controller_is_unknown(self) -> None:
        g = self.gates(
            variant(**{"irq_controller=arm,gic-v3": "irq_controller=vendor,thing"})
        )
        self.assertEqual(g["V2"]["verdict"], "UNKNOWN")

    def test_v3_tgran16_zero_is_blocked(self) -> None:
        g = self.gates(variant(**{"id_aa64mmfr0=0x00101122": "id_aa64mmfr0=0x00001122"}))
        self.assertEqual(g["V3"]["verdict"], "BLOCKED")

    def test_v3_tgran16_lpa2_is_favorable(self) -> None:
        g = self.gates(variant(**{"id_aa64mmfr0=0x00101122": "id_aa64mmfr0=0x00201122"}))
        self.assertEqual(g["V3"]["verdict"], "FAVORABLE")

    def test_v3_tgran16_reserved_is_unknown(self) -> None:
        # 0b1111 is RESERVED per the ARM ARM, not "not supported".
        g = self.gates(variant(**{"id_aa64mmfr0=0x00101122": "id_aa64mmfr0=0x00f01122"}))
        self.assertEqual(g["V3"]["verdict"], "UNKNOWN")

    def test_v3_missing_register_is_unknown(self) -> None:
        g = self.gates(variant(**{"id_aa64mmfr0=0x00101122\n": ""}))
        self.assertEqual(g["V3"]["verdict"], "UNKNOWN")


class FeatureTests(unittest.TestCase):
    def features(self, text: str) -> dict:
        return journal.decode_features(journal.parse_journal(text))

    def test_pac_apa_only_is_present(self) -> None:
        # Architected algorithm (APA=1, API=0): checking API alone would miss it.
        f = self.features(variant(**{"id_aa64isar1=0x00000001": "id_aa64isar1=0x00000010"}))
        self.assertIs(f["PAC"]["present"], True)
        self.assertEqual(f["PAC"]["apa"], 1)
        self.assertEqual(f["PAC"]["api"], 0)

    def test_pac_api_is_present_and_generic_reported_separately(self) -> None:
        f = self.features(
            variant(**{"id_aa64isar1=0x00000001": "id_aa64isar1=0x10000100"})
        )
        self.assertIs(f["PAC"]["present"], True)
        self.assertIs(f["PAC"]["generic_present"], True)

    def test_pac_absent_when_apa_and_api_zero(self) -> None:
        f = self.features(variant(**{"id_aa64isar1=0x00000001": "id_aa64isar1=0x00000000"}))
        self.assertIs(f["PAC"]["present"], False)

    def test_flagm_ts_values(self) -> None:
        def with_ts(ts: int) -> dict:
            val = f"{ts << 52:#018x}"
            return self.features(
                variant(**{"id_aa64isar0=0x01011100": f"id_aa64isar0={val}"})
            )

        self.assertIs(with_ts(0)["FlagM"]["present"], False)
        self.assertIs(with_ts(1)["FlagM"]["present"], True)
        self.assertIs(with_ts(2)["FlagM"]["present"], True)
        self.assertIsNone(with_ts(0xF)["FlagM"]["present"])

    def test_missing_registers_are_none_not_false(self) -> None:
        f = self.features(
            variant(
                **{
                    "id_aa64isar1=0x00000001\n": "",
                    "id_aa64isar0=0x01011100\n": "",
                }
            )
        )
        self.assertIsNone(f["PAC"]["present"])
        self.assertIsNone(f["FlagM"]["present"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(DIAG / "journal.py"), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(ROOT),
            timeout=60,
        )

    def test_self_test(self) -> None:
        result = self.run_cli("--self-test")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("OK", result.stdout)

    def test_emit_round_trips_through_parse(self) -> None:
        result = self.run_cli("--emit")
        self.assertEqual(result.returncode, 0, result.stderr)
        j = journal.parse_journal(result.stdout)
        self.assertEqual(j.validate(), [])

    def test_check_passes_on_sample(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "captured.mmac1"
            path.write_text(journal.emit_sample(), encoding="utf-8")
            result = self.run_cli("--check", str(path))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertTrue(payload["valid"])
        self.assertEqual(payload["missing_fields"], [])

    def test_check_fails_on_blocked_gate(self) -> None:
        text = variant(**{"id_aa64mmfr0=0x00101122": "id_aa64mmfr0=0x00001122"})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blocked.mmac1"
            path.write_text(text, encoding="utf-8")
            result = self.run_cli("--check", str(path))
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["valid"])

    def test_check_fails_on_missing_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "thin.mmac1"
            path.write_text("MMAC1 stage0\ncurrent_el=2\nEND\n", encoding="utf-8")
            result = self.run_cli("--check", str(path))
        self.assertEqual(result.returncode, 1)

    def test_garbage_file_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "garbage.txt"
            path.write_text("definitely not a journal\n", encoding="utf-8")
            result = self.run_cli(str(path))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("error", result.stderr)


if __name__ == "__main__":
    unittest.main()
