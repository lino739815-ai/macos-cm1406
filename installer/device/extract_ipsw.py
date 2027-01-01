#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extrait le kernelcache d'un IPSW macOS (archive ZIP) téléchargé.

Recherche les entrées du ZIP dont le nom contient « kernelcache » et
extrait la plus grosse vers <dest>/kernelcache.bin (+ .sha256).
Limite v1 assumée : les IPSW où le kernelcache n'apparaît qu'à l'intérieur
des images DMG scellées chiffrées ne sont pas déballés ici (extraction
manuelle requise — voir docs/INSTALLER_DEVICE.md). Aucune écriture hors du
dossier de destination ; lecture seule de l'IPSW.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print("usage: extract_ipsw.py <macos.ipsw> <dossier-destination>", file=sys.stderr)
        return 2
    ipsw = Path(argv[0])
    dest = Path(argv[1])
    if not zipfile.is_zipfile(ipsw):
        print(f"REFUS: {ipsw} n'est pas une archive ZIP (IPSW corrompu ou URL erronée ?)", file=sys.stderr)
        return 1
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ipsw) as z:
        cands = [(i.file_size, i.filename) for i in z.infolist()
                 if "kernelcache" in i.filename.lower()]
        if not cands:
            print("REFUS: aucun kernelcache au niveau ZIP de cet IPSW.", file=sys.stderr)
            print("       Sur les IPSW récents, il peut être enfermé dans les images .dmg :", file=sys.stderr)
            print("       extrais-le sur l'hôte (--with-mac-bundle) — voir docs/INSTALLER_DEVICE.md.", file=sys.stderr)
            return 1
        cands.sort(reverse=True)
        size, name = cands[0]
        print(f"kernelcache trouvé : {name} ({size} octets)")
        blob = z.read(name)
    out = dest / "kernelcache.bin"
    out.write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    (dest / "kernelcache.bin.sha256").write_text(f"{digest}  kernelcache.bin\n")
    print(f"extrait -> {out} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
