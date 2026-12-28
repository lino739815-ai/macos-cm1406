"""GPT reader/writer for the recovery image and the produced .img.

Reader: parse the partition table of a ChromeOS recovery disk image
(file object + byte offset 0) and list partitions with type GUID, name,
first LBA and size. Writer: create a fresh ChromeOS-GPT disk image file
with the same layout as tools/installer/build-usb-on-device.sh
(p1 kernel at sector 8192, p2 from sector 139264), leaving the payload
ranges zeroed for the caller to fill at the partition offsets.
"""

from __future__ import annotations

import binascii
import struct
import uuid
import zlib
from pathlib import Path
from typing import Dict, List

SECTOR = 512
HEADER_LBA = 1
ENTRIES_LBA = 2
ENTRIES_COUNT = 128
ENTRY_SIZE = 128
ENTRY_ARRAY_SECTORS = ENTRIES_COUNT * ENTRY_SIZE // SECTOR  # 32
FIRST_USABLE = ENTRIES_LBA + ENTRY_ARRAY_SECTORS  # 34

KERNEL_BEGIN = 8192
KERNEL_SIZE = 131072       # sectors = 64 MiB
ROOT_BEGIN = KERNEL_BEGIN + KERNEL_SIZE  # 139264
TAIL_RESERVE = 2048        # sectors before the backup GPT

TYPE_CHROMEOS_KERNEL = uuid.UUID("fe3a2a5d-4f32-41a7-b725-accc3285a309")
TYPE_CHROMEOS_ROOTFS = uuid.UUID("3cb8e202-3b7e-47dd-8a3c-7ff2a13cfcec")
TYPE_LINUX_DATA = uuid.UUID("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")
KERNEL_ATTRS = (15 << 48) | (1 << 52) | (1 << 56)


class GptError(ValueError):
    """Invalid GPT or refusal: nothing was read/written."""


# ------------------------------------------------------------------- reader


def read_partitions(f) -> List[Dict[str, object]]:
    """Parse the primary GPT at the current file position (seek to 0 first).

    Returns a list of dicts: index, type_guid, unique_guid, name,
    first_lba, sectors, attrs. Raises GptError on a bad header/CRC."""
    f.seek(HEADER_LBA * SECTOR)
    header = f.read(92)
    if len(header) < 92 or header[:8] != b"EFI PART":
        raise GptError("no GPT header (EFI PART magic) at LBA 1")
    (rev, hsize, hcrc, _res, my_lba, _alt, _first, _last,
     _disk_guid, entries_lba, n_entries, entry_size, entries_crc) = struct.unpack(
        "<IIIIQQQQ16sQIII", header[8:92])
    if hsize < 92:
        raise GptError(f"implausible GPT header size {hsize}")
    calc = zlib.crc32(header[:16] + b"\x00\x00\x00\x00" + header[20:hsize]) & 0xFFFFFFFF
    if calc != hcrc:
        raise GptError("GPT header CRC mismatch")
    f.seek(entries_lba * SECTOR)
    raw = f.read(n_entries * entry_size)
    if len(raw) < n_entries * entry_size:
        raise GptError("GPT entries truncated")
    if (zlib.crc32(raw) & 0xFFFFFFFF) != entries_crc:
        raise GptError("GPT entries CRC mismatch")
    parts = []
    for i in range(n_entries):
        e = raw[i * entry_size:(i + 1) * entry_size]
        type_guid = uuid.UUID(bytes_le=e[0:16])
        if type_guid == uuid.UUID(int=0):
            continue
        unique, first, last, attrs = struct.unpack_from("<16sQQQ", e, 16)
        name = e[56:128].decode("utf-16-le", "replace").rstrip("\x00")
        parts.append({
            "index": i + 1,
            "type_guid": type_guid,
            "unique_guid": uuid.UUID(bytes_le=unique),
            "name": name,
            "first_lba": first,
            "sectors": last - first + 1,
            "attrs": attrs,
        })
    return parts


# ------------------------------------------------------------------- writer


def _entry_bytes(type_guid: uuid.UUID, unique: uuid.UUID, begin: int,
                 size: int, attrs: int, name: str) -> bytes:
    name_utf16 = name.encode("utf-16-le")[:72].ljust(72, b"\x00")
    return struct.pack(
        "<16s16sQQQ72s",
        type_guid.bytes_le, unique.bytes_le, begin, begin + size - 1,
        attrs, name_utf16)


