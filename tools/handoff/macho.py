"""Lecteur Mach-O ARM64 en lecture seule : mach_header_64, fat, commandes,
segments LC_SEGMENT_64 et en-tête de kernelcache « fileset » VMAPPLE.

Aucune écriture : l'outil sert au patcher XNU (macos/cm1406/xnu) et aux tests.
Constantes : <mach-o/loader.h> (domaine public BSD/Apple, valeurs ABI).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MH_MAGIC_64 = 0xFEEDFACF
MH_CIGAM_64 = 0xCFFAEDFE
FAT_MAGIC = 0xCAFEBABE
FAT_CIGAM = 0xBEBAFECA
CPU_TYPE_ARM64 = 0x0100000C  # CPU_TYPE_ARM | CPU_ARCH_ABI64
LC_SEGMENT_64 = 0x19
LC_SYMTAB = 0x2
S_ZEROFILL = 0x1

# Commandes fileset d'un kernelcache VMAPPLE moderne
LC_FILESET_ENTRY = 0x80000035  # LC_REQ_DYLD | 0x35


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
    flags: int


@dataclass
class Header:
    magic: int
    cputype: int
    cpusubtype: int
    filetype: int
    ncmds: int
    sizeofcmds: int
    flags: int
    reserved: int
    endian: str = "<"  # '<' little-endian (cible), '>' big-endian

    @property
    def is_arm64(self) -> bool:
        return self.cputype == CPU_TYPE_ARM64


@dataclass
class MachO:
    header: Header
    segments: list = field(default_factory=list)
    fileset_entries: list = field(default_factory=list)  # (id_str, fileoff, vmaddr)
    data: bytes = b""
    base_offset: int = 0

    @classmethod
    def parse(cls, data: bytes, base_offset: int = 0) -> "MachO":
        if len(data) < 32:
            raise ValueError("données trop courtes pour un mach_header_64")
        magic_le = struct.unpack_from("<I", data, 0)[0]
        if magic_le == MH_MAGIC_64:
            e = "<"
        elif struct.unpack_from(">I", data, 0)[0] == MH_MAGIC_64:
            e = ">"
        else:
            raise ValueError(f"magic Mach-O inconnu: {magic_le:#010x}")
        fields = struct.unpack_from(e + "IIIIIIII", data, 0)
        hdr = Header(magic=fields[0], cputype=fields[1], cpusubtype=fields[2], filetype=fields[3],
                     ncmds=fields[4], sizeofcmds=fields[5], flags=fields[6], reserved=fields[7], endian=e)
        segs, entries = [], []
        off = 32
        for _ in range(hdr.ncmds):
            if off + 8 > len(data):
                break
            cmd, cmdsize = struct.unpack_from(e + "II", data, off)
            if cmdsize < 8:
                break
            if cmd == LC_SEGMENT_64 and off + 72 <= len(data):
                raw_name = data[off + 8 : off + 24]
                name = raw_name.split(b"\x00", 1)[0].decode("utf-8", "replace")
                vmaddr, vmsize, fileoff, filesize, maxprot, initprot, nsects, flags = struct.unpack_from(
                    e + "QQQQIIII", data, off + 24
                )
                segs.append(Segment(name, vmaddr, vmsize, fileoff, filesize, maxprot, initprot, nsects, flags))
            elif cmd == LC_FILESET_ENTRY and off + 24 <= len(data):
                vmaddr, fileoff, reserved = struct.unpack_from(e + "QQI", data, off + 8)
                # lc_str id en fin d'en-tête fileset_entry (cmd, cmdsize, vmaddr,
                # fileoff, reserved, puis l'offset u32 de la chaîne d'id).
                id_off = struct.unpack_from(e + "I", data, off + 28)[0] if off + 32 <= len(data) else 0
                # offset de l'id relatif au début de la commande de chargement
                abs_id = off + id_off
                id_str = ""
                if 0 <= abs_id < len(data):
                    id_str = data[abs_id : data.find(b"\x00", abs_id) if 0 <= data.find(b"\x00", abs_id) else len(data)].decode(
                        "utf-8", "replace"
                    )
                entries.append((id_str, fileoff, vmaddr))
            off += cmdsize
        return cls(header=hdr, segments=segs, fileset_entries=entries, data=data, base_offset=base_offset)

    def segment(self, name: str):
        for s in self.segments:
            if s.name == name:
                return s
        return None

    def vmaddr_range(self):
        if not self.segments:
            return (0, 0)
        lo = min(s.vmaddr for s in self.segments)
        hi = max(s.vmaddr + s.vmsize for s in self.segments)
        return (lo, hi)


def parse_fat(data: bytes):
    """Retourne [(cputype, offset, size, align), ...] pour un binaire fat."""
    if len(data) < 8:
        raise ValueError("trop court pour un fat_header")
    magic_be = struct.unpack_from(">I", data, 0)[0]
    magic_le = struct.unpack_from("<I", data, 0)[0]
    if magic_be == FAT_MAGIC:
        e = ">"
    elif magic_le == FAT_CIGAM or magic_be == FAT_CIGAM:
        e = "<"
    else:
        raise ValueError(f"magic fat inconnu: {magic_be:#010x}")
    nfat = struct.unpack_from(e + "I", data, 4)[0]
    out = []
    off = 8
    for _ in range(nfat):
        vals = struct.unpack_from(e + "IIIII", data, off)
        out.append(vals)
        off += 20
    return out


def find_arm64_slice(data: bytes):
    """Dans un fat : retourne (offset, size) de la slice arm64, ou (0, len) si Mach-O direct."""
    try:
        slices = parse_fat(data)
    except (ValueError, struct.error):
        # Pas un fat : supposer Mach-O direct
        MachO.parse(data)
        return (0, len(data))
    for cputype, cpusub, offset, size, align in slices:
        if cputype == CPU_TYPE_ARM64:
            return (offset, size)
    raise ValueError("aucune slice arm64 dans le fat")
