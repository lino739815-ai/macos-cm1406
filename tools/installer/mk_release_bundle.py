#!/usr/bin/env python3
"""Assemble a J1 boot-test release bundle (host-side,unsigned by construction).

Status: DEVELOPMENT [EXPÉRIMENTAL]. The bundle contains everything a tester
needs to attempt the J1 boot experiment on a CM1406, and nothing is bootable
as-is:

* ``usb-template.img.xz`` -- raw USB image (ChromeOS GPT layout) with an
  empty kernel partition, compressed (sparse zeros compress to almost
  nothing). Flashing it alone boots nothing.
* ``stage0.itb`` (only with --payload) -- unsigned FIT holding the payload
  and a DTB. If no --dtb is given, the DTB is a SYNTHETIC minimal tree
  labelled as such: stage0 will still log the CPU registers (V1, V3-CPU,
  PAC, FlagM) but every DT-derived field will read not-found. A real
  google,tarkin DTB (--dtb, extracted with tools/device-tree/extract_dtb.py)
  gives the full journal.
* ``SHA256SUMS`` and ``RELEASE_NOTES.md`` (status, warnings, next steps).

Signing can only happen on the target machine (ChromeOS devkeys):
tools/installer/sign-kernel.sh. See docs/PROTOCOLE_TEST_USB.md for the full
tester procedure. This tool writes regular files under the output directory
only; it never touches a device.
"""

from __future__ import annotations

import argparse
import hashlib
import lzma
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mk_fit  # noqa: E402
import mk_usb_image  # noqa: E402


def synthetic_dtb() -> bytes:
    """Minimal valid DTB for structure-only boot tests. Clearly labelled.

    The root compatible is the board string "google,tarkin" on purpose:
    depthcharge board matching keys off it, so a synthetic tree must carry
    it to be considered at all — the tree itself stays synthetic/minimal
    (see the model string, and docs).
    """
    return mk_fit.build_fdt({
        "name": "",
        "props": {
            "model": "SYNTHETIC J1 TEST DTB - NOT google,tarkin",
            "compatible": ["google,tarkin"],
            "#address-cells": ("u32", [2]),
            "#size-cells": ("u32", [2]),
        },
        "children": [],
    })


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compress_xz(src: Path, dst: Path) -> None:
    with open(src, "rb") as fin, lzma.open(dst, "wb", preset=6) as fout:
        for chunk in iter(lambda: fin.read(1024 * 1024), b""):
            fout.write(chunk)


def _release_notes(files: Dict[str, str], payload_sha: Optional[str],
                   synthetic: bool) -> str:
    lines = [
        "# Kit de test J1 — boot stage0 sur CM1406 (NON SIGNÉ)",
        "",
        "Bundle de test du jalon J1 (`docs/ROADMAP.md`) : vérifier si depthcharge",
        "accepte notre payload non-Linux et mesurer les registres CPU (V1, V3-CPU,",
        "PAC, FlagM). Protocole complet : `docs/PROTOCOLE_TEST_USB.md` du dépôt.",
        "",
        "## Contenu",
        "",
    ]
    for name, digest in sorted(files.items()):
        lines.append(f"- `{name}` — sha256 `{digest}`")
    lines += [
        "",
        "## Avertissements (à lire avant tout flash)",
        "",
        "- **Rien dans ce bundle ne boote tel quel.** Le FIT est non signé et le",
        "  gabarit USB a une partition noyau vide. La signature se fait **sur le",
        "  CM1406** en mode développeur (`tools/installer/sign-kernel.sh`), puis",
        "  l'image USB est recomposée avec le blob signé (`mk_usb_image.py`).",
        "- Flash uniquement sur une **clé USB externe dédiée** (données effacées).",
        "  Jamais l'eMMC (`mmcblk0`) ni un disque système.",
        "- Aucune écriture firmware n'est requise ni autorisée ; retour arrière :",
        "  `crossystem dev_boot_usb=0 dev_boot_signed_only=1` en fin d'essai.",
    ]
    if payload_sha:
        lines += [
            "",
            f"Payload stage0 compilé sur hôte (zig cc, aarch64-freestanding),",
            f"jamais exécuté sur machine. SHA-256 du payload : `{payload_sha}`.",
        ]
    if synthetic:
        lines += [
            "",
            "**DTB synthétique** : l'arbre embarqué dans le FIT est un arbre minimal",
            "étiqueté SYNTHETIC, pas le vrai `google,tarkin`. Les registres CPU seront",
            "journalisés ; les champs issus du DT (`memory`, `irq_controller`, UART…)",
            "vaudront `not-found`. Pour le journal complet, reconstruire le FIT avec",
            "un vrai DTB extrait (`tools/device-tree/extract_dtb.py`) — voir le protocole.",
        ]
    lines += [
        "",
        "## Vérification des fichiers",
        "",
        "```sh",
        "sha256sum -c SHA256SUMS",
        "```",
        "",
    ]
    return "\n".join(lines)


