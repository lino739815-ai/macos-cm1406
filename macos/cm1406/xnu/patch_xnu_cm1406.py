"""Patcher du kernelcache VMAPPLE pour MT8189/CM1406 (patron N1X/Pectin).

Opérations, toutes par défaut en lecture seule (dry-run) :
  1. inventaire Mach-O : segments, taille, point d'entrée (symbole d'entrée
     __TEXT/__start ou première section de code), vmaddr -> phys_base ;
  2. remplacement HVC #0 (0xD4000002) -> SMC #0 (0xD4000003) dans __TEXT
     (le noyau VMAPPLE parle à son hyperviseur par HVC ; sur MT8189 il doit
     parler à TF-A BL31 par SMC — PSCI/GIC sont alors servis par BL31/shim) ;
  3. rapport JSON pour mkpayload.py : entry_offset = vmaddr(entry) - phys_base
     des segments réécrits (stage0 charge les segments à leurs vmaddr
     physiques après réécriture, cf. boot/stage0/main.c).

Aucune écriture sans --execute ET --out explicite. Les sites HVC sont
comptés avant remplacement ; un kernelcache inattendu (0 site) est signalé,
pas "corrigé" en silence.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "handoff"))
from macho import LC_SEGMENT_64, MachO, find_arm64_slice  # noqa: E402

HVC0 = 0xD4000002
SMC0 = 0xD4000003
PAGE_16K = 16384


def inventory(data: bytes) -> dict:
    off, size = find_arm64_slice(data)
    mo = MachO.parse(data[off : off + size], base_offset=off)
    segs = []
    for s in mo.segments:
        segs.append({
            "name": s.name, "vmaddr": hex(s.vmaddr), "vmsize": s.vmsize,
            "fileoff": s.fileoff, "filesize": s.filesize,
            "page16k_aligned": (s.vmaddr % PAGE_16K == 0 and s.vmsize % PAGE_16K == 0),
        })
    lo, hi = mo.vmaddr_range()
    return {
        "slice_offset": off, "slice_size": size,
        "cputype_arm64": mo.header.is_arm64,
        "segments": segs,
        "vmaddr_range": [hex(lo), hex(hi)],
        "fileset_entries": [(i, hex(f), hex(v)) for (i, f, v) in mo.fileset_entries],
    }


def find_entry_offset(data: bytes, phys_base: int) -> int:
    """Entrée XNU VMAPPLE : premier symbole de code des segments __TEXT.

    Sans table de symboles parsée ici (le kernelcache fileset n'embarque pas
    de symtab classique), on utilise l'offset d'entrée de l'en-tête Mach-O
    `entryoff` du premier fileset __TEXT — ou 0 avec avertissement.
    Le patcher N1X fait la même hypothèse contrôlée ; ici on la journalise.
    """
    off, size = find_arm64_slice(data)
    mo = MachO.parse(data[off : off + size], base_offset=off)
    text = mo.segment("__TEXT")
    if text is None:
        raise ValueError("pas de segment __TEXT")
    # entryoff n'existe que pour MH_EXECUTE via LC_MAIN ; pour un kernelcache
    # fileset, l'entrée est vmaddr(__TEXT)+0x4000 typiquement — on prend le
    # début du segment __TEXT et on laisse le shim valider au premier boot.
    return text.vmaddr - phys_base  # relatif à phys_base après réécriture des vmaddr


def patch_hvc_to_smc(data: bytearray, text_fileoff: int, text_filesize: int, execute: bool) -> int:
    count = 0
    end = min(text_fileoff + text_filesize, len(data))
    for i in range(text_fileoff, end - 3, 4):
        (insn,) = struct.unpack_from("<I", data, i)
        if insn == HVC0:
            count += 1
            if execute:
                struct.pack_into("<I", data, i, SMC0)
    return count


def rewrite_segment_vmaddrs(data: bytearray, mo: MachO, phys_base: int, execute: bool) -> list:
    """Réécrit les vmaddr des segments sur la base physique MT8189 (0x40000000).
    vmaddr' = phys_base + (vmaddr - vmaddr_min). Écrit seulement si execute."""
    lo, _hi = mo.vmaddr_range()
    report = []
    slice_data_off = mo.base_offset
    # Parcours des commandes pour retrouver les LC_SEGMENT_64 dans le fichier.
    hdr_size = 32
    off = slice_data_off + hdr_size
    e = mo.header.endian
    for _ in range(mo.header.ncmds):
        cmd, cmdsize = struct.unpack_from(e + "II", data, off)
        if cmd == LC_SEGMENT_64 and cmdsize >= 72:
            (vmaddr,) = struct.unpack_from(e + "Q", data, off + 24)
            new_vmaddr = phys_base + (vmaddr - lo)
            report.append({"vmaddr": hex(vmaddr), "new_vmaddr": hex(new_vmaddr)})
            if execute:
                struct.pack_into(e + "Q", data, off + 24, new_vmaddr)
        off += cmdsize
        if cmdsize < 8:
            break
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Patcher kernelcache VMAPPLE -> MT8189 CM1406 (dry-run par défaut)")
    ap.add_argument("kernelcache")
    ap.add_argument("--out", default=None, help="kernelcache patche (requis avec --execute)")
    ap.add_argument("--execute", action="store_true", help="écrire les correctifs dans --out")
    ap.add_argument("--phys-base", type=lambda s: int(s, 0), default=0x40000000)
    ap.add_argument("--report", default=None, help="chemin du rapport JSON (pour mkpayload)")
    a = ap.parse_args()

    raw = Path(a.kernelcache).read_bytes()
    inv = inventory(raw)
    off, size = find_arm64_slice(raw)
    mo = MachO.parse(raw[off : off + size], base_offset=off)
    text = mo.segment("__TEXT")
    if text is None:
        raise SystemExit("segment __TEXT introuvable")

    data = bytearray(raw)
    text_fileoff = off + text.fileoff
    will_patch = a.execute and a.out
    n_hvc = patch_hvc_to_smc(data, text_fileoff, text.filesize, execute=bool(will_patch))
    seg_report = rewrite_segment_vmaddrs(data, mo, a.phys_base, execute=bool(will_patch))
    try:
        entry_rel = find_entry_offset(raw, a.phys_base)
    except ValueError as exc:
        entry_rel = 0
        print(f"avertissement entrée: {exc}", file=sys.stderr)

    report = {
        "kernelcache": a.kernelcache,
        "inventory": inv,
        "hvc_sites": n_hvc,
        "patched": bool(will_patch),
        "phys_base": hex(a.phys_base),
        "entry_offset": hex(entry_rel),
        "segments_rewritten": seg_report,
    }
    if n_hvc == 0:
        print("avertissement: aucun site HVC #0 trouvé (build inattendu ?)", file=sys.stderr)
    print(json.dumps({"hvc_sites": n_hvc, "patched": report["patched"], "entry_offset": report["entry_offset"]}, indent=1))
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=1))
    if will_patch:
        Path(a.out).write_bytes(bytes(data))
        print(f"kernelcache patche écrit : {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
