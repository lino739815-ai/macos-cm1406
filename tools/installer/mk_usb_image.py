#!/usr/bin/env python3
"""Build a raw USB image with the ChromeOS GPT layout proven on the CM1406.

Status: DEVELOPMENT [EXPÉRIMENTAL]. The image file produced here has a correct
ChromeOS GPT (partition type GUIDs from Chromium's disk-format documentation
and vboot_reference's gpt.h) and an optional payload blob in the kernel
partition, but it is NOT signed and NOT bootable as-is:

* signing requires futility + the ChromeOS developer keys, which only exist
  on the target machine in Developer Mode (see docs/INSTALLER_USB.md);
* the payload slot is empty until stage0 is compiled (no AArch64 toolchain
  was available in the environment where stage0 was written).

What this tool does, and nothing else:

* writes ONE regular file (sparse) with: protective MBR, primary + backup
  GPT headers and entry arrays, partition 1 "KERN-A" (ChromeOS kernel type,
  64 MiB at LBA 8192, priority 15 / tries 1 / successful 1), partition 2
  root label (Linux data type by default, or ChromeOS rootfs type) from
  LBA 139264 with a 2048-sector tail reserve, mirroring the layout that
  boots on the real CM1406 (method sources: see docs/INSTALLER_USB.md);
* optionally copies a payload file into the kernel partition;
* writes a "<out>.sha256" sidecar in sha256sum format.

Safety (project rules): this tool writes a regular file only. It refuses
device paths (/dev/...), refuses to overwrite without --force, and refuses
an oversized payload. Flashing the image onto a USB stick and signing it
are separate, manual, documented steps -- never performed by this tool.
Internal storage is never touched (AGENTS.md S1.1).
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import tempfile
import uuid
import zlib
from pathlib import Path
from typing import Dict, List, Optional

SECTOR = 512
HEADER_LBA = 1
ENTRIES_LBA = 2
ENTRIES_COUNT = 128
ENTRY_SIZE = 128
ENTRY_ARRAY_SECTORS = ENTRIES_COUNT * ENTRY_SIZE // SECTOR  # 32
FIRST_USABLE = ENTRIES_LBA + ENTRY_ARRAY_SECTORS  # 34

KERNEL_BEGIN = 8192          # sectors; 4 MiB offset, as on the proven stick
KERNEL_SIZE = 131072         # sectors = 64 MiB
ROOT_BEGIN = KERNEL_BEGIN + KERNEL_SIZE  # 139264
TAIL_RESERVE = 2048          # sectors left unused before the backup GPT
MIN_ROOT_SECTORS = 2048

# Partition type GUIDs -- ChromiumOS disk format documentation and
# vboot_reference firmware/include/gpt.h (https://www.chromium.org/chromium-os/developer-library/reference/device/disk-format/).
TYPE_CHROMEOS_KERNEL = uuid.UUID("fe3a2a5d-4f32-41a7-b725-accc3285a309")
TYPE_CHROMEOS_ROOTFS = uuid.UUID("3cb8e202-3b7e-47dd-8a3c-7ff2a13cfcec")
TYPE_LINUX_DATA = uuid.UUID("ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")

# ChromeOS kernel partition attributes (bits 48-63): priority bits 51:48,
# tries-remaining bits 55:52, successful-boot bit 56.
KERNEL_ATTRS = (15 << 48) | (1 << 52) | (1 << 56)

ROOT_TYPES = {
    "data": TYPE_LINUX_DATA,
    "rootfs": TYPE_CHROMEOS_ROOTFS,
}


class ImageError(ValueError):
    """Refusal or invalid input: the image was not built."""


def _entry_bytes(type_guid: uuid.UUID, unique: uuid.UUID, begin: int,
                 size: int, attrs: int, name: str) -> bytes:
    name_utf16 = name.encode("utf-16-le")[:72].ljust(72, b"\x00")
    return struct.pack(
        "<16s16sQQQ72s",
        type_guid.bytes_le,
        unique.bytes_le,
        begin,
        begin + size - 1,
        attrs,
        name_utf16,
    )


def _header_bytes(my_lba: int, alt_lba: int, disk_guid: uuid.UUID,
                  entries_crc: int, first_usable: int, last_usable: int,
                  entries_lba: int) -> bytes:
    header = struct.pack(
        "<8sIIIIQQQQ16sQIII",
        b"EFI PART",
        0x00010000,   # revision 1.0
        92,           # header size
        0,            # CRC placeholder
        0,            # reserved
        my_lba,
        alt_lba,
        first_usable,
        last_usable,
        disk_guid.bytes_le,
        entries_lba,
        ENTRIES_COUNT,
        ENTRY_SIZE,
        entries_crc,
    )
    crc = zlib.crc32(header) & 0xFFFFFFFF
    return header[:16] + struct.pack("<I", crc) + header[20:]


def _pmbr_bytes(total_sectors: int, disk_guid: uuid.UUID) -> bytes:
    pmbr = bytearray(SECTOR)
    # Disk signature (bytes 440..443) + reserved; boot code stays zero --
    # depthcharge reads the GPT directly, no PMBR boot code is needed.
    pmbr[440:444] = disk_guid.bytes_le[:4]
    # Protective partition entry at offset 446.
    pmbr[446] = 0x00                     # not bootable
    pmbr[447:450] = b"\x00\x02\x00"      # starting CHS
    pmbr[450] = 0xEE                     # protective type
    pmbr[451:454] = b"\xff\xff\xff"      # ending CHS
    struct.pack_into("<I", pmbr, 454, 1)
    struct.pack_into("<I", pmbr, 458, min(total_sectors - 1, 0xFFFFFFFF))
    pmbr[510] = 0x55
    pmbr[511] = 0xAA
    return bytes(pmbr)


def build_image(out: Path, total_sectors: int, payload: Optional[Path] = None,
                root_label: str = "MACUSB", root_type: uuid.UUID = TYPE_LINUX_DATA,
                force: bool = False) -> Dict[str, object]:
    """Write the image file and its .sha256 sidecar. Returns a summary dict."""
    if str(out).startswith("/dev/"):
        raise ImageError(f"refusing to write to a device path: {out} "
                         "(this tool writes regular files only)")
    if out.exists() and not force:
        raise ImageError(f"{out} already exists (use --force to overwrite)")
    root_size = total_sectors - ROOT_BEGIN - TAIL_RESERVE
    if root_size < MIN_ROOT_SECTORS:
        raise ImageError(
            f"image too small: {total_sectors} sectors leave only {root_size} "
            f"for the root partition (minimum {MIN_ROOT_SECTORS}); "
            "8 GiB or more is recommended, 16 GiB comfortable"
        )

    payload_bytes = b""
    if payload is not None:
        payload_bytes = payload.read_bytes()
        if len(payload_bytes) > KERNEL_SIZE * SECTOR:
            raise ImageError(
                f"payload is {len(payload_bytes)} bytes, kernel partition "
                f"holds {KERNEL_SIZE * SECTOR}"
            )

    disk_guid = uuid.uuid4()
    kern_unique = uuid.uuid4()
    root_unique = uuid.uuid4()
    last_usable = total_sectors - 1 - (ENTRY_ARRAY_SECTORS + 1)
    backup_entries_lba = total_sectors - 1 - ENTRY_ARRAY_SECTORS

    entries = bytearray(ENTRIES_COUNT * ENTRY_SIZE)
    entries[0:ENTRY_SIZE] = _entry_bytes(
        TYPE_CHROMEOS_KERNEL, kern_unique, KERNEL_BEGIN, KERNEL_SIZE,
        KERNEL_ATTRS, "KERN-A",
    )
    entries[ENTRY_SIZE:2 * ENTRY_SIZE] = _entry_bytes(
        root_type, root_unique, ROOT_BEGIN, root_size, 0, root_label,
    )
    entries_crc = zlib.crc32(bytes(entries)) & 0xFFFFFFFF

    primary_header = _header_bytes(
        HEADER_LBA, total_sectors - 1, disk_guid, entries_crc,
        FIRST_USABLE, last_usable, ENTRIES_LBA,
    )
    backup_header = _header_bytes(
        total_sectors - 1, HEADER_LBA, disk_guid, entries_crc,
        FIRST_USABLE, last_usable, backup_entries_lba,
    )

    with open(out, "wb") as f:
        f.truncate(total_sectors * SECTOR)
        f.seek(0)
        f.write(_pmbr_bytes(total_sectors, disk_guid))
        f.seek(HEADER_LBA * SECTOR)
        f.write(primary_header)
        f.seek(ENTRIES_LBA * SECTOR)
        f.write(bytes(entries))
        if payload_bytes:
            f.seek(KERNEL_BEGIN * SECTOR)
            f.write(payload_bytes)
        f.seek(backup_entries_lba * SECTOR)
        f.write(bytes(entries))
        f.seek((total_sectors - 1) * SECTOR)
        f.write(backup_header)
        f.flush()

    digest = hashlib.sha256()
    with open(out, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    sidecar = out.with_name(out.name + ".sha256")
    sidecar.write_text(f"{digest.hexdigest()}  {out.name}\n", encoding="utf-8")

    return {
        "out": str(out),
        "total_sectors": total_sectors,
        "size_bytes": total_sectors * SECTOR,
        "sha256": digest.hexdigest(),
        "payload_bytes": len(payload_bytes),
        "disk_guid": str(disk_guid),
        "partitions": [
            {"index": 1, "label": "KERN-A", "type": str(TYPE_CHROMEOS_KERNEL),
             "begin": KERNEL_BEGIN, "size_sectors": KERNEL_SIZE},
            {"index": 2, "label": root_label, "type": str(root_type),
             "begin": ROOT_BEGIN, "size_sectors": root_size},
        ],
    }


def read_layout(path: Path) -> Dict[str, object]:
    """Parse the primary GPT header + entries of an image built above."""
    with open(path, "rb") as f:
        data = f.read(FIRST_USABLE * SECTOR)
    if len(data) < FIRST_USABLE * SECTOR:
        raise ImageError("file too small to hold a GPT header")
    if data[510:512] != b"\x55\xaa":
        raise ImageError("missing protective MBR signature (0x55AA)")
    header = data[SECTOR:SECTOR + 92]
    (sig, _rev, _hsize, _crc, _res, my_lba, alt_lba, first, last,
     disk_guid_raw, entries_lba, n_entries, entry_size,
     entries_crc) = struct.unpack("<8sIIIIQQQQ16sQIII", header)
    if sig != b"EFI PART":
        raise ImageError(f"bad GPT header signature: {sig!r}")
    entries_raw = data[ENTRIES_LBA * SECTOR:
                       ENTRIES_LBA * SECTOR + n_entries * entry_size]
    if zlib.crc32(entries_raw) & 0xFFFFFFFF != entries_crc:
        raise ImageError("GPT entries CRC mismatch")
    partitions: List[Dict[str, object]] = []
    for i in range(n_entries):
        e = entries_raw[i * entry_size:(i + 1) * entry_size]
        type_raw, unique_raw, begin, end, attrs = struct.unpack("<16s16sQQQ", e[:56])
        if type_raw == b"\x00" * 16:
            continue
        name = e[56:128].decode("utf-16-le", "replace").split("\x00")[0]
        partitions.append({
            "index": i + 1,
            "label": name,
            "type": str(uuid.UUID(bytes_le=type_raw)),
            "unique": str(uuid.UUID(bytes_le=unique_raw)),
            "begin": begin,
            "end": end,
            "size_sectors": end - begin + 1,
            "attrs": attrs,
        })
    return {
        "my_lba": my_lba,
        "alt_lba": alt_lba,
        "first_usable": first,
        "last_usable": last,
        "disk_guid": str(uuid.UUID(bytes_le=disk_guid_raw)),
        "partitions": partitions,
    }


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "selftest.img"
        payload = Path(tmp) / "payload.bin"
        payload.write_bytes(b"MMAC1-SELFTEST" + b"\xab" * 4096)
        total = 256 * 1024  # 256 MiB in 512-byte sectors
        summary = build_image(out, total, payload=payload)
        assert summary["payload_bytes"] == len(payload.read_bytes())
        layout = read_layout(out)
        parts = {p["label"]: p for p in layout["partitions"]}
        assert parts["KERN-A"]["begin"] == KERNEL_BEGIN
        assert parts["KERN-A"]["size_sectors"] == KERNEL_SIZE
        assert parts["KERN-A"]["type"] == str(TYPE_CHROMEOS_KERNEL)
        assert parts["KERN-A"]["attrs"] == KERNEL_ATTRS
        assert parts["MACUSB"]["begin"] == ROOT_BEGIN
        with open(out, "rb") as f:
            f.seek(KERNEL_BEGIN * SECTOR)
            assert f.read(len(payload.read_bytes())) == payload.read_bytes()
        # device paths are refused
        try:
            build_image(Path("/dev/null"), total)
            raise AssertionError("expected refusal of /dev/null")
        except ImageError:
            pass
        # existing file refused without --force
        try:
            build_image(out, total)
            raise AssertionError("expected refusal to overwrite")
        except ImageError:
            pass


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a raw USB image with a ChromeOS GPT layout "
                    "(unsigned template -- see docs/INSTALLER_USB.md)."
    )
    parser.add_argument("--out", help="output image file path (regular file)")
    parser.add_argument("--size-mib", type=int, default=14336,
                        help="image size in MiB (default 14336 = 14 GiB)")
    parser.add_argument("--payload", help="optional blob for the kernel partition "
                                          "(max 64 MiB)")
    parser.add_argument("--root-label", default="MACUSB",
                        help="partition 2 label (default MACUSB)")
    parser.add_argument("--root-type", choices=sorted(ROOT_TYPES), default="data",
                        help="'data' (Linux data, proven layout) or 'rootfs' "
                             "(ChromeOS rootfs type)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite --out if it exists")
    parser.add_argument("--self-test", action="store_true",
                        help="run internal assertions and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0
    if not args.out:
        parser.error("--out is required (or use --self-test)")

    try:
        summary = build_image(
            Path(args.out),
            args.size_mib * 1024 * 1024 // SECTOR,
            payload=Path(args.payload) if args.payload else None,
            root_label=args.root_label,
            root_type=ROOT_TYPES[args.root_type],
            force=args.force,
        )
    except (ImageError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"image : {summary['out']} ({summary['size_bytes']} bytes, sparse)")
    for p in summary["partitions"]:  # type: ignore[union-attr]
        print(f"  p{p['index']} {p['label']:<8} type={p['type']} "
              f"begin={p['begin']} size={p['size_sectors']} sectors")
    print(f"payload: {summary['payload_bytes']} bytes in KERN-A")
    print(f"sha256 : {summary['sha256']}  (+ .sha256 sidecar)")
    print("WARNING: this image boots only if --payload was a blob signed "
          "with the ChromeOS devkeys (futility on-device, or "
          "sign_offdevice.py off-device); depthcharge acceptance of our "
          "non-Linux FIT entry remains [THÉORIQUE] until tried on a real "
          "CM1406. See docs/INSTALLER_USB.md.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
