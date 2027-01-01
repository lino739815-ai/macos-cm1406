#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Écrit le GPT CM1406 (KERN-A + CM1406DATA) et le payload FIT sur un disque.

Appelé UNIQUEMENT par cm1406-device-install.sh après ses confirmations
(le jeton --confirm-efface-definitif est exigé ici aussi, défense en
profondeur). Géométrie identique à installer/tools/make_usb.py +
gpt.py (mêmes GUID, même KERN_FIRST=8192 / KERN_SECTORS=262144).

Ordre d'écriture (patron « commit » façon Permux, à l'envers pour nous) :
  1. le FIT dans KERN-A, puis le blob de données dans CM1406DATA ;
  2. le GPT de secours ;
  3. le MBR protectif + GPT primaire EN DERNIER (point de commit) ;
  4. fsync, puis relecture et vérification SHA-256 du FIT écrit.
Une interruption avant l'étape 3 laisse l'ancien GPT intact.

Aucun automatisme : ce script n'est jamais invoqué sans --execute et les
deux confirmations tapées du script shell appelant.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import uuid
import zlib

SECTOR = 512
KERN_TYPE_GUID = uuid.UUID("fe3a2a5d-4f32-41a7-b725-accc3285a309")
DATA_TYPE_GUID = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4")
KERN_FIRST = 8192
KERN_SECTORS = 262144  # 128 Mio (stage0+bundle XNU)
TAIL_RESERVE = 4096    # secteurs réservés en fin de disque (GPT backup inclus)


def _guid_bytes(u: uuid.UUID) -> bytes:
    raw = u.bytes
    return (struct.pack("<I", struct.unpack(">I", raw[0:4])[0])
            + struct.pack("<H", struct.unpack(">H", raw[4:6])[0])
            + struct.pack("<H", struct.unpack(">H", raw[6:8])[0])
            + raw[8:16])


def _entry(type_guid, first, size, name):
    last = first + size - 1
    uniq = uuid.uuid5(uuid.NAMESPACE_DNS, f"cm1406-{name}-{first}")
    e = bytearray(128)
    e[0:16] = _guid_bytes(type_guid)
    e[16:32] = _guid_bytes(uniq)
    struct.pack_into("<Q", e, 32, first)
    struct.pack_into("<Q", e, 40, last)
    e[56:56 + len(name.encode("utf-16-le"))] = name.encode("utf-16-le")
    return bytes(e)


