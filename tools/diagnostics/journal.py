#!/usr/bin/env python3
"""MMAC1 stage0 journal parser and gate decoder (host-side analysis tool).

Status: DEVELOPMENT. Tested against the documented journal format and synthetic
inputs via tests/test_journal.py. It has NOT been validated against a real payload
capture, because no run on the target machine has been performed yet
(see boot/architecture/stage0/README.md: the payload is "jamais compilé ni exécuté").

The format (docs/ARCHITECTURE.md S4, boot/architecture/stage0/README.md
"Journal attendu") is intentionally trivial to parse:

    MMAC1 stage0
    current_el=2
    dtb=0x...
    midr=0x410fd4..
    ...
    END

* one header line "<TAG> <STAGE>" (the form stage0 actually emits,
  ``MMAC1 stage0``); the variant proposed in docs/ARCHITECTURE.md S4,
  ``MMAC1 build=<hash> at=<iso8601> board=google,tarkin``, is accepted too,
  as are extra ``key=value`` tokens after the stage;
* a capture read back from ramoops/pstore starts with an extra lone ``MMAC1``
  line (main.c ``ramoops_emit`` writes that magic before the log buffer, which
  itself starts with ``MMAC1 stage0``) -- such preamble lines are skipped and
  recorded, not treated as an error;
* then ``key=value`` pairs until the line "END";
* a single line may carry several pairs separated by whitespace
  (e.g. ``memory_base=0x... memory_size=0x...``);
* a value may itself contain spaces (e.g. ``model=Google Tarkin``), in which case
  the following whitespace-separated tokens are appended to that value;
* values that look like ``0x...`` (no stray characters) become ``int``;
  the placeholder form ``0x410fd4..`` (unmeasured digits shown as dots) is kept as a
  canonicalised hex string ``0x410fd400`` so it round-trips and stays JSON-safe.

The gate decoder (decode_gates) turns the four feasibility locks V1-V4
(docs/FEASIBILITY.md S9.2) into a verdict per gate. These verdicts are gate readings,
distinct from the component statuses in AGENTS.md S2:

    FAVORABLE  condition nécessaire mesurée comme ouverte
    PARTIAL    partiellement ouvert (ex. EL1 seulement, ou adaptation requise)
    BLOCKED    condition fermée / sans issue connue
    UNKNOWN    non décidable à partir de ce journal (ou champ absent)

Nothing here touches the machine: this is read-only post-processing of a captured log.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union

# ----------------------------------------------------------------- constants

# Fields that stage0 always emits (independent of the Device Tree), used by
# validate() to decide whether a captured log is complete enough to grade.
REQUIRED_STAGE0_FIELDS = (
    "current_el",
    "dtb",
    "midr",
    "mpidr",
    "id_aa64isar0",
    "id_aa64isar1",
    "id_aa64pfr0",
    "id_aa64pfr1",
    "id_aa64mmfr0",
    "cntfrq",
    "dt_address_cells",
    "dt_size_cells",
    "irq_controller",
    "log_bytes",
    "log_overflow",
)

TAG_RE = re.compile(r"^[A-Za-z0-9_]+$")
KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
HEX_FULL_RE = re.compile(r"[0-9a-fA-F]+$")
HEX_DOT_RE = re.compile(r"[0-9a-fA-F.]+$")


class JournalError(ValueError):
    """Raised when the text cannot be parsed as an MMAC1 journal at all."""


# --------------------------------------------------------------- value typing


def _coerce(value: str) -> Union[int, str]:
    """Turn a raw ``value`` string into an int when it is numeric, else keep str."""
    if value.lower().startswith("0x"):
        body = value[2:]
        if HEX_FULL_RE.match(body):
            return int(body, 16)
        if HEX_DOT_RE.match(body):
            # Placeholder form like 0x410fd4.. : keep a canonical hex string.
            return "0x" + body.replace(".", "0")
        return value
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    return value


def _to_int(value: Union[int, str, None]) -> Optional[int]:
    """Best-effort conversion of a typed field back to an int (or None)."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            return None
    return None


