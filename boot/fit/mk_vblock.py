#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Empaquette un FIT depthcharge dans un vblock ChromeOS signable en dev.

depthcharge/libvboot n'exécute PAS un FIT nu depuis KERN-A : il exige un
blob vboot (keyblock « CHROMEOS » + préambule kernel + body), vérifié par
vb2_verify_kernel_vblock(). En mode développeur avec
dev_boot_signed_only=0, la signature du keyblock (clé firmware) est ignorée
et remplacée par le contrôle du hash SHA-512 du keyblock ; la signature du
body et du préambule sont vérifiées avec la data_key publique embarquée
dans le keyblock — n'importe quelle paire RSA auto-générée convient donc.

Ce script génère (ou réutilise) une paire RSA-2048 éphémère locale
(--key-file, dans build/ gitignoré : JAMAIS committée), calcule le hash
SHA-512 du keyblock et signe body (le FIT) et préambule en
RSASSA-PKCS1-v1.5/SHA-256. Aucun outil externe (futility) requis.

Références (libvboot, firmware/2lib) : 2struct.h (vb2_keyblock 112 o,
vb2_kernel_preamble 116 o v2.2, vb2_packed_key, vb2_signature),
2struct.c (vb2_verify_keyblock_hash = SHA-512 sur les data_size premiers
octets ; vb2_verify_kernel_preamble), 2packed_key.c (clé packée :
arrsize, n0inv, n et rr en limbs LE 32 bits), 2crypto.h
(VB2_ALG_RSA2048_SHA256 = 4).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import struct
import sys
from pathlib import Path

ALG_RSA2048_SHA256 = 4
BITS = 2048
KB = BITS // 8                 # 256 octets (sig, n, rr)
ARR = BITS // 32               # 64 limbs de 32 bits
KEYDATA_SIZE = 8 + 2 * KB      # arrsize + n0inv + n + rr = 516
KEYBLOCK_HDR = 112
KEYBLOCK_DATA = KEYBLOCK_HDR + KEYDATA_SIZE          # 628 (zone signée/hashée)
HASH_OFF = KEYBLOCK_DATA                               # SHA-512 (64 o)
SIG_OFF = HASH_OFF + 64                                # signature keyblock (256 o, à zéro en dev)
KEYBLOCK_SIZE = SIG_OFF + KB                           # 948
PREAMBLE_HDR = 116
PREAMBLE_DATA = PREAMBLE_HDR + KB                      # 372 (hdr + body_signature, zone signée)
PREAMBLE_SIZE = PREAMBLE_DATA + KB                     # 628
BODY_LOAD = 0x40080000
# bootloader_offset (image_size + 8192 dans le préambule) place cmd_line
# juste après le body côté depthcharge (CmdLineSize=CrosParamSize=4096).
DIGESTINFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")

KB_MAGIC = b"CHROMEOS"
KB_VER_MAJ, KB_VER_MIN = 2, 1
KB_FLAG_DEV1, KB_FLAG_REC0, KB_FLAG_MINIOS0 = 0x2, 0x4, 0x10
PRE_VER_MAJ, PRE_VER_MIN = 2, 2


# --------------------------------------------------------------------------- #
# Génération / chargement de la clé éphémère locale
# --------------------------------------------------------------------------- #
def _is_probable_prime(n: int, rounds: int = 12) -> bool:
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    d = n - 1
    r = 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = secrets.randbelow(n - 3) + 2
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits: int) -> int:
    while True:
        cand = secrets.randbits(bits) | (1 << (bits - 1)) | (1 << (bits - 2)) | 1
        if _is_probable_prime(cand):
            return cand


