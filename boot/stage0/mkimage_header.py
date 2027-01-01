"""Convertit stage0.elf en Image arm64 plate (en-tête Linux) chargée à 0x40080000.

L'en-tête arm64 Image (64 octets) : code0/1/2, text_offset@8, image_size@16,
flags@24, res@32..48, magic 'ARM\x64'@56, pe_header@60. depthcharge exige
cette forme pour les payloads aarch64. Le bundle XNU est collé APRÈS
l'image par boot/fit/mkpayload.py (qui recalcule image_size si besoin).
"""
from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

LOAD_ADDR = 0x40080000
TEXT_OFFSET = 0x80000  # depuis la base DRAM 0x40000000


def elf_to_binary(elf: str, out: str) -> None:
    # zig objcopy via python -m ziglang, sinon llvm-objcopy du PATH.
    for cmd in (["python3", "-m", "ziglang", "objcopy"], ["llvm-objcopy"], ["aarch64-linux-gnu-objcopy"]):
        try:
            r = subprocess.run(cmd + ["-O", "binary", elf, out + ".raw"], capture_output=True, timeout=120)
            if r.returncode == 0 and Path(out + ".raw").exists():
                break
        except FileNotFoundError:
            continue
    else:
        raise SystemExit("aucun objcopy trouvé (ziglang / llvm-objcopy / aarch64-linux-gnu-objcopy requis)")
    raw = Path(out + ".raw").read_bytes()
    Path(out + ".raw").unlink(missing_ok=True)
    Path(out).write_bytes(make_header(len(raw)) + raw)


def make_header(raw_len: int) -> bytes:
    """En-tête Image arm64 (64 o). depthcharge saute à l'offset 0 de l'image
    (boot_arm64_linux_jump) : code0 doit donc BRANCHER vers _start à +64
    (0x14000010 = b +64), code1 = nop. x0 (FDT) est préservé par le saut."""
    header = bytearray(64)
    struct.pack_into("<I", header, 0, 0x14000010)  # code0: b +64 (_start)
    struct.pack_into("<I", header, 4, 0xD503201F)  # code1: nop
    struct.pack_into("<Q", header, 8, TEXT_OFFSET)
    struct.pack_into("<Q", header, 16, 64 + raw_len)
    struct.pack_into("<Q", header, 24, 0)  # flags
    header[56:60] = b"\x41\x52\x4d\x64"     # 'ARM\x64'
    struct.pack_into("<I", header, 60, 0)   # pe_header_offset
    return bytes(header)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: mkimage_header.py <stage0.elf> <stage0.bin>", file=sys.stderr)
        raise SystemExit(2)
    elf_to_binary(sys.argv[1], sys.argv[2])
    print(f"Image arm64 écrite : {sys.argv[2]}")