def _tokenize_line(line: str) -> List[tuple[str, str]]:
    """Split one journal line into (key, value) pairs.

    Handles two awkward-but-legal cases:
      * several pairs per line: ``a=1 b=2``
      * a value containing spaces: ``model=Google Tarkin`` (subsequent tokens without
        '=' are appended to the current value)
    """
    pairs: List[tuple[str, str]] = []
    cur_key: Optional[str] = None
    cur_val: Optional[str] = None
    for token in line.split():
        if "=" in token and not token.startswith("="):
            if cur_key is not None:
                pairs.append((cur_key, cur_val if cur_val is not None else ""))
            key, val = token.split("=", 1)
            cur_key, cur_val = key, val
        else:
            # Continuation of the previous value (e.g. a space inside the value).
            if cur_key is None:
                continue
            cur_val = (cur_val + " " + token) if cur_val else token
    if cur_key is not None:
        pairs.append((cur_key, cur_val if cur_val is not None else ""))
    return pairs


# --------------------------------------------------------------------- model


@dataclass
class Journal:
    tag: str
    stage: str
    fields: Dict[str, Union[int, str]] = field(default_factory=dict)
    has_end: bool = False
    malformed_lines: List[str] = field(default_factory=list)
    preamble_lines: List[str] = field(default_factory=list)

    def get_int(self, key: str) -> Optional[int]:
        return _to_int(self.fields.get(key))

    def validate(self) -> List[str]:
        """Return the list of REQUIRED_STAGE0_FIELDS missing from the journal."""
        return [k for k in REQUIRED_STAGE0_FIELDS if k not in self.fields]

    def to_dict(self) -> dict:
        return {
            "tag": self.tag,
            "stage": self.stage,
            "fields": self.fields,
            "has_end": self.has_end,
            "malformed_lines": self.malformed_lines,
            "preamble_lines": self.preamble_lines,
        }


# ------------------------------------------------------------------- parsing


def _parse_header(line: str) -> tuple[str, str, Dict[str, Union[int, str]]]:
    """Parse a header line into (tag, stage, header_fields).

    Accepted forms:
      * ``MMAC1 stage0``                       (what stage0.c emits)
      * ``MMAC1 build=<h> at=<iso> board=...`` (docs/ARCHITECTURE.md S4 proposal)
      * ``MMAC1 stage0 build=<h> ...``         (both combined)
    Raises JournalError on anything else (e.g. a stray non-key=value token).
    """
    tokens = line.split()
    if len(tokens) < 2 or not TAG_RE.match(tokens[0]):
        raise JournalError(f"bad header line: {line!r}")
    tag = tokens[0]
    rest = tokens[1:]
    stage = ""
    if "=" not in rest[0]:
        stage = rest[0]
        rest = rest[1:]
    header_fields: Dict[str, Union[int, str]] = {}
    for token in rest:
        m = KV_RE.match(token)
        if not m:
            raise JournalError(f"bad header line: {line!r}")
        header_fields[m.group(1)] = _coerce(m.group(2))
    return tag, stage, header_fields


def parse_journal(text: str) -> Journal:
    """Parse an MMAC1 journal into a Journal object.

    Raises JournalError if there is no recognisable header at all. Lone single-token
    lines before the header (the ramoops magic written by ``ramoops_emit``) are
    recorded in preamble_lines and skipped. Lines that are not key=value pairs (and
    are not the END marker) after the header are recorded in malformed_lines but do
    not abort parsing.
    """
    lines = text.splitlines()
    preamble: List[str] = []
    header_idx = -1
    header_fields: Dict[str, Union[int, str]] = {}
    tag = stage = ""
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "":
            continue
        if len(stripped.split()) == 1:
            # e.g. the lone "MMAC1" magic ramoops_emit() writes before the log.
            preamble.append(stripped)
            continue
        tag, stage, header_fields = _parse_header(stripped)
        header_idx = i
        break

    if header_idx < 0:
        raise JournalError("empty journal: no MMAC1 header found")

    journal = Journal(tag=tag, stage=stage, preamble_lines=preamble)
    journal.fields.update(header_fields)

    for line in lines[header_idx + 1 :]:
        stripped = line.strip()
        if stripped == "":
            continue
        if stripped == "END":
            journal.has_end = True
            break
        pairs = _tokenize_line(line)
        if not pairs:
            journal.malformed_lines.append(stripped)
            continue
        for key, val in pairs:
            journal.fields[key] = _coerce(val)

    return journal


# --------------------------------------------------------- gate / feature decode


