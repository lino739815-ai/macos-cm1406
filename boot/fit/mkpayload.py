"""Assemble le payload depthcharge : stage0.bin + bundle (kernelcache patche + ADT + boot_args).

Format du bundle (repris à l'identique par boot/stage0/main.c, struct cm1406_bundle_hdr) :
  +0x00 u64 magic "CM14PLD1" (LE 0x31444C504D34334D)
  +0x08 u64 entry_offset   (depuis phys_base, écrit par le patcher XNU)
  +0x10 u64 phys_base      (0x40000000 sur MT8189)
  +0x18 u64 kernelcache_off/size, +0x28 adt_off/size, +0x38 boot_args_off/size
       (décalages relatifs au début du bundle, alignés 8)
  +0x48 u8  sha256[32]      sur kernelcache || adt || boot_args
  +0x68 u32 flags           (bit0 = saut XNU autorisé)
  +0x6C u32 reserved
  taille d'en-tête : 112 octets.

Sans --kernelcache : mode sonde (stage0 seul, aucun bundle) — c'est le build
par défaut du dépôt, le seul livrable vérifiable sans matériel.
"""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

BUNDLE_MAGIC = 0x31444C504D34334D
BUNDLE_HDR_SIZE = 112
FLAG_JUMP_XNU = 1


def _align8(x: int) -> int:
    return (x + 7) & ~7


def make_bundle(kernelcache: bytes, adt: bytes, boot_args: bytes,
                entry_offset: int, phys_base: int = 0x40000000,
                allow_jump: bool = False) -> bytes:
    off = BUNDLE_HDR_SIZE
    kc_off = off; off += len(kernelcache)
    adt_off = _align8(off); off = adt_off + len(adt)
    ba_off = _align8(off); off = ba_off + len(boot_args)
    digest = hashlib.sha256(kernelcache + adt + boot_args).digest()
    hdr = struct.pack(
        "<QQQQQQQQQ32sII",
        BUNDLE_MAGIC, entry_offset, phys_base,
        kc_off, len(kernelcache), adt_off, len(adt), ba_off, len(boot_args),
        digest, FLAG_JUMP_XNU if allow_jump else 0, 0,
    )
    assert len(hdr) == BUNDLE_HDR_SIZE, len(hdr)
    out = bytearray(hdr + kernelcache)
    out += b"\x00" * (adt_off - len(out))
    out += adt
    out += b"\x00" * (ba_off - len(out))
    out += boot_args
    return bytes(out)


def assemble(stage0_image: bytes, bundle: bytes | None) -> bytes:
    if bundle is None:
        return stage0_image
    pad = _align8(len(stage0_image)) - len(stage0_image)
    out = bytearray(stage0_image + b"\x00" * pad + bundle)
    # depthcharge copie image_size octets du nœud kernel du FIT : l'en-tête
    # arm64 doit couvrir stage0 + bundle, pas le seul stage0.
    if len(out) >= 64 and bytes(out[56:60]) == b"\x41\x52\x4d\x64":
        struct.pack_into("<Q", out, 16, len(out))
    return bytes(out)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Payload depthcharge CM1406 (stage0 [+ bundle XNU])")
    ap.add_argument("--stage0", required=True, help="stage0.bin (Image arm64)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--kernelcache", default=None, help="kernelcache VMAPPLE patche (xnu/patch_xnu_cm1406.py)")
    ap.add_argument("--adt", default=None)
    ap.add_argument("--boot-args", default=None)
    ap.add_argument("--entry-offset", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--phys-base", type=lambda s: int(s, 0), default=0x40000000)
    ap.add_argument("--allow-jump", action="store_true", help="autoriser le saut EL1->XNU dans stage0 (défaut: sonde)")
    a = ap.parse_args()

    stage0 = Path(a.stage0).read_bytes()
    bundle = None
    if a.kernelcache:
        if not (a.adt and a.boot_args):
            raise SystemExit("--adt et --boot-args sont requis avec --kernelcache")
        bundle = make_bundle(
            Path(a.kernelcache).read_bytes(), Path(a.adt).read_bytes(), Path(a.boot_args).read_bytes(),
            entry_offset=a.entry_offset, phys_base=a.phys_base, allow_jump=a.allow_jump,
        )
    out = assemble(stage0, bundle)
    Path(a.out).write_bytes(out)
    mode = "bundle XNU (saut %s)" % ("autorisé" if a.allow_jump else "interdit") if bundle else "sonde seule"
    print(f"payload écrit : {a.out} ({len(out)} octets, {mode})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
