#!/usr/bin/env python3
"""Read-only Mach-O / kernelcache inspector for ARM64.

Why: the next real step toward a handoff is to *read* the kernel image a loader would have
to place in memory — and a kernelcache is not a simple Mach-O: it is a fileset, i.e. a
Mach-O whose load commands enumerate embedded kexts (``LC_FILESET_ENTRY``). Being able to
list them, and to check the architecture is really ``arm64``, is a prerequisite for any
loader stage.

This module parses only. It maps nothing, allocates nothing executable and starts nothing.
It is the ARM64 counterpart of what Anathema's ``xboot/src/macho.rs`` does for x86_64
(that file refuses everything that is not ``x86_64``; here the opposite applies).

Covered: 64-bit Mach-O, fat/universal wrappers, LC_SEGMENT_64, LC_UUID, LC_UNIXTHREAD
(arm64 entry point), LC_MAIN, LC_SYMTAB, LC_CODE_SIGNATURE, LC_FILESET_ENTRY (recursive).
Not covered: symbol table resolution, dyld chained fixups, arm64e pointer authentication.

Tests: tests/test_macho.py
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGICS = (0xCAFEBABE, 0xCAFEBABF)
CPU_TYPE_ARM64 = 0x0100000C
CPU_TYPE_ARM64_32 = 0x0200000C
CPU_TYPE_X86_64 = 0x01000007

CPU_SUBTYPE_ARM64_ALL = 0
CPU_SUBTYPE_ARM64E = 2

LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x02
LC_UNIXTHREAD = 0x05
LC_UUID = 0x1B
LC_CODE_SIGNATURE = 0x1D
LC_MAIN = 0x80000028
LC_FILESET_ENTRY = 0x80000035

FILE_NAMES = {1: "object", 2: "execute", 6: "dylib", 8: "bundle", 11: "kext_bundle", 12: "fileset"}

HEADER_SIZE = 32
ARM64_THREAD_PC_OFFSET = 256  # arm_thread_state64.__pc (29 x u64, fp, lr, sp, then pc)


class MachOError(Exception):
    """Raised when a file is not a parseable Mach-O image."""


@dataclass
class Segment:
    name: str
    vmaddr: int
    vmsize: int
    fileoff: int
    filesize: int
    maxprot: int
    initprot: int
    nsects: int


@dataclass
class MachO:
    cputype: int
    cpusubtype: int
    filetype: int
    flags: int
    uuid: str | None = None
    entry: int | None = None
    segments: list[Segment] = field(default_factory=list)
    has_code_signature: bool = False
    has_symtab: bool = False
    fileset_entries: list[dict] = field(default_factory=list)

    @property
    def arch(self) -> str:
        if self.cputype == CPU_TYPE_ARM64:
            return "arm64e" if (self.cpusubtype & 0xFF) == CPU_SUBTYPE_ARM64E else "arm64"
        if self.cputype == CPU_TYPE_ARM64_32:
            return "arm64_32"
        if self.cputype == CPU_TYPE_X86_64:
            return "x86_64"
        return f"cputype-{self.cputype:#x}"

    @property
    def is_arm64(self) -> bool:
        return self.cputype == CPU_TYPE_ARM64

    def summary(self) -> dict:
        return {
            "arch": self.arch,
            "is_arm64": self.is_arm64,
            "filetype": FILE_NAMES.get(self.filetype, str(self.filetype)),
            "uuid": self.uuid,
            "entry": f"{self.entry:#x}" if self.entry is not None else None,
            "code_signature": self.has_code_signature,
            "symtab": self.has_symtab,
            "segments": [
                {"name": s.name, "vmaddr": f"{s.vmaddr:#x}", "vmsize": s.vmsize,
                 "fileoff": f"{s.fileoff:#x}", "filesize": s.filesize}
                for s in self.segments
            ],
            "fileset": self.fileset_entries,
        }


def _lc_str(blob: bytes, base: int, cmd_off: int, rel: int, cmdsize: int) -> str:
    start = cmd_off + rel
    end = min(cmd_off + cmdsize, len(blob))
    if rel >= cmdsize or start >= end:
        raise MachOError("load command string out of bounds")
    chunk = blob[start:end]
    nul = chunk.find(b"\x00")
    if nul >= 0:
        chunk = chunk[:nul]
    return chunk.decode("utf-8", "replace")


def parse_image(blob: bytes, base: int = 0, depth: int = 0) -> MachO:
    """Parse one thin Mach-O image starting at ``base`` inside ``blob``."""
    if base + HEADER_SIZE > len(blob):
        raise MachOError("truncated Mach-O header")
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _reserved = struct.unpack_from(
        "<IiiIIIII", blob, base
    )
    if magic != MH_MAGIC_64:
        raise MachOError(f"not a 64-bit Mach-O (magic {magic:#x})")
    if base + HEADER_SIZE + sizeofcmds > len(blob):
        raise MachOError("load commands exceed file size")
    if ncmds > 4096:
        raise MachOError(f"implausible ncmds: {ncmds}")

    image = MachO(cputype=cputype, cpusubtype=cpusubtype, filetype=filetype, flags=flags)
    cursor = base + HEADER_SIZE
    limit = base + HEADER_SIZE + sizeofcmds

    for _ in range(ncmds):
        if cursor + 8 > limit:
            raise MachOError("load command header out of bounds")
        cmd, cmdsize = struct.unpack_from("<II", blob, cursor)
        if cmdsize < 8 or cmdsize % 8 or cursor + cmdsize > limit:
            raise MachOError(f"invalid cmdsize {cmdsize} for cmd {cmd:#x}")

        if cmd == LC_SEGMENT_64:
            if cmdsize < 72:
                raise MachOError("segment_command_64 too small")
            (segname,) = struct.unpack_from("<16s", blob, cursor + 8)
            vmaddr, vmsize, fileoff, filesize = struct.unpack_from("<4Q", blob, cursor + 24)
            maxprot, initprot, nsects, _sflags = struct.unpack_from("<iiII", blob, cursor + 56)
            if filesize and fileoff + filesize > len(blob):
                label = segname.split(b"\x00", 1)[0].decode("ascii", "replace")
                raise MachOError(f"segment {label!r} extends past end of file")
            image.segments.append(
                Segment(
                    name=segname.split(b"\x00", 1)[0].decode("ascii", "replace"),
                    vmaddr=vmaddr,
                    vmsize=vmsize,
                    fileoff=fileoff,
                    filesize=filesize,
                    maxprot=maxprot,
                    initprot=initprot,
                    nsects=nsects,
                )
            )
        elif cmd == LC_UUID:
            if cmdsize < 24:
                raise MachOError("LC_UUID too small")
            raw = blob[cursor + 8 : cursor + 24]
            image.uuid = "-".join(
                [raw[0:4].hex(), raw[4:6].hex(), raw[6:8].hex(), raw[8:10].hex(), raw[10:16].hex()]
            )
        elif cmd == LC_UNIXTHREAD:
            if cmdsize < 8 + 8 + ARM64_THREAD_PC_OFFSET + 8:
                raise MachOError("LC_UNIXTHREAD too small for arm64 state")
            flavour, count = struct.unpack_from("<II", blob, cursor + 8)
            if cputype == CPU_TYPE_ARM64 and count >= (ARM64_THREAD_PC_OFFSET + 8) // 4:
                (pc,) = struct.unpack_from("<Q", blob, cursor + 16 + ARM64_THREAD_PC_OFFSET)
                image.entry = pc
            del flavour
        elif cmd == LC_MAIN:
            if cmdsize < 24:
                raise MachOError("LC_MAIN too small")
            (entryoff,) = struct.unpack_from("<Q", blob, cursor + 8)
            image.entry = base + entryoff
        elif cmd == LC_SYMTAB:
            image.has_symtab = True
        elif cmd == LC_CODE_SIGNATURE:
            image.has_code_signature = True
        elif cmd == LC_FILESET_ENTRY:
            if cmdsize < 32:
                raise MachOError("LC_FILESET_ENTRY too small")
            vmaddr, fileoff, entry_id_rel = struct.unpack_from("<QQI", blob, cursor + 8)
            entry_id = _lc_str(blob, base, cursor, entry_id_rel, cmdsize)
            entry: dict = {
                "id": entry_id,
                "vmaddr": f"{vmaddr:#x}",
                "fileoff": f"{fileoff:#x}",
            }
            if depth < 2 and fileoff and base + fileoff + HEADER_SIZE <= len(blob):
                try:
                    child = parse_image(blob, base + fileoff, depth + 1)
                    entry["arch"] = child.arch
                    entry["segments"] = len(child.segments)
                except MachOError as exc:
                    entry["error"] = str(exc)
            image.fileset_entries.append(entry)

        cursor += cmdsize

    return image


def parse(blob: bytes) -> dict:
    """Parse a thin or fat Mach-O and return a JSON-friendly description."""
    if len(blob) < 8:
        raise MachOError("file too small to be a Mach-O")
    (magic_be,) = struct.unpack_from(">I", blob, 0)
    if magic_be in FAT_MAGICS:
        (nfat,) = struct.unpack_from(">I", blob, 4)
        if nfat > 64:
            raise MachOError(f"implausible fat arch count: {nfat}")
        slices = []
        for index in range(nfat):
            off = 8 + index * 20
            if off + 20 > len(blob):
                raise MachOError("truncated fat_arch table")
            cputype, cpusubtype, offset, size, align = struct.unpack_from(">iiIII", blob, off)
            if offset + size > len(blob):
                raise MachOError(f"fat slice {index} extends past end of file")
            sub = parse_image(blob, offset)
            slices.append({"index": index, "arch": sub.arch, "offset": f"{offset:#x}",
                           "size": size, "align": align, "image": sub.summary()})
            del cputype, cpusubtype
        return {"format": "fat", "slices": slices}

    image = parse_image(blob, 0)
    return {"format": "thin", "image": image.summary()}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Inspect a Mach-O / kernelcache (read-only).")
    parser.add_argument("image", type=Path)
    parser.add_argument("--json", action="store_true", help="raw JSON instead of the summary")
    args = parser.parse_args(argv)

    if not args.image.is_file():
        print(f"error: {args.image} is not a file", file=sys.stderr)
        return 1
    try:
        result = parse(args.image.read_bytes())
    except (MachOError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    if result["format"] == "fat":
        for entry in result["slices"]:
            print(f"[slice {entry['index']}] {entry['arch']} at {entry['offset']} ({entry['size']} bytes)")
            _print_image(entry["image"])
    else:
        _print_image(result["image"])
    return 0


def _print_image(image: dict) -> None:
    entry = image["entry"] or "—"
    print(f"  arch      : {image['arch']}")
    print(f"  type      : {image['filetype']}")
    print(f"  entry     : {entry}")
    print(f"  uuid      : {image['uuid'] or '—'}")
    print(f"  signed    : {'yes' if image['code_signature'] else 'no'}")
    for seg in image["segments"]:
        print(f"  segment   : {seg['name']:<16} vm {seg['vmaddr']}  size {seg['vmsize']}")
    if image["fileset"]:
        print(f"  fileset   : {len(image['fileset'])} entrée(s)")
        for item in image["fileset"][:10]:
            print(f"    - {item['id']} ({item.get('arch', item.get('error', '?'))})")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
