#!/usr/bin/env python3
"""Generate the hardware matrix table from hardware/compatibility.json.

The table is written between the markers in docs/HARDWARE.md so that the
document and the machine-readable data can never drift apart (checked by
tests/test_matrix.py).

Usage:
    python3 scripts/gen_matrix.py            # rewrite the block
    python3 scripts/gen_matrix.py --check    # exit 1 if the block is stale
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "hardware" / "compatibility.json"
DOC = ROOT / "docs" / "HARDWARE.md"

BEGIN = "<!-- BEGIN GENERATED: hardware-matrix -->"
END = "<!-- END GENERATED: hardware-matrix -->"


def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def validate(data: dict) -> list[str]:
    """Return a list of human-readable schema problems (empty when valid)."""
    problems: list[str] = []
    allowed = set(data.get("allowed_status", []))
    if not allowed:
        problems.append("allowed_status is missing")
    seen: set[str] = set()
    for comp in data.get("components", []):
        for field in ("id", "name", "hardware", "status", "confidence", "source"):
            if not comp.get(field):
                problems.append(f"{comp.get('id', '?')}: missing field {field}")
        if comp.get("status") not in allowed:
            problems.append(f"{comp.get('id', '?')}: status {comp.get('status')!r} not allowed")
        if comp.get("id") in seen:
            problems.append(f"{comp.get('id')}: duplicate id")
        seen.add(comp.get("id"))
        if comp.get("status") == "WORKING" and not comp.get("proof"):
            problems.append(f"{comp.get('id')}: WORKING requires a 'proof' field")
    return problems


def render(data: dict) -> str:
    lines = [
        "| Composant | Matériel | Contrôleur | Pilote Linux | Pilote macOS | État | Confiance |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in data["components"]:
        lines.append(
            "| **{name}** | {hw} | {ctl} | {lin} | {mac} | `{status}` | {conf} |".format(
                name=c["name"],
                hw=c["hardware"],
                ctl=c.get("controller", "—"),
                lin=c.get("linux_driver", "—"),
                mac=c.get("macos_driver", "—"),
                status=c["status"],
                conf=c.get("confidence", "INCONNU"),
            )
        )
    lines.append("")
    lines.append(
        "> Table générée depuis `hardware/compatibility.json` par `scripts/gen_matrix.py`. "
        "Ne pas éditer à la main : modifier le JSON puis régénérer."
    )
    return "\n".join(lines)


def splice(doc: str, table: str) -> str:
    if BEGIN not in doc or END not in doc:
        raise SystemExit(f"{DOC} must contain the markers {BEGIN} / {END}")
    head, rest = doc.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    return f"{head}{BEGIN}\n{table}\n{END}{tail}"


def main(argv: list[str]) -> int:
    data = load()
    problems = validate(data)
    if problems:
        for p in problems:
            print(f"compatibility.json: {p}", file=sys.stderr)
        return 1

    table = render(data)
    current = DOC.read_text(encoding="utf-8")
    updated = splice(current, table)

    if "--check" in argv:
        if updated != current:
            print("docs/HARDWARE.md is stale: run scripts/gen_matrix.py", file=sys.stderr)
            return 1
        print("hardware matrix: up to date")
        return 0

    if updated != current:
        DOC.write_text(updated, encoding="utf-8")
        print(f"updated {DOC.relative_to(ROOT)}")
    else:
        print("hardware matrix: unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
