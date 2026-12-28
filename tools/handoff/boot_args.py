#!/usr/bin/env python3
"""Build the ARM64 XNU ``boot_args`` structure — the exact ABI a loader must produce.

Why: Anathema's x86 loader builds boot arguments for the Intel kernel
(``crates/anathema-xboot/src/boot_data.rs``). That structure does **not** apply to ARM64:
XNU declares a different, much smaller layout in
``pexpert/pexpert/arm64/boot.h``. Any future handoff stage for Tarkin must emit *this*
structure byte-for-byte, so it is worth having it specified and tested independently of
any C code we cannot compile here.

Source of truth: ``pexpert/pexpert/arm64/boot.h`` (apple-oss-distributions/xnu),
fields Revision, Version, virtBase, physBase, memSize, topOfKernelData, Video (6 words),
machineType, deviceTreeP, deviceTreeLength, CommandLine[BOOT_LINE_LENGTH], bootFlags,
memSizeActual.

Honest limits:
  * ``BOOT_LINE_LENGTH`` = ``IBOOT_MAX_ENV_VAR_DATA_SIZE``, which is *not* in the public
    tree. 1024 is used as the default (the value XNU itself hardcodes for the simulator);
    pass your own with ``boot_line_length`` if you have a better source.
  * ``machineType`` has no documented value for MediaTek/arm64; it defaults to 0 and is
    reported as UNVERIFIED rather than guessed.
  * Nothing here starts a kernel. It only serialises a structure.

Tests: tests/test_boot_args.py
"""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_BOOT_LINE_LENGTH = 1024  # IBOOT_MAX_ENV_VAR_DATA_SIZE is not public; see docstring

# (kind, name) — kind drives size and alignment on LP64 / AArch64.
_FIELDS: tuple[tuple[str, str], ...] = (
    ("u16", "Revision"),
    ("u16", "Version"),
    ("u64", "virtBase"),
    ("u64", "physBase"),
    ("u64", "memSize"),
    ("u64", "topOfKernelData"),
    ("u64", "video.v_baseAddr"),
    ("u64", "video.v_display"),
    ("u64", "video.v_rowBytes"),
    ("u64", "video.v_width"),
    ("u64", "video.v_height"),
    ("u64", "video.v_depth"),
    ("u32", "machineType"),
    ("ptr", "deviceTreeP"),
    ("u32", "deviceTreeLength"),
    ("cmdline", "CommandLine"),
    ("u64", "bootFlags"),
    ("u64", "memSizeActual"),
)

_SIZES = {"u16": 2, "u32": 4, "u64": 8, "ptr": 8}


def compute_layout(boot_line_length: int = DEFAULT_BOOT_LINE_LENGTH) -> tuple[dict[str, int], int]:
    """Return ({field name: offset}, total size) for the ARM64 boot_args layout."""
    offsets: dict[str, int] = {}
    cursor = 0
    for kind, name in _FIELDS:
        if kind == "cmdline":
            size = boot_line_length
            align = 1
        else:
            size = _SIZES[kind]
            align = size
        cursor = (cursor + align - 1) & ~(align - 1)
        offsets[name] = cursor
        cursor += size
    size = (cursor + 7) & ~7
    return offsets, size


