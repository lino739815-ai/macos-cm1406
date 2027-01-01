"""Génère docs/HARDWARE_MATRIX.md depuis hardware/compatibility.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    data = json.loads((ROOT / "hardware" / "compatibility.json").read_text())
    lines = [
        "# HARDWARE_MATRIX — CM1406 / google,tarkin (généré, ne pas éditer à la main)",
        "",
        f"Modèle : {data['model']} — SoC : {data['soc']} — carte : `{data['board']}`",
        "",
        "> Source des données : `hardware/compatibility.json`, alimenté par les DTS amont",
        "> (voir `docs/HARDWARE.md`). Régénérez : `python3 scripts/gen_matrix.py`.",
        "",
        "| Composant | Matériel | Registre | IRQ | Pilote macOS | État | Confiance |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in data["components"]:
        lines.append(
            f"| **{c['name']}** | {c['hardware']} | `{c.get('reg','')}` | {c.get('irq','')} "
            f"| {c.get('macos_driver','')} | `{c['status']}` | {c.get('confidence','')} |"
        )
    out = ROOT / "docs" / "HARDWARE_MATRIX.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"matrice écrite : {out} ({len(data['components'])} composants)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