def _header_bytes(my_lba: int, alt_lba: int, disk_guid: uuid.UUID,
                  entries_crc: int, first_usable: int, last_usable: int,
                  entries_lba: int) -> bytes:
    header = struct.pack(
        "<8sIIIIQQQQ16sQIII",
        b"EFI PART", 0x00010000, 92, 0, 0,
        my_lba, alt_lba, first_usable, last_usable,
        disk_guid.bytes_le, entries_lba, ENTRIES_COUNT, ENTRY_SIZE, entries_crc)
    crc = zlib.crc32(header) & 0xFFFFFFFF
    return header[:16] + struct.pack("<I", crc) + header[20:]


def _pmbr_bytes(total_sectors: int, disk_guid: uuid.UUID) -> bytes:
    pmbr = bytearray(SECTOR)
    pmbr[440:444] = disk_guid.bytes_le[:4]
    pmbr[447:450] = b"\x00\x02\x00"
    pmbr[450] = 0xEE
    pmbr[451:454] = b"\xff\xff\xff"
    struct.pack_into("<I", pmbr, 454, 1)
    struct.pack_into("<I", pmbr, 458, min(total_sectors - 1, 0xFFFFFFFF))
    pmbr[510] = 0x55
    pmbr[511] = 0xAA
    return bytes(pmbr)


def total_sectors_for(p2_sectors: int) -> int:
    return ROOT_BEGIN + p2_sectors + TAIL_RESERVE


def create_image(path: Path, p2_sectors: int) -> int:
    """Create/truncate the output .img with a ChromeOS GPT (empty p1/p2).

    Returns the total sector count. The caller writes the kernel blob at
    KERNEL_BEGIN*512 and the rootfs image at ROOT_BEGIN*512 Afterwards."""
    if str(path).startswith("/dev/"):
        raise GptError(f"refusing to write a device path: {path}")
    if p2_sectors <= 0:
        raise GptError("root partition size must be positive")
    total = total_sectors_for(p2_sectors)
    last_usable = total - 1 - (ENTRY_ARRAY_SECTORS + 1)
    backup_entries_lba = total - 1 - ENTRY_ARRAY_SECTORS
    disk_guid = uuid.UUID(int=0xC1406000000000000000000000000001)
    entries = bytearray(ENTRIES_COUNT * ENTRY_SIZE)
    e1 = _entry_bytes(TYPE_CHROMEOS_KERNEL,
                      uuid.UUID(int=0xC1406000000000000000000000000002),
                      KERNEL_BEGIN, KERNEL_SIZE, KERNEL_ATTRS, "KERN-A")
    entries[0:ENTRY_SIZE] = e1
    # Same p2 shape as the on-device builder (data type, INSTALLER label):
    # the stock initramfs finds it via PARTNROFF=1 from the kernel partition.
    e2 = _entry_bytes(TYPE_LINUX_DATA,
                      uuid.UUID(int=0xC1406000000000000000000000000003),
                      ROOT_BEGIN, p2_sectors, 0, "INSTALLER")
    entries[ENTRY_SIZE:2 * ENTRY_SIZE] = e2
    entries_crc = zlib.crc32(bytes(entries)) & 0xFFFFFFFF
    primary_header = _header_bytes(HEADER_LBA, total - 1, disk_guid,
                                   entries_crc, FIRST_USABLE, last_usable,
                                   ENTRIES_LBA)
    backup_header = _header_bytes(total - 1, HEADER_LBA, disk_guid,
                                  entries_crc, FIRST_USABLE, last_usable,
                                  backup_entries_lba)
    with open(path, "w+b") as f:
        f.truncate(total * SECTOR)
        f.seek(0)
        f.write(_pmbr_bytes(total, disk_guid))
        f.seek(HEADER_LBA * SECTOR)
        f.write(primary_header)
        f.seek(ENTRIES_LBA * SECTOR)
        f.write(bytes(entries))
        f.seek(backup_entries_lba * SECTOR)
        f.write(bytes(entries))
        f.seek((total - 1) * SECTOR)
        f.write(backup_header)
    return total