@dataclass
class Arm64BootArgs:
    """An ARM64 XNU boot_args block, serialisable with :meth:`pack`."""

    boot_line_length: int = DEFAULT_BOOT_LINE_LENGTH
    revision: int = 2  # kBootArgsRevision2: added bootFlags
    version: int = 2  # kBootArgsVersion2
    virt_base: int = 0
    phys_base: int = 0
    mem_size: int = 0
    top_of_kernel_data: int = 0
    video: tuple[int, int, int, int, int, int] = (0, 0, 0, 0, 0, 0)
    machine_type: int = 0
    device_tree_p: int = 0
    device_tree_length: int = 0
    command_line: str = ""
    boot_flags: int = 0
    mem_size_actual: int = 0
    extra: dict = field(default_factory=dict)

    # -- layout helpers -------------------------------------------------------
    @property
    def offsets(self) -> dict[str, int]:
        return compute_layout(self.boot_line_length)[0]

    @property
    def size(self) -> int:
        return compute_layout(self.boot_line_length)[1]

    def offset_of(self, name: str) -> int:
        try:
            return self.offsets[name]
        except KeyError as exc:  # pragma: no cover - programming error
            raise KeyError(f"no such boot_args field: {name}") from exc

    # -- encoding -------------------------------------------------------------
    def _cmdline_bytes(self) -> bytes:
        raw = self.command_line.encode("utf-8")
        limit = self.boot_line_length - 1
        if len(raw) > limit:
            raw = raw[:limit]
            # never end on a partial UTF-8 sequence
            while raw:
                try:
                    raw.decode("utf-8")
                    break
                except UnicodeDecodeError:
                    raw = raw[:-1]
        return raw + b"\x00" * (self.boot_line_length - len(raw))

    def pack(self) -> bytes:
        if not (0 <= self.video.__len__() == 6):
            raise ValueError("video must be a 6-tuple (baseAddr, display, rowBytes, width, height, depth)")
        buf = bytearray(self.size)
        struct.pack_into(">H", buf, self.offset_of("Revision"), self.revision)
        struct.pack_into(">H", buf, self.offset_of("Version"), self.version)
        for name, value in (
            ("virtBase", self.virt_base),
            ("physBase", self.phys_base),
            ("memSize", self.mem_size),
            ("topOfKernelData", self.top_of_kernel_data),
        ):
            struct.pack_into(">Q", buf, self.offset_of(name), value & 0xFFFFFFFFFFFFFFFF)
        for key, value in zip(
            ("v_baseAddr", "v_display", "v_rowBytes", "v_width", "v_height", "v_depth"), self.video
        ):
            struct.pack_into(">Q", buf, self.offset_of(f"video.{key}"), value & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into(">I", buf, self.offset_of("machineType"), self.machine_type & 0xFFFFFFFF)
        struct.pack_into(">Q", buf, self.offset_of("deviceTreeP"), self.device_tree_p & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into(">I", buf, self.offset_of("deviceTreeLength"), self.device_tree_length & 0xFFFFFFFF)
        start = self.offset_of("CommandLine")
        buf[start : start + self.boot_line_length] = self._cmdline_bytes()
        struct.pack_into(">Q", buf, self.offset_of("bootFlags"), self.boot_flags & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into(">Q", buf, self.offset_of("memSizeActual"), self.mem_size_actual & 0xFFFFFFFFFFFFFFFF)
        return bytes(buf)

    @classmethod
    def unpack(cls, blob: bytes, boot_line_length: int = DEFAULT_BOOT_LINE_LENGTH) -> "Arm64BootArgs":
        probe = cls(boot_line_length=boot_line_length)
        if len(blob) < probe.size:
            raise ValueError(f"blob too small: {len(blob)} < {probe.size}")

        def u64(name: str) -> int:
            return struct.unpack_from(">Q", blob, probe.offset_of(name))[0]

        def u32(name: str) -> int:
            return struct.unpack_from(">I", blob, probe.offset_of(name))[0]

        start = probe.offset_of("CommandLine")
        raw = blob[start : start + boot_line_length]
        cmdline = raw.split(b"\x00", 1)[0].decode("utf-8", "replace")
        return cls(
            boot_line_length=boot_line_length,
            revision=struct.unpack_from(">H", blob, probe.offset_of("Revision"))[0],
            version=struct.unpack_from(">H", blob, probe.offset_of("Version"))[0],
            virt_base=u64("virtBase"),
            phys_base=u64("physBase"),
            mem_size=u64("memSize"),
            top_of_kernel_data=u64("topOfKernelData"),
            video=tuple(  # type: ignore[arg-type]
                u64(f"video.{k}")
                for k in ("v_baseAddr", "v_display", "v_rowBytes", "v_width", "v_height", "v_depth")
            ),
            machine_type=u32("machineType"),
            device_tree_p=u64("deviceTreeP"),
            device_tree_length=u32("deviceTreeLength"),
            command_line=cmdline,
            boot_flags=u64("bootFlags"),
            mem_size_actual=u64("memSizeActual"),
        )

    # -- high-level helper ----------------------------------------------------
    @classmethod
    def for_handoff(
        cls,
        dtb: bytes,
        dtb_phys: int,
        phys_base: int,
        mem_size: int,
        kernel_top: int,
        command_line: str = "",
        machine_type: int = 0,
        boot_line_length: int = DEFAULT_BOOT_LINE_LENGTH,
    ) -> "Arm64BootArgs":
        """Assemble the block a loader would hand to XNU. No kernel is started."""
        return cls(
            boot_line_length=boot_line_length,
            virt_base=phys_base,  # identity mapping assumed at handoff — UNVERIFIED for Tarkin
            phys_base=phys_base,
            mem_size=mem_size,
            top_of_kernel_data=kernel_top,
            machine_type=machine_type,
            device_tree_p=dtb_phys,
            device_tree_length=len(dtb),
            command_line=command_line,
            boot_flags=0,
            mem_size_actual=mem_size,
        )


def _normalise(argv: list[str]) -> list[str]:
    """Join ``--cmdline VALUE`` into ``--cmdline=VALUE``.

    XNU boot arguments usually start with a dash (``-v keepsyms=1``), which argparse would
    otherwise mistake for an option name.
    """
    out: list[str] = []
    index = 0
    while index < len(argv):
        if argv[index] == "--cmdline" and index + 1 < len(argv):
            out.append(f"--cmdline={argv[index + 1]}")
            index += 2
            continue
        out.append(argv[index])
        index += 1
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build an ARM64 XNU boot_args block (no boot).")
    parser.add_argument("--dtb", type=Path, required=True, help="device tree blob to reference")
    parser.add_argument("--dtb-phys", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--phys-base", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--mem-size", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--kernel-top", type=lambda s: int(s, 0), required=True)
    parser.add_argument("--cmdline", default="")
    parser.add_argument("--boot-line-length", type=int, default=DEFAULT_BOOT_LINE_LENGTH)
    parser.add_argument("--out", type=Path, help="write the packed structure here")
    args = parser.parse_args(_normalise(argv))

    if args.out is not None and str(args.out).startswith("/dev/"):
        print("refusing to write into /dev", file=sys.stderr)
        return 2
    if not args.dtb.is_file():
        print(f"error: {args.dtb} is not a file", file=sys.stderr)
        return 1
    if args.mem_size <= 0 or args.boot_line_length <= 16:
        print("error: --mem-size must be > 0 and --boot-line-length > 16", file=sys.stderr)
        return 1

    dtb = args.dtb.read_bytes()
    if dtb[:4] != b"\xd0\x0d\xfe\xed":
        print("error: --dtb does not start with the FDT magic", file=sys.stderr)
        return 1

    block = Arm64BootArgs.for_handoff(
        dtb=dtb,
        dtb_phys=args.dtb_phys,
        phys_base=args.phys_base,
        mem_size=args.mem_size,
        kernel_top=args.kernel_top,
        command_line=args.cmdline,
        boot_line_length=args.boot_line_length,
    )
    packed = block.pack()
    if args.out is not None:
        args.out.write_bytes(packed)
        print(f"wrote {args.out} ({len(packed)} bytes)")
    print(f"layout: {block.size} bytes, CommandLine at 0x{block.offset_of('CommandLine'):x}, "
          f"bootFlags at 0x{block.offset_of('bootFlags'):x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