def generate_key() -> dict:
    e = 65537
    while True:
        p = _prime(BITS // 2)
        q = _prime(BITS // 2)
        if p == q:
            continue
        n = p * q
        if n.bit_length() != BITS:
            continue
        phi = (p - 1) * (q - 1)
        try:
            d = pow(e, -1, phi)
        except ValueError:
            continue
        return {"p": hex(p), "q": hex(q), "n": hex(n), "e": e, "d": hex(d)}


def load_or_generate(key_file: Path) -> dict:
    if key_file.exists():
        return json.loads(key_file.read_text())
    key = generate_key()
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(json.dumps(key, indent=1) + "\n")
    return key


# --------------------------------------------------------------------------- #
# Encodage clé packée + signatures (miroirs de libvboot)
# --------------------------------------------------------------------------- #
def packed_key_data(n: int) -> bytes:
    n0inv = (-pow(n & 0xFFFFFFFF, -1, 1 << 32)) & 0xFFFFFFFF
    rr = pow(1 << (2 * BITS), 1, n)
    return (struct.pack("<II", ARR, n0inv)
            + n.to_bytes(KB, "little")
            + rr.to_bytes(KB, "little"))


def rsa_sign_sha256(data: bytes, n: int, d: int) -> bytes:
    digest = hashlib.sha256(data).digest()
    t = DIGESTINFO_SHA256 + digest
    em = b"\x00\x01" + b"\xff" * (KB - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), d, n).to_bytes(KB, "big")


def _sig_struct(sig_offset: int, sig_size: int, data_size: int) -> bytes:
    return struct.pack("<IIIII", sig_offset, 0, sig_size, 0, data_size) + b"\x00" * 4


def pack_vblock(fit: bytes, key: dict) -> bytes:
    n = int(key["n"], 16)
    d = int(key["d"], 16)
    if len(packed_key_data(n)) != KEYDATA_SIZE:
        raise ValueError("taille de clé packée inattendue")

    # --- keyblock (112 o) ---------------------------------------------------
    kb = bytearray(KEYBLOCK_SIZE)
    kb[0:8] = KB_MAGIC
    struct.pack_into("<III", kb, 8, KB_VER_MAJ, KB_VER_MIN, KEYBLOCK_SIZE)
    # keyblock_signature @24 : data_size = zone hashée ; octets à zéro (dev :
    # vb2_verify_keyblock échoue sur la clé firmware puis le hash prend le relais)
    struct.pack_into("<I", kb, 24, SIG_OFF - 24)
    struct.pack_into("<II", kb, 32, KB, 0)
    struct.pack_into("<I", kb, 40, KEYBLOCK_DATA)
    # keyblock_hash @48
    struct.pack_into("<I", kb, 48, HASH_OFF - 48)
    struct.pack_into("<II", kb, 56, 64, 0)
    struct.pack_into("<I", kb, 64, KEYBLOCK_DATA)
    # flags @72
    struct.pack_into("<I", kb, 72, KB_FLAG_DEV1 | KB_FLAG_REC0 | KB_FLAG_MINIOS0)
    # data_key @80 (vb2_packed_key 32 o)
    struct.pack_into("<IIIIIIII", kb, 80,
                     32, 0, KEYDATA_SIZE, 0, ALG_RSA2048_SHA256, 0, 1, 0)
    kb[112:112 + KEYDATA_SIZE] = packed_key_data(n)
    kb[HASH_OFF:HASH_OFF + 64] = hashlib.sha512(bytes(kb[:KEYBLOCK_DATA])).digest()

    # --- préambule (116 o) --------------------------------------------------
    pre = bytearray(PREAMBLE_SIZE)
    struct.pack_into("<I", pre, 0, PREAMBLE_SIZE)
    struct.pack_into("<I", pre, 8, PREAMBLE_DATA - 8)   # preamble_signature.sig_offset
    struct.pack_into("<II", pre, 16, KB, 0)
    struct.pack_into("<I", pre, 24, PREAMBLE_DATA)           # preamble_signature.data_size
    struct.pack_into("<II", pre, 32, PRE_VER_MAJ, PRE_VER_MIN)
    struct.pack_into("<I", pre, 40, 1)                       # kernel_version
    struct.pack_into("<Q", pre, 48, BODY_LOAD)               # body_load_address
    struct.pack_into("<Q", pre, 56, BODY_LOAD + len(fit) + 8192)  # bootloader_address
    struct.pack_into("<I", pre, 72, PREAMBLE_HDR - 72)       # body_signature.sig_offset (=44)
    struct.pack_into("<II", pre, 80, KB, 0)
    struct.pack_into("<I", pre, 88, len(fit))                # body_signature.data_size
    # vmlinuz_header_address/size @96/@104 = 0 ; flags @112 = 0 (type CROS)

    body_sig = rsa_sign_sha256(fit, n, d)
    pre[PREAMBLE_HDR:PREAMBLE_HDR + KB] = body_sig
    pre[PREAMBLE_DATA:PREAMBLE_DATA + KB] = rsa_sign_sha256(
        bytes(pre[:PREAMBLE_DATA]), n, d)

    return bytes(kb) + bytes(pre) + fit


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Empaquette un FIT en vblock dev (depthcharge)")
    ap.add_argument("--fit", required=True, help="payload.fit à encapsuler (body)")
    ap.add_argument("--out", required=True, help="fichier vblock produit")
    ap.add_argument("--key-file", required=True,
                    help="clé éphémère locale (JSON, gitignorée — générée si absente)")
    a = ap.parse_args()
    fit = Path(a.fit).read_bytes()
    if fit[:4] != b"\xd0\x0d\xfe\xed":
        print("REFUS: le body n'est pas un FIT (magic FDT d00dfeed absente)", file=sys.stderr)
        return 1
    key = load_or_generate(Path(a.key_file))
    out = pack_vblock(fit, key)
    Path(a.out).write_bytes(out)
    print(f"vblock écrit : {a.out} ({len(out)} octets = keyblock {KEYBLOCK_SIZE} "
          f"+ préambule {PREAMBLE_SIZE} + FIT {len(fit)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