def decode_gates(journal: Journal) -> Dict[str, dict]:
    """Grade the four feasibility locks V1-V4 from a parsed journal.

    Returns a dict keyed "V1".."V4", each value being
    {"gate", "field", "verdict", "note"}. Verdicts are gate readings
    (FAVORABLE / PARTIAL / BLOCKED / UNKNOWN), not component statuses.
    """
    # V1 - exception level at handoff (CurrentEL). Source: docs/FEASIBILITY.md S9.2.
    el = journal.get_int("current_el")
    if el is None:
        v1 = verdict("V1", "current_el", "UNKNOWN",
                     "current_el absent ou illisible : verrou non mesuré")
    elif el == 2:
        v1 = verdict("V1", "current_el", "FAVORABLE",
                     "EL2 atteint : un shim EL2 est possible")
    else:
        v1 = verdict("V1", "current_el", "PARTIAL",
                     f"EL{el} : sans EL2, patchs EL1 seulement (effort multiplié)")

    # V2 - interrupt controller usable by XNU.
    ic = journal.fields.get("irq_controller")
    if ic is None or ic == "not-found":
        v2 = verdict("V2", "irq_controller", "BLOCKED",
                     "contrôleur d'interruptions introuvable : pas de noyau sans IRQ")
    elif "gic-v3" in str(ic):
        v2 = verdict("V2", "irq_controller", "FAVORABLE",
                     "GICv3 détecté : routage d'IRQ à écrire (cf. Pectin GIC-400)")
    elif "gic-v2" in str(ic) or "gic-400" in str(ic):
        v2 = verdict("V2", "irq_controller", "PARTIAL",
                     "GICv2 détecté : adaptation requise depuis le code GIC-400 de Pectin")
    else:
        v2 = verdict("V2", "irq_controller", "UNKNOWN",
                     f"contrôleur {ic!r} non classé : mesure supplémentaire requise")

    # V3 - 16 KiB pages supported by the CPU (TGran16, ID_AA64MMFR0 bits [23:20]).
    # ARM ARM semantics for TGran16: 0b0000 = 16 KiB not supported,
    # 0b0001 = supported, 0b0010 = supported with 52-bit addresses (FEAT_LPA2),
    # all other values reserved. (An earlier draft of this project's docs
    # described 0b1111 as "not supported"; that was wrong -- 0b1111 is reserved.)
    # Necessary, not sufficient: DMA/SMI behaviour still needs a transfer test.
    mm = journal.get_int("id_aa64mmfr0")
    if mm is None:
        v3 = verdict("V3", "id_aa64mmfr0", "UNKNOWN",
                     "id_aa64mmfr0 absent : condition 16 KiB non mesurée")
    else:
        tgran16 = (mm >> 20) & 0xF
        if tgran16 == 0b0000:
            v3 = verdict("V3", "id_aa64mmfr0", "BLOCKED",
                         "TGran16=0b0000 : pages 16 KiB NON supportées par le CPU")
        elif tgran16 == 0b0001:
            v3 = verdict("V3", "id_aa64mmfr0", "FAVORABLE",
                         "TGran16=0b0001 : pages 16 KiB supportées par le CPU "
                         "(condition nécessaire; suffisance non prouvée)")
        elif tgran16 == 0b0010:
            v3 = verdict("V3", "id_aa64mmfr0", "FAVORABLE",
                         "TGran16=0b0010 : pages 16 KiB supportées (variante "
                         "adresses 52 bits / FEAT_LPA2; condition nécessaire)")
        else:
            v3 = verdict("V3", "id_aa64mmfr0", "UNKNOWN",
                         f"TGran16={tgran16:#06b} : valeur réservée, mesure requise")

    # V4 - display path without Metal. Not decidable from this payload at all.
    v4 = verdict("V4", None, "UNKNOWN",
                 "hors périmètre de stage0 : nécessite le comportement de "
                 "WindowServer ARM64 sans device Metal (voir docs/GRAPHICS.md)")

    return {"V1": v1, "V2": v2, "V3": v3, "V4": v4}


def verdict(gate: str, field_: Optional[str], v: str, note: str) -> dict:
    return {"gate": gate, "field": field_, "verdict": v, "note": note}


