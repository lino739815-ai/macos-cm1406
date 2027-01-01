"""Construit des Mach-O ARM64 synthétiques pour tester macho.py et le patcher XNU."""
from __future__ import annotations

import struct

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C
LC_SEGMENT_64 = 0x19
LC_FILESET_ENTRY = 0x80000035
LC_SYMTAB = 0x2


def make_segment(name: str, vmaddr: int, vmsize: int, fileoff: int, filesize: int, cmdsize_extra_sections: int = 0) -> bytes:
    raw_name = name.encode()[:16].ljust(16, b"\x00")
    cmdsize = 72 + cmdsize_extra_sections * 80
    return struct.pack("<II16sQQQQIIII", LC_SEGMENT_64, cmdsize, raw_name, vmaddr, vmsize, fileoff, filesize, 7, 5, cmdsize_extra_sections, 0)


def make_macho(segments, fileset_entries=None, sizeofcmds_pad=0):
    """segments: liste de dicts {name, vmaddr, vmsize, fileoff, filesize, code(bytes)|None}"""
    fileset_entries = fileset_entries or []
    cmds = b""
    for s in segments:
        cmds += make_segment(s["name"], s["vmaddr"], s["vmsize"], s["fileoff"], s["filesize"])
    ids_offset_from_cmd_start = None
    fe_cmds = b""
    for (entry_id, fileoff, vmaddr) in fileset_entries:
        # LC_FILESET_ENTRY: cmd, cmdsize, vmaddr, fileoff, reserved, id_offset(string_off relatif au cmd)
        cmdsize = 24 + 4 + len(entry_id) + 1
        cmdsize_aligned = (cmdsize + 7) & ~7
        id_off = 32  # après cmd(4)+cmdsize(4)+vmaddr(8)+fileoff(8)+reserved(4)+id_offset(4)
        fe = struct.pack("<IIQQII", LC_FILESET_ENTRY, cmdsize_aligned, vmaddr, fileoff, 0, id_off) + entry_id.encode() + b"\x00"
        fe = fe.ljust(cmdsize_aligned, b"\x00")
        fe_cmds += fe
    cmds += fe_cmds
    cmds += b"\x00" * sizeofcmds_pad
    ncmds = len(segments) + len(fileset_entries)
    hdr = struct.pack("<IIIIIIII", MH_MAGIC_64, CPU_TYPE_ARM64, 0, 3, ncmds, len(cmds), 0, 0)
    total = bytearray(hdr + cmds)
    # Place le code des segments
    for s in segments:
        code = s.get("code")
        if code:
            need = s["fileoff"] + len(code)
            if len(total) < need:
                total.extend(b"\x00" * (need - len(total)))
            total[s["fileoff"] : s["fileoff"] + len(code)] = code
    return bytes(total)


def make_fat(macho_bytes: bytes, extra_slice: bytes = b"\xca\xfe" * 16):
    """Fat à 2 slices : x86_64 factice + notre arm64, offsets alignés 4096."""
    header_size = 8 + 2 * 20
    off_x86 = 4096
    off_arm = off_x86 + 4096
    data = bytearray(b"\x00" * (off_arm + len(macho_bytes)))
    data[0:4] = struct.pack(">I", 0xCAFEBABE)
    data[4:8] = struct.pack(">I", 2)
    # slice 1 : CPU_TYPE_X86_64 = 0x01000007
    struct.pack_into(">IIIII", data, 8, 0x01000007, 3, off_x86, len(extra_slice), 12)
    struct.pack_into(">IIIII", data, 28, CPU_TYPE_ARM64, 0, off_arm, len(macho_bytes), 12)
    data[off_x86 : off_x86 + len(extra_slice)] = extra_slice
    data[off_arm : off_arm + len(macho_bytes)] = macho_bytes
    return bytes(data)
