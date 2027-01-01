"""GPT ChromeOS minimal (protective MBR + en-têtes primaire/secondaire, CRC32).

Partitions visées (noms compatibles depthcharge/ChromeOS) :
  KERN-A      type KERN GUID ChromeOS  (payload FIT signé ou non)
  CM1406DATA  type données Linux       (tar.gz système + journaux, cf. stage2)
Écriture uniquement dans le fichier image construit par make_usb.py.
"""
from __future__ import annotations

import struct
import uuid
import zlib

SECTOR = 512
KERN_TYPE_GUID = uuid.UUID("fe3a2a5d-4f32-41a7-b725-accc3285a309")
ROOT_TYPE_GUID = uuid.UUID("3cb8e202-3b7e-47dd-8a3c-7ff2a13cfcec")
DATA_TYPE_GUID = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4")  # Linux filesystem data
EFI_SYSTEM_GUID = uuid.UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b")


def _guid_bytes(u: uuid.UUID) -> bytes:
    return u.bytes_le


def _partition_entry(type_guid: uuid.UUID, unique: uuid.UUID, first: int, last: int, name: str) -> bytes:
    e = bytearray(128)
    e[0:16] = _guid_bytes(type_guid)
    e[16:32] = _guid_bytes(unique)
    struct.pack_into("<Q", e, 32, first)
    struct.pack_into("<Q", e, 40, last)
    struct.pack_into("<Q", e, 48, 0)
    e[56:56 + len(name.encode("utf-16-le"))] = name.encode("utf-16-le")
    return bytes(e)


def build_gpt_image(total_sectors: int, partitions: list) -> bytes:
    """partitions: [(type_guid, name, first_lba, size_sectors)]. Retourne l'image complète (zéro-remplie)."""
    if total_sectors < 4096:
        raise ValueError("image trop petite pour un GPT")
    img = bytearray(total_sectors * SECTOR)
    # Protective MBR
    img[446:462] = bytes([0, 0, 2, 0, 0xEE, 0xFF, 0xFF, 0xFF]) + struct.pack("<I", 1) + struct.pack("<I", min(total_sectors - 1, 0xFFFFFFFF))
    img[510:512] = b"\x55\xaa"

    n = len(partitions)
    entries_lba = 2
    entries_sectors = (n * 128 + SECTOR - 1) // SECTOR
    backup_entries_lba = total_sectors - 1 - entries_sectors - 1
    last_usable = backup_entries_lba - 1

    entries = bytearray()
    for i, (tg, name, first, size) in enumerate(partitions):
        last = first + size - 1
        if last > last_usable:
            raise ValueError(f"partition {name} dépasse la zone utilisable")
        uniq = uuid.uuid5(uuid.NAMESPACE_DNS, f"cm1406-{name}-{first}")
        entries += _partition_entry(tg, uniq, first, last, name)
    entries += b"\x00" * (entries_sectors * SECTOR - len(entries))
    img[entries_lba * SECTOR : entries_lba * SECTOR + len(entries)] = entries
    img[backup_entries_lba * SECTOR : backup_entries_lba * SECTOR + len(entries)] = entries

    def header(current_lba, backup_lba, entries_lba_, crc_entries):
        h = bytearray(SECTOR)
        h[0:8] = b"EFI PART"
        struct.pack_into("<I", h, 8, 0x00010000)  # revision 1.0
        struct.pack_into("<I", h, 12, 92)          # header size
        struct.pack_into("<Q", h, 24, current_lba)
        struct.pack_into("<Q", h, 32, backup_lba)
        struct.pack_into("<Q", h, 40, 34)                    # first usable
        struct.pack_into("<Q", h, 48, last_usable)           # last usable
        h[56:72] = _guid_bytes(uuid.uuid5(uuid.NAMESPACE_DNS, "cm1406-disk"))
        struct.pack_into("<Q", h, 72, entries_lba_)
        struct.pack_into("<I", h, 80, n)
        struct.pack_into("<I", h, 84, 128)
        struct.pack_into("<I", h, 88, crc_entries)
        # CRC32 de l'en-tête avec champ CRC à zéro
        struct.pack_into("<I", h, 16, 0)
        crc = zlib.crc32(bytes(h[:92])) & 0xFFFFFFFF
        struct.pack_into("<I", h, 16, crc)
        return bytes(h)

    crc_entries = zlib.crc32(bytes(entries)) & 0xFFFFFFFF
    img[SECTOR : 2 * SECTOR] = header(1, total_sectors - 1, entries_lba, crc_entries)
    img[(total_sectors - 1) * SECTOR :] = header(total_sectors - 1, 1, backup_entries_lba, crc_entries)
    return bytes(img)


def parse_gpt(data: bytes) -> list:
    hdr = data[SECTOR : 2 * SECTOR]
    if hdr[0:8] != b"EFI PART":
        raise ValueError("pas de GPT primaire")
    entries_lba = struct.unpack_from("<Q", hdr, 72)[0]
    n = struct.unpack_from("<I", hdr, 80)[0]
    out = []
    base = entries_lba * SECTOR
    for i in range(n):
        e = data[base + i * 128 : base + (i + 1) * 128]
        if e[:16] == b"\x00" * 16:
            continue
        first, last = struct.unpack_from("<QQ", e, 32)
        name = e[56:128].decode("utf-16-le", "replace").split("\x00", 1)[0]
        out.append({"type": str(uuid.UUID(bytes_le=e[0:16])), "unique": str(uuid.UUID(bytes_le=e[16:32])),
                    "first": first, "last": last, "name": name})
    return out