def decode_features(journal: Journal) -> Dict[str, dict]:
    """Summarise the Apple instruction-set features the kernelcache may require.

    Fields follow the ARM ARM / Linux cpu-feature registers documentation:
      * PAC address authentication: ID_AA64ISAR1 APA bits [7:4] (architected
        algorithm) or API bits [11:8] (implementation-defined algorithm)
        nonzero. Checking API alone would miss APA-only implementations.
        (GPA bits [27:24] / GPI bits [31:28] report generic authentication,
        i.e. PACGA; reported separately, not folded into the address verdict.)
      * FlagM: ID_AA64ISAR0 TS bits [55:52]; 0b0001 = FEAT_FlagM,
        0b0010 = FEAT_FlagM2 (a superset), 0b0000 = absent, others reserved.
    """
    out: Dict[str, dict] = {}

    isar1 = journal.get_int("id_aa64isar1")
    if isar1 is None:
        out["PAC"] = {"present": None, "note": "id_aa64isar1 illisible"}
    else:
        apa = (isar1 >> 4) & 0xF
        api = (isar1 >> 8) & 0xF
        gpa = (isar1 >> 24) & 0xF
        gpi = (isar1 >> 28) & 0xF
        present = bool(apa or api)
        out["PAC"] = {
            "present": present,
            "apa": apa,
            "api": api,
            "generic_present": bool(gpa or gpi),
            "note": (
                "PAC (authentification d'adresse) présent"
                if present
                else "PAC absent : patch des sites PAC requis"
            ),
        }

    isar0 = journal.get_int("id_aa64isar0")
    if isar0 is None:
        out["FlagM"] = {"present": None, "note": "id_aa64isar0 illisible"}
    else:
        ts = (isar0 >> 52) & 0xF
        if ts == 0:
            out["FlagM"] = {
                "present": False,
                "ts": ts,
                "note": "FlagM absent : émulation nécessaire (déjà écrite par Pectin)",
            }
        elif ts == 1:
            out["FlagM"] = {"present": True, "ts": ts, "note": "FlagM présent (TS=0b0001)"}
        elif ts == 2:
            out["FlagM"] = {
                "present": True,
                "ts": ts,
                "note": "FlagM présent (TS=0b0010, FEAT_FlagM2)",
            }
        else:
            out["FlagM"] = {
                "present": None,
                "ts": ts,
                "note": f"TS={ts:#06b} : valeur réservée, présence indéterminée",
            }

    return out


# -------------------------------------------------------------- sample emitter