def build_bundle(out_dir: Path, payload: Optional[Path] = None,
                 dtb: Optional[Path] = None, size_mib: int = 256,
                 force: bool = False) -> Dict[str, object]:
    """Write the bundle into out_dir. Returns a summary dict."""
    if str(out_dir).startswith("/dev/"):
        raise mk_usb_image.ImageError(f"refusing device path as bundle dir: {out_dir}")
    if out_dir.exists() and any(out_dir.iterdir()) and not force:
        raise mk_usb_image.ImageError(
            f"{out_dir} is not empty (use --force to rebuild the bundle there)")
    out_dir.mkdir(parents=True, exist_ok=True)

    files: Dict[str, str] = {}

    # 1. USB template image (empty kernel partition), xz-compressed.
    img_path = out_dir / "usb-template.img"
    mk_usb_image.build_image(
        img_path, size_mib * 1024 * 1024 // mk_usb_image.SECTOR, force=force)
    xz_path = out_dir / "usb-template.img.xz"
    _compress_xz(img_path, xz_path)
    img_path.unlink()
    (out_dir / "usb-template.img.sha256").unlink(missing_ok=True)
    files[xz_path.name] = _sha256(xz_path)

    # 2. Optional FIT with the payload.
    payload_sha: Optional[str] = None
    synthetic = False
    if payload is not None:
        payload_sha = _sha256(payload)
        if dtb is None:
            synthetic = True
            tmp_dtb = tempfile.NamedTemporaryFile(
                suffix=".dtb", delete=False)
            tmp_dtb.write(synthetic_dtb())
            tmp_dtb.close()
            dtb_path = Path(tmp_dtb.name)
            try:
                mk_fit.build_fit(out_dir / "stage0.itb", payload, dtb_path,
                                 force=force)
            finally:
                dtb_path.unlink(missing_ok=True)
        else:
            mk_fit.build_fit(out_dir / "stage0.itb", payload, dtb, force=force)
        (out_dir / "stage0.itb.sha256").unlink(missing_ok=True)
        files["stage0.itb"] = _sha256(out_dir / "stage0.itb")

    # 3. Checksums + human notes (notes last: it contains the hashes).
    sums = "".join(f"{digest}  {name}\n" for name, digest in sorted(files.items()))
    (out_dir / "SHA256SUMS").write_text(sums, encoding="utf-8")
    (out_dir / "RELEASE_NOTES.md").write_text(
        _release_notes(files, payload_sha, synthetic), encoding="utf-8")

    return {
        "out_dir": str(out_dir),
        "files": files,
        "payload_sha256": payload_sha,
        "synthetic_dtb": synthetic,
    }


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        payload = d / "payload.bin"
        payload.write_bytes(b"SELFTEST-PAYLOAD")
        summary = build_bundle(d / "bundle", payload=payload, size_mib=80)
        assert summary["synthetic_dtb"] is True
        bd = Path(summary["out_dir"])  # type: ignore[arg-type]
        for name in ("usb-template.img.xz", "stage0.itb",
                     "SHA256SUMS", "RELEASE_NOTES.md"):
            assert (bd / name).is_file(), name
        notes = (bd / "RELEASE_NOTES.md").read_text(encoding="utf-8")
        assert "NON SIGNÉ" in notes and "synthétique" in notes


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assemble an unsigned J1 boot-test release bundle "
                    "(template USB image + optional FIT + checksums + notes).")
    parser.add_argument("--out-dir", default="dist/cm1406-j1-boottest",
                        help="bundle directory (default dist/cm1406-j1-boottest)")
    parser.add_argument("--payload", help="compiled stage0.bin to embed in the FIT")
    parser.add_argument("--dtb", help="real google,tarkin DTB (default: labelled "
                                      "synthetic minimal DTB)")
    parser.add_argument("--size-mib", type=int, default=256,
                        help="template USB image size in MiB (default 256; "
                             "compressed, so the .xz stays tiny)")
    parser.add_argument("--force", action="store_true",
                        help="rebuild into a non-empty --out-dir")
    parser.add_argument("--self-test", action="store_true",
                        help="run internal assertions and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0

    try:
        summary = build_bundle(
            Path(args.out_dir),
            payload=Path(args.payload) if args.payload else None,
            dtb=Path(args.dtb) if args.dtb else None,
            size_mib=args.size_mib,
            force=args.force,
        )
    except (mk_usb_image.ImageError, mk_fit.FitError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"bundle: {summary['out_dir']}")
    for name, digest in sorted(summary["files"].items()):  # type: ignore[union-attr]
        print(f"  {name}  sha256={digest}")
    if summary["payload_sha256"]:
        print(f"  payload sha256={summary['payload_sha256']} "
              f"(synthetic_dtb={summary['synthetic_dtb']})")
    print("WARNING: unsigned bundle -- nothing boots as-is. Signing happens "
          "on the CM1406 (sign-kernel.sh). See RELEASE_NOTES.md in the bundle.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
