"""Construit l'image USB CM1406 (GPT ChromeOS) : KERN-A = vblock stage0 (FIT encapsulé, format exigé par depthcharge), CM1406DATA = tar.gz système.

Usage (hôte Linux/macOS/Windows, Python 3 stdlib) :
  python3 installer/tools/make_usb.py --fit payload.fit --out cm1406-usb.img --data installer/stage2/system.tar.gz

L'image est ensuite écrite sur une clé USB externe par l'utilisateur
(balenaEtcher/Rufus/dd) — ce script n'écrit JAMAIS directement sur un périphérique.
Boot : mode développeur ChromeOS, crossystem dev_boot_usb=1 dev_boot_signed_only=0
(ou payload signé via sign_payload.py), clé branchée, Ctrl+U au démarrage.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gpt import DATA_TYPE_GUID, KERN_TYPE_GUID, SECTOR, build_gpt_image  # noqa: E402

KERN_FIRST = 8192            # après les 4 Mio d'en-tête GPT/réserve
KERN_SECTORS = 262144        # 128 Mio : FIT stage0 (+bundle XNU futur)
DATA_SECTORS_MIN = 65536     # 32 Mio minimum pour CM1406DATA


def build(fit_path: str, out_path: str, data_path: str | None = None, size_mib: int = 512) -> dict:
    fit = Path(fit_path).read_bytes()
    if len(fit) > KERN_SECTORS * SECTOR:
        raise SystemExit(f"FIT trop grand ({len(fit)} octets > {KERN_SECTORS*SECTOR})")
    total_sectors = size_mib * 1024 * 1024 // SECTOR
    kern_last = KERN_FIRST + KERN_SECTORS
    data_first = kern_last
    data_size = total_sectors - data_first - 4096
    if data_size < DATA_SECTORS_MIN:
        raise SystemExit(f"image trop petite : {size_mib} Mio (minimum ~{ (data_first+DATA_SECTORS_MIN)*SECTOR//1024//1024 } Mio)")
    data_blob = Path(data_path).read_bytes() if data_path else b""
    if len(data_blob) > data_size * SECTOR:
        raise SystemExit("archive système trop grande pour CM1406DATA")

    parts = [(KERN_TYPE_GUID, "KERN-A", KERN_FIRST, KERN_SECTORS),
             (DATA_TYPE_GUID, "CM1406DATA", data_first, data_size)]
    img = bytearray(build_gpt_image(total_sectors, parts))
    img[KERN_FIRST * SECTOR : KERN_FIRST * SECTOR + len(fit)] = fit
    if data_blob:
        img[data_first * SECTOR : data_first * SECTOR + len(data_blob)] = data_blob
    Path(out_path).write_bytes(bytes(img))
    return {
        "out": out_path,
        "size": len(img),
        "sha256": hashlib.sha256(bytes(img)).hexdigest(),
        "kern_bytes": len(fit),
        "data_bytes": len(data_blob),
        "partitions": [(n, f, s) for (_, n, f, s) in parts],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Image USB CM1406 (stage1, hôte)")
    ap.add_argument("--fit", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=None, help="system.tar.gz pour CM1406DATA (optionnel)")
    ap.add_argument("--size-mib", type=int, default=512)
    a = ap.parse_args()
    info = build(a.fit, a.out, a.data, a.size_mib)
    print(f"image USB : {info['out']} ({info['size']} octets)")
    print(f"sha256    : {info['sha256']}")
    print(f"KERN-A    : {info['kern_bytes']} octets de FIT")
    print("Écrivez-la sur une clé USB externe (balenaEtcher/Rufus/dd), jamais sur le disque interne.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