def emit_sample() -> str:
    """Return a synthetic, clearly-labelled MMAC1 journal for tool testing only.

    The values are NOT measurements from a real CM1406; they exercise the parser
    (spaces in model, two pairs per line, a placeholder hex, END) and let tests
    round-trip without any hardware.
    """
    lines = [
        "MMAC1 stage0",
        "current_el=2",
        "dtb=0x40000000",
        "midr=0x410fd4..",
        "mpidr=0x80000000",
        "id_aa64isar0=0x01011100",
        "id_aa64isar1=0x00000001",
        "id_aa64pfr0=0x11000000",
        "id_aa64pfr1=0x00000000",
        "id_aa64mmfr0=0x00101122",
        "cntfrq=24000000",
        "dt_address_cells=2",
        "dt_size_cells=2",
        "model=Google Tarkin",
        "memory_base=0x40000000 memory_size=0x80000000",
        "irq_controller=arm,gic-v3",
        "uart=16550",
        "uart_base=0x11002000",
        "ramoops=not-found",
        "log_bytes=512",
        "log_overflow=0",
        "END",
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------ CLI


def _print_json(obj: object) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse and grade an MMAC1 stage0 measurement journal."
    )
    parser.add_argument("file", nargs="?", help="path to a captured journal file")
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate required fields and grade gates; exit non-zero on any problem",
    )
    parser.add_argument(
        "--emit",
        action="store_true",
        help="print a synthetic sample journal (tool testing only) and exit",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run internal assertions and exit",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0

    if args.emit:
        sys.stdout.write(emit_sample())
        return 0

    if not args.file:
        parser.error("a journal file is required (or use --emit/--self-test)")

    try:
        text = open(args.file, "r", encoding="utf-8").read()
        journal = parse_journal(text)
    except (JournalError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.check:
        missing = journal.validate()
        gates = decode_gates(journal)
        blocked = [g["gate"] for g in gates.values() if g["verdict"] == "BLOCKED"]
        problems = missing or blocked
        _print_json(
            {
                "valid": not problems,
                "missing_fields": missing,
                "has_end": journal.has_end,
                "gates": gates,
            }
        )
        return 1 if problems else 0

    _print_json(
        {
            "journal": journal.to_dict(),
            "gates": decode_gates(journal),
            "features": decode_features(journal),
        }
    )
    return 0


def _self_test() -> None:
    """Lightweight internal checks so the tool can test itself without pytest."""
    j = parse_journal(emit_sample())
    assert j.tag == "MMAC1" and j.stage == "stage0", j
    assert j.has_end is True
    assert j.get_int("current_el") == 2
    assert j.fields["model"] == "Google Tarkin", j.fields
    assert j.fields["memory_base"] == 0x40000000, j.fields
    assert j.fields["memory_size"] == 0x80000000, j.fields
    # placeholder hex becomes a canonical int-like string
    assert j.fields["midr"] == "0x410fd400", j.fields
    assert j.validate() == [], j.validate()
    gates = decode_gates(j)
    assert gates["V1"]["verdict"] == "FAVORABLE"
    assert gates["V2"]["verdict"] == "FAVORABLE"
    assert gates["V3"]["verdict"] == "FAVORABLE"
    assert gates["V4"]["verdict"] == "UNKNOWN"

    # EL1 only -> PARTIAL
    el1 = emit_sample().replace("current_el=2", "current_el=1")
    assert decode_gates(parse_journal(el1))["V1"]["verdict"] == "PARTIAL"

    # gic-v2 -> PARTIAL
    gic2 = emit_sample().replace("irq_controller=arm,gic-v3", "irq_controller=arm,gic-400")
    assert decode_gates(parse_journal(gic2))["V2"]["verdict"] == "PARTIAL"

    # TGran16 == 0b0000 -> BLOCKED (16 KiB not supported); 0b1111 is reserved -> UNKNOWN
    no16 = emit_sample().replace("id_aa64mmfr0=0x00101122", "id_aa64mmfr0=0x00001122")
    assert decode_gates(parse_journal(no16))["V3"]["verdict"] == "BLOCKED"
    reserved16 = emit_sample().replace("id_aa64mmfr0=0x00101122", "id_aa64mmfr0=0x00f01122")
    assert decode_gates(parse_journal(reserved16))["V3"]["verdict"] == "UNKNOWN"
    lpa216 = emit_sample().replace("id_aa64mmfr0=0x00101122", "id_aa64mmfr0=0x00201122")
    assert decode_gates(parse_journal(lpa216))["V3"]["verdict"] == "FAVORABLE"

    # PAC via APA only (architected algorithm, API=0) must read as present
    apa_only = emit_sample().replace("id_aa64isar1=0x00000001", "id_aa64isar1=0x00000010")
    assert decode_features(parse_journal(apa_only))["PAC"]["present"] is True

    # malformed header
    try:
        parse_journal("not a journal\ncurrent_el=2\n")
        raise AssertionError("expected JournalError")
    except JournalError:
        pass

    # no END marker is tolerated, has_end False
    no_end = emit_sample().replace("\nEND\n", "\n")
    assert parse_journal(no_end).has_end is False

    # ramoops/pstore capture: lone "MMAC1" magic before the real header
    ramoops = "MMAC1\n" + emit_sample()
    jr = parse_journal(ramoops)
    assert jr.tag == "MMAC1" and jr.stage == "stage0", jr
    assert jr.preamble_lines == ["MMAC1"], jr
    assert jr.get_int("current_el") == 2

    # docs/ARCHITECTURE.md S4 header variant: key=value tokens, no stage word
    arch = emit_sample().replace(
        "MMAC1 stage0", "MMAC1 build=abc123 at=2026-12-28T00:00:00Z board=google,tarkin"
    )
    ja = parse_journal(arch)
    assert ja.tag == "MMAC1" and ja.stage == "", ja
    assert ja.fields["build"] == "abc123", ja.fields
    assert ja.fields["board"] == "google,tarkin", ja.fields
    assert ja.get_int("current_el") == 2

    # combined header: stage word plus key=value tokens
    both = emit_sample().replace("MMAC1 stage0", "MMAC1 stage0 build=abc123")
    jb = parse_journal(both)
    assert jb.stage == "stage0" and jb.fields["build"] == "abc123", jb

    # stage0's real one-pair-per-line emission, 16-hex-digit values
    real = (
        "MMAC1 stage0\ncurrent_el=2\ndtb=0x0000000040080000\n"
        "midr=0x00000000410fd401\nid_aa64mmfr0=0x0000000000101122\n"
        "cntfrq=24000000\nirq_controller=arm,gic-v3\nlog_bytes=512\n"
        "log_overflow=0\nEND\n"
    )
    jreal = parse_journal(real)
    assert jreal.get_int("midr") == 0x410FD401, jreal.fields
    assert decode_gates(jreal)["V3"]["verdict"] == "FAVORABLE"
    missing = jreal.validate()
    assert "mpidr" in missing and "current_el" not in missing, missing


if __name__ == "__main__":
    raise SystemExit(main())
