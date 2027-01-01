"""Signature vboot2 du payload FIT (optionnelle mais recommandée).

depthcharge accepte, en mode développeur :
  - un payload non signé si `dev_boot_signed_only=0` (chemin par défaut du dépôt) ;
  - un payload signé avec la clé développeur (futility) — plus sûr, et compatible
    avec `dev_boot_signed_only=1`.

Ce script délègue à `futility` (outil ChromeOS standard) s'il est présent et
qu'un jeu de clés développeur est fourni via --keyblock/--signkey (générés une
fois par `futility vbutil_key --genkey` côté utilisateur, HORS dépôt).
Sans futility/clés : avertissement explicite et copie non signée — jamais de
silence, jamais de fausse signature.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def sign(fit_in: str, out_in: str, keyblock: str | None, signkey: str | None, futility: str | None = "futility") -> tuple:
    exe = shutil.which(futility) if futility else None
    if exe and keyblock and signkey and Path(keyblock).exists() and Path(signkey).exists():
        # Blob noyau ChromeOS : header vboot + FIT en corps.
        cmd = [exe, "vbutil_kernel", "--pack", out_in,
               "--keyblock", keyblock, "--signkey", signkey,
               "--version", "1", "--vboot-version", "2",
               "--bootloader", fit_in, "--config", ""]
        # NB: vbutil_kernel attend un bootloader arm64 Image ; notre FIT est
        # passé via --bootloader uniquement si l'utilisateur a un firmware
        # depthcharge le supportant. En cas d'échec on retombe, bruyamment,
        # sur le chemin non signé.
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode == 0 and Path(out_in).exists():
            return ("signed", out_in)
        print("futility a échoué (%s) ; repli sur le payload NON signé." % (r.stderr.strip()[:200] or r.stdout.strip()[:200]), file=sys.stderr)
    print("AVERTISSEMENT: payload non signé. Boot via crossystem dev_boot_signed_only=0 requis.", file=sys.stderr)
    shutil.copyfile(fit_in, out_in)
    return ("unsigned", out_in)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Signature vboot2 (futility) du payload FIT CM1406")
    ap.add_argument("--fit", required=True, help="image FIT construite par boot/fit/mk_fit.py")
    ap.add_argument("--out", required=True)
    ap.add_argument("--keyblock", default=None)
    ap.add_argument("--signkey", default=None)
    a = ap.parse_args()
    mode, out = sign(a.fit, a.out, a.keyblock, a.signkey)
    print(f"{mode}: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
