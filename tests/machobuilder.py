"""Build synthetic Mach-O images for tests — no Apple binary is ever committed."""

from __future__ import annotations

import struct

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C
CPU_TYPE_X86_64 = 0x01000007
CPU_SUBTYPE_ARM64_ALL = 0
CPU_SUBTYPE_ARM64E = 2

LC_SEGMENT_64 = 0x19
LC_UUID = 0x1B
LC_UNIXTHREAD = 0x05
LC_CODE_SIGNATURE = 0x1D
LC_FILESET_ENTRY = 0x80000035
LC_MAIN = 0x80000028


def segment64(name: str, vmaddr: int, vmsize: int, fileoff: int, filesize: int,
              maxprot: int = 7, initprot: int = 5, nsects: int = 0) -> bytes:
    body = struct.pack(
        "<16s4QiiII",
        name.encode()[:16].ljust(16, b"\x00"),
        vmaddr, vmsize, fileoff, filesize, maxprot, initprot, nsects, 0,
    )
    return struct.pack("<II", LC_SEGMENT_64, 8 + len(body)) + body


def uuid_command(value: bytes) -> bytes:
    assert len(value) == 16
    return struct.pack("<II", LC_UUID, 24) + value


def unixthread_arm64(pc: int) -> bytes:
    state = bytearray(272)
    struct.pack_into("<Q", state, 256, pc)  # __pc
    struct.pack_into("<I", state, 264, 0)   # __cpsr
    return struct.pack("<II", LC_UNIXTHREAD, 16 + len(state)) + struct.pack("<II", 6, len(state) // 4) + bytes(state)


def code_signature() -> bytes:
    return struct.pack("<IIII", LC_CODE_SIGNATURE, 16, 0x1000, 0x100)


def main_command(entryoff: int) -> bytes:
    return struct.pack("<IIQQ", LC_MAIN, 24, entryoff, 0)


def fileset_entry(entry_id: str, vmaddr: int, fileoff: int) -> bytes:
    # lc_str lives right after the 32-byte fixed part
    fixed = 32
    name = entry_id.encode() + b"\x00"
    size = (fixed + len(name) + 7) & ~7
    body = struct.pack("<QQI", vmaddr, fileoff, fixed) + struct.pack("<I", 0)
    body += name.ljust(size - fixed, b"\x00")
    return struct.pack("<II", LC_FILESET_ENTRY, size) + body


def image(commands: list[bytes], cputype: int = CPU_TYPE_ARM64,
          cpusubtype: int = CPU_SUBTYPE_ARM64_ALL, filetype: int = 2,
          payload: bytes = b"", payload_offset: int | None = None) -> bytes:
    """Assemble a thin Mach-O. `payload` is appended at `payload_offset` if given."""
    sizeofcmds = sum(len(c) for c in commands)
    header = struct.pack(
        "<IiiIIIII", MH_MAGIC_64, cputype, cpusubtype, filetype, len(commands), sizeofcmds, 0, 0
    )
    blob = bytearray(header + b"".join(commands))
    if payload:
        if payload_offset is None:
            blob += payload
        else:
            if len(blob) < payload_offset:
                blob += b"\x00" * (payload_offset - len(blob))
            blob += payload
    return bytes(blob)


def simple_executable() -> bytes:
    cmds = [
        segment64("__TEXT", 0x100000000, 0x4000, 0, 0x4000),
        segment64("__DATA", 0x100004000, 0x2000, 0x4000, 0x1000),
        uuid_command(bytes(range(16))),
        unixthread_arm64(0x100001234),
        code_signature(),
    ]
    return image(cmds, payload=b"\x00" * 0x5000)


def fileset_with_kexts() -> bytes:
    """A kernelcache-like fileset: an outer image whose entries point at inner Mach-Os."""
    inner = image([segment64("__TEXT", 0x2000, 0x1000, 0, 0x200)], filetype=11,
                  payload=b"\x00" * 0x200)
    outer_header_len = 32
    first_off = 0x1000
    second_off = first_off + len(inner)
    cmds = [
        segment64("__TEXT", 0x100000000, 0x8000, 0, 0x8000),
        fileset_entry("com.apple.kpi.bsd", 0x2000, first_off),
        fileset_entry("com.apple.driver.Fixture", 0x3000, second_off),
    ]
    blob = bytearray(image(cmds))
    if len(blob) < first_off:
        blob += b"\x00" * (first_off - len(blob))
    blob += inner
    blob += inner
    if len(blob) < 0x8000:
        blob += b"\x00" * (0x8000 - len(blob))
    del outer_header_len
    return bytes(blob)


def fat(slices: list[tuple[int, int, bytes]]) -> bytes:
    """fat wrapper: [(cputype, cpusubtype, thin_blob)]"""
    count = len(slices)
    offset = 8 + 20 * count
    table = b""
    body = b""
    for cputype, cpusubtype, thin in slices:
        padded = offset + len(body)
        table += struct.pack(">iiIII", cputype, cpusubtype, padded, len(thin), 12)
        body += thin
    header = struct.pack(">II", 0xCAFEBABE, count)
    return header + table + body
