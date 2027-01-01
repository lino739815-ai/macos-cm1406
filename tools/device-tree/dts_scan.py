"""Scanne un ou plusieurs fichiers DTS (sources amont) et produit un inventaire JSON
des nœuds intéressants : étiquette, nom, compatible, reg[0], interrupts, status.

Lecture seule, aucune dépendance : expressions rationnelles ligne à ligne.
Les valeurs produites alimentent hardware/compatibility.json et les tests —
elles héritent donc des adresses réelles des DTS, pas d'inventions.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NODE_RE = re.compile(r'^\s*(?:([A-Za-z0-9_(),\-]+)\s*:\s*)?([A-Za-z0-9_(),\-]+(?:@[0-9a-fA-F]+)?)\s*\{')
COMPAT_RE = re.compile(r'compatible\s*=\s*"([^"]+)"')
REG_RE = re.compile(r'reg\s*=\s*<([^>]+)>', re.S)
IRQ_RE = re.compile(r'(?:interrupts|interrupts-extended)\s*=\s*<([^>]{0,200})>', re.S)
STATUS_RE = re.compile(r'status\s*=\s*"([^"]+)"')


def scan_file(path: str) -> list:
    text = Path(path).read_text(errors="replace")
    lines = text.splitlines()
    nodes = []
    for idx, line in enumerate(lines):
        m = NODE_RE.match(line)
        if not m or line.strip().startswith("//"):
            continue
        label = m.group(1) or ""
        name = m.group(2)
        # Bloc jusqu'à l'accolade fermante au même niveau (approx. : 60 lignes max, premier "};" au niveau 0)
        depth = 0
        body_lines = []
        for j in range(idx, min(idx + 80, len(lines))):
            l2 = lines[j]
            depth += l2.count("{") - l2.count("}")
            if j > idx:
                body_lines.append(l2)
            if depth <= 0 and j > idx:
                break
        body = "\n".join(body_lines)
        compat = COMPAT_RE.search(body)
        reg = REG_RE.search(body)
        irq = IRQ_RE.search(body)
        status = STATUS_RE.search(body)
        nodes.append({
            "file": Path(path).name,
            "line": idx + 1,
            "label": label,
            "name": name,
            "compatible": compat.group(1) if compat else "",
            "reg_first": " ".join(reg.group(1).split())[:80] if reg else "",
            "interrupts_first": " ".join(irq.group(1).split())[:80] if irq else "",
            "status": status.group(1) if status else "",
        })
    return nodes


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: dts_scan.py <fichier.dts|dtsi>...", file=sys.stderr)
        return 2
    all_nodes = []
    for p in argv:
        all_nodes.extend(scan_file(p))
    # Filtre : seuls les nœuds avec compatible ou reg nous intéressent pour l'inventaire
    interesting = [n for n in all_nodes if n["compatible"] or n["reg_first"]]
    print(json.dumps(interesting, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
