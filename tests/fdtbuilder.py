"""Build FDT/DTB blobs in memory — used only by the unit tests.

This is deliberately a *test* helper: it exists so that `tools/device-tree/fdt.py`
can be verified without any binary fixture checked into git, and without `dtc`.

Property values accepted by `build`:
    bytes                     -> raw
    str                       -> NUL-terminated string
    list[str]                 -> string list (NUL-separated, terminated)
    ("u32", [ints])           -> big-endian u32 array
    ("cells", [ints])         -> alias of u32
    True                      -> empty property (boolean)
"""

from __future__ import annotations

import struct

MAGIC = 0xD00DFEED

TOK_BEGIN_NODE = 1
TOK_END_NODE = 2
TOK_PROP = 3
TOK_END = 9


def _align4(data: bytearray) -> None:
    while len(data) % 4:
        data.append(0)


def _encode(value) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode("utf-8") + b"\x00"
    if value is True:
        return b""
    if isinstance(value, tuple) and len(value) == 2 and value[0] in ("u32", "cells"):
        ints = value[1]
        return struct.pack(f">{len(ints)}I", *ints)
    if isinstance(value, (list, tuple)) and value and all(isinstance(v, str) for v in value):
        return b"".join(v.encode("utf-8") + b"\x00" for v in value)
    raise TypeError(f"unsupported property value: {value!r}")


class _Strings:
    def __init__(self) -> None:
        self.data = bytearray()
        self.offsets: dict[str, int] = {}

    def offset(self, name: str) -> int:
        if name not in self.offsets:
            self.offsets[name] = len(self.data)
            self.data.extend(name.encode("utf-8") + b"\x00")
        return self.offsets[name]


def build(root: dict) -> bytes:
    """Return a complete DTB blob. `root` = {"name": "", "props": {...}, "children": [...]}."""
    strings = _Strings()
    block = bytearray()

    def emit(node: dict) -> None:
        name = node.get("name", "")
        block.extend(struct.pack(">I", TOK_BEGIN_NODE))
        block.extend(name.encode("utf-8") + b"\x00")
        _align4(block)
        for prop_name, value in node.get("props", {}).items():
            raw = _encode(value)
            block.extend(struct.pack(">III", TOK_PROP, len(raw), strings.offset(prop_name)))
            block.extend(raw)
            _align4(block)
        for child in node.get("children", []):
            emit(child)
        block.extend(struct.pack(">I", TOK_END_NODE))

    emit(root)
    block.extend(struct.pack(">I", TOK_END))

    off_rsvmap = 40
    off_struct = off_rsvmap + 16
    off_strings = off_struct + len(block)
    totalsize = off_strings + len(strings.data)

    header = struct.pack(
        ">10I",
        MAGIC,
        totalsize,
        off_struct,
        off_strings,
        off_rsvmap,
        17,  # version
        16,  # last_comp_version
        0,  # boot_cpuid_phys
        len(strings.data),
        len(block),
    )
    return bytes(header) + b"\x00" * 16 + bytes(block) + bytes(strings.data)


def tarkin_like_tree() -> dict:
    """A small tree that mimics the shape of a Chromebook device tree (test fixture)."""
    return {
        "name": "",
        "props": {
            "#address-cells": ("u32", [2]),
            "#size-cells": ("u32", [2]),
            "model": "Test Chromebook (fixture)",
            "compatible": ["test,tarkin-fixture", "test,skywalker"],
        },
        "children": [
            {
                "name": "memory@40000000",
                "props": {
                    "device_type": "memory",
                    "reg": ("u32", [0, 0x40000000, 0, 0x80000000]),
                },
            },
            {
                "name": "interrupt-controller@c000000",
                "props": {
                    "compatible": ["arm,gic-v3"],
                    "interrupt-controller": True,
                    "#interrupt-cells": ("u32", [3]),
                    "reg": ("u32", [0, 0x0C000000, 0, 0x40000]),
                },
            },
            {
                "name": "mmc@11230000",
                "props": {
                    "compatible": ["mediatek,mt8189-mmc", "mediatek,mtk-sd"],
                    "reg": ("u32", [0, 0x11230000, 0, 0x1000]),
                    "bus-width": ("u32", [8]),
                    "interrupts": ("u32", [0, 79, 4]),
                },
            },
            {
                "name": "i2c@11d00000",
                "props": {
                    "compatible": ["mediatek,mt8189-i2c"],
                    "reg": ("u32", [0, 0x11D00000, 0, 0x1000]),
                },
            },
            {
                "name": "usb@11200000",
                "props": {
                    "compatible": ["mediatek,mt8189-xhci", "generic-xhci"],
                    "reg": ("u32", [0, 0x11200000, 0, 0x10000]),
                },
            },
            {
                "name": "wifi@18000000",
                "props": {
                    "compatible": ["mediatek,mt7925"],
                    "reg": ("u32", [0, 0x18000000, 0, 0x100000]),
                },
            },
            {
                "name": "chosen",
                "props": {
                    "bootargs": "console=ttyS0,115200",
                    "stdout-path": "/serial@11002000",
                },
            },
            {
                "name": "reserved-memory",
                "props": {"#address-cells": ("u32", [2]), "#size-cells": ("u32", [2])},
                "children": [
                    {
                        "name": "ramoops@b0000000",
                        "props": {
                            "compatible": ["ramoops"],
                            "reg": ("u32", [0, 0xB0000000, 0, 0x100000]),
                        },
                    }
                ],
            },
            {
                "name": "serial@11002000",
                "props": {
                    "compatible": ["mediatek,mt8189-uart", "ns16550a"],
                    "reg": ("u32", [0, 0x11002000, 0, 0x1000]),
                },
            },
        ],
    }


def gicv2_tree() -> dict:
    """A tree with a GIC-400 (GICv2), to check generation detection."""
    return {
        "name": "",
        "props": {"#address-cells": ("u32", [1]), "#size-cells": ("u32", [1]), "model": "gicv2"},
        "children": [
            {
                "name": "interrupt-controller@ff841000",
                "props": {
                    "compatible": ["arm,gic-400"],
                    "interrupt-controller": True,
                    "reg": ("u32", [0xFF841000, 0x1000]),
                },
            }
        ],
    }