def gpt_writes(total_sectors: int, parts: list):
    """Retourne (primaire, secondaire) : listes [(offset_octets, octets), ...]
    pour MBR + GPT. parts: [(type_guid, name, first_lba, size_sectors)] —
    même calcul que installer/tools/gpt.py build_gpt_image."""
    n = len(parts)
    entries_lba = 2
    entries_sectors = (n * 128 + SECTOR - 1) // SECTOR
    backup_entries_lba = total_sectors - 1 - entries_sectors - 1
    last_usable = backup_entries_lba - 1
    entries = bytearray()
    for tg, name, first, size in parts:
        if first + size - 1 > last_usable:
            raise ValueError(f"partition {name} dépasse la zone utilisable")
        entries += _entry(tg, first, size, name)
    entries += b"\x00" * (entries_sectors * SECTOR - len(entries))
    crc_entries = zlib.crc32(bytes(entries)) & 0xFFFFFFFF

    def header(current, backup, ent_lba):
        h = bytearray(SECTOR)
        h[0:8] = b"EFI PART"
        struct.pack_into("<I", h, 8, 0x00010000)
        struct.pack_into("<I", h, 12, 92)
        struct.pack_into("<Q", h, 24, current)
        struct.pack_into("<Q", h, 32, backup)
        struct.pack_into("<Q", h, 40, 34)
        struct.pack_into("<Q", h, 48, last_usable)
        h[56:72] = _guid_bytes(uuid.uuid5(uuid.NAMESPACE_DNS, "cm1406-disk"))
        struct.pack_into("<Q", h, 72, ent_lba)
        struct.pack_into("<I", h, 80, n)
        struct.pack_into("<I", h, 84, 128)
        struct.pack_into("<I", h, 88, crc_entries)
        struct.pack_into("<I", h, 16, 0)
        crc = zlib.crc32(bytes(h[:92])) & 0xFFFFFFFF
        struct.pack_into("<I", h, 16, crc)
        return bytes(h)

    mbr = bytearray(SECTOR)
    mbr[446:462] = (bytes([0, 0, 2, 0, 0xEE, 0xFF, 0xFF, 0xFF])
                    + struct.pack("<I", 1)
                    + struct.pack("<I", min(total_sectors - 1, 0xFFFFFFFF)))
    mbr[510:512] = b"\x55\xaa"
    primary = [(0, bytes(mbr)),
               (SECTOR, header(1, total_sectors - 1, entries_lba)),
               (entries_lba * SECTOR, bytes(entries))]
    backup = [(backup_entries_lba * SECTOR, bytes(entries)),
              ((total_sectors - 1) * SECTOR,
               header(total_sectors - 1, 1, backup_entries_lba))]
    return primary, backup


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Écrit GPT+FIT CM1406 (appelé par l'installateur appareil)")
    ap.add_argument("--target", required=True, help="périphérique/fichier cible (déjà validé par le shell)")
    ap.add_argument("--fit", required=True, help="payload.fit à écrire dans KERN-A")
    ap.add_argument("--data", default=None, help="blob tar.gz optionnel pour CM1406DATA")
    ap.add_argument("--confirm-efface-definitif", action="store_true",
                    help="requis : affirme que les confirmations du shell ont eu lieu")
    args = ap.parse_args(argv)
    if not args.confirm_efface_definitif:
        print("REFUS: --confirm-efface-definitif manquant (passez par cm1406-device-install.sh).",
              file=sys.stderr)
        return 2

    fit = open(args.fit, "rb").read()
    if len(fit) > KERN_SECTORS * SECTOR:
        print(f"REFUS: FIT trop grand ({len(fit)} > {KERN_SECTORS * SECTOR} octets).", file=sys.stderr)
        return 2
    data_blob = open(args.data, "rb").read() if args.data else b""

    fd = os.open(args.target, os.O_RDWR)
    try:
        total_bytes = os.lseek(fd, 0, os.SEEK_END)
        total_sectors = total_bytes // SECTOR
        data_first = KERN_FIRST + KERN_SECTORS
        data_size = total_sectors - data_first - TAIL_RESERVE
        if data_size < 65536:
            print("REFUS: cible trop petite pour le layout CM1406.", file=sys.stderr)
            return 2
        if len(data_blob) > data_size * SECTOR:
            print("REFUS: blob de données trop grand pour CM1406DATA.", file=sys.stderr)
            return 2
        parts = [(KERN_TYPE_GUID, "KERN-A", KERN_FIRST, KERN_SECTORS),
                 (DATA_TYPE_GUID, "CM1406DATA", data_first, data_size)]
        primary, backup = gpt_writes(total_sectors, parts)

        def write_at(off, blob):
            os.lseek(fd, off, os.SEEK_SET)
            view = memoryview(blob)
            while view:
                view = view[os.write(fd, view):]

        # 1) FIT + DATA d'abord (l'ancien GPT est encore en place)
        write_at(KERN_FIRST * SECTOR, fit)
        if data_blob:
            write_at(data_first * SECTOR, data_blob)
        # 2) GPT de secours, 3) GPT primaire en dernier = point de commit
        for off, blob in backup:
            write_at(off, blob)
        os.fsync(fd)
        for off, blob in primary:
            write_at(off, blob)
        os.fsync(fd)

        # Vérification : relecture SHA-256 de la région FIT écrite
        os.lseek(fd, KERN_FIRST * SECTOR, os.SEEK_SET)
        back = b""
        while len(back) < len(fit):
            chunk = os.read(fd, len(fit) - len(back))
            if not chunk:
                break
            back += chunk
        ok = hashlib.sha256(back).digest() == hashlib.sha256(fit).digest()
        print(f"FIT écrit : {len(fit)} octets @LBA{KERN_FIRST}, "
              f"sha256={'OK' if ok else 'ÉCHEC'} ({hashlib.sha256(fit).hexdigest()})")
        print(f"GPT écrit : KERN-A@{KERN_FIRST}+{KERN_SECTORS} CM1406DATA@{data_first}+{data_size} "
              f"sur {total_sectors} secteurs")
        return 0 if ok else 1
    finally:
        os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
