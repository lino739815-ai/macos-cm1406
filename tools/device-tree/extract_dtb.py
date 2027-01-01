"""Extrait les DTB d'une image ChromeOS (recovery TARKIN) ou d'un kernel Image.

Lecture seule : scanne les signatures FDT plausibles (find_dtbs) et écrit
chaque DTB candidat validé par le parseur. Aucune écriture sur l'image source.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fdt import find_dtbs, parse_dtb  # noqa: E402


def extract(image_path: str, out_dir: str) -> list:
    data = Path(image_path).read_bytes()
    candidates = find_dtbs(data)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for i, (off, total) in enumerate(candidates):
        blob = data[off : off + total]
        try:
            root = parse_dtb(blob)
        except Exception:
            continue
        model = root.prop_str("model") or "inconnu"
        compat = root.prop_str("compatible")
        if "tarkin" not in model.lower() and "tarkin" not in compat.lower() and written:
            # Garder le premier DTB valide même s'il n'est pas Tarkin, signaler les autres.
            pass
        p = out / f"dtb-{i}-0x{off:x}.dtb"
        p.write_bytes(blob)
        written.append((str(p), model, compat, off))
    return written


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Extraire les DTB d'une image ChromeOS (lecture seule)")
    ap.add_argument("image")
    ap.add_argument("--out", default="dtb")
    a = ap.parse_args()
    res = extract(a.image, a.out)
    for path, model, compat, off in res:
        print(f"{path}  offset=0x{off:x} model={model!r} compatible={compat!r}")
    if not res:
        print("aucun DTB valide trouvé")
        raise SystemExit(1)
