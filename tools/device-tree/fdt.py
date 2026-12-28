"""Minimal Flat Device Tree (FDT / DTB) reader — Python standard library only.

Why this exists: MEDIATEK MAC must analyse the device tree of the Tarkin Chromebook
without depending on `dtc`, `fdtdump`, or any package. The parser is intentionally
small, strict, and fully unit-tested (tests/test_fdt.py).

It never writes anything and never executes device-specific code.
"""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterator

MAGIC = 0xD00DFEED
HEADER_SIZE = 40  # 10 big-endian u32, FDT version >= 17

TOK_BEGIN_NODE = 1
TOK_END_NODE = 2
TOK_PROP = 3
TOK_NOP = 4
TOK_END = 9


class FdtError(Exception):
    """Raised when a blob is not a valid FDT, or is truncated."""


def _align4(offset: int) -> int:
    return (offset + 3) & ~3


def _cstr(raw: bytes) -> bytes:
    return raw.split(b"\x00", 1)[0]


class Property:
    """A named property whose value is raw bytes (DTB properties are untyped)."""

    __slots__ = ("name", "value")

    def __init__(self, name: str, value: bytes) -> None:
        self.name = name
        self.value = value

    def as_string(self) -> str:
        return _cstr(self.value).decode("utf-8", "replace")

    def as_strlist(self) -> list[str]:
        return [s.decode("utf-8", "replace") for s in self.value.split(b"\x00") if s]

    def as_u32(self) -> list[int]:
        if len(self.value) % 4:
            raise FdtError(f"property {self.name!r} is not a u32 array")
        return list(struct.unpack(f">{len(self.value) // 4}I", self.value))

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Property({self.name!r}, {self.value!r})"


class Node:
    """A device tree node: a name, ordered properties, and ordered children."""

    __slots__ = ("name", "parent", "props", "children")

    def __init__(self, name: str, parent: "Node | None" = None) -> None:
        self.name = name
        self.parent = parent
        self.props: dict[str, Property] = {}
        self.children: list[Node] = []

    # -- identity ---------------------------------------------------------
    @property
    def basename(self) -> str:
        """Node name without the unit address (``mmc@11230000`` -> ``mmc``)."""
        return self.name.split("@", 1)[0]

    @property
    def path(self) -> str:
        if self.parent is None:
            return "/"
        parts: list[str] = []
        node: Node | None = self
        while node is not None and node.parent is not None:
            parts.append(node.name)
            node = node.parent
        return "/" + "/".join(reversed(parts))

    # -- access -----------------------------------------------------------
    def get(self, name: str) -> Property | None:
        return self.props.get(name)

    def string(self, name: str, default: str = "") -> str:
        prop = self.props.get(name)
        return prop.as_string() if prop else default

    def strlist(self, name: str) -> list[str]:
        prop = self.props.get(name)
        return prop.as_strlist() if prop else []

    def u32(self, name: str, default: list[int] | None = None) -> list[int]:
        prop = self.props.get(name)
        if prop is None:
            return list(default or [])
        return prop.as_u32()

    def compatible(self) -> list[str]:
        return self.strlist("compatible")

    def is_compatible_with(self, *names: str) -> bool:
        return any(name in self.compatible() for name in names)

    def walk(self) -> Iterator["Node"]:
        yield self
        for child in self.children:
            yield from child.walk()

    def cells(self, address_cells: bool) -> int:
        """Read #address-cells / #size-cells, defaulting to the DT spec (2 / 1)."""
        key = "#address-cells" if address_cells else "#size-cells"
        prop = self.props.get(key)
        if prop is not None:
            values = prop.as_u32()
            if values:
                return values[0]
        if self.parent is not None:
            return self.parent.cells(address_cells)
        return 2 if address_cells else 1

    def reg(self) -> list[tuple[int, int]]:
        """Decode ``reg`` using the *parent* bus cell counts. Best effort by design."""
        prop = self.props.get("reg")
        if prop is None or self.parent is None:
            return []
        words = prop.as_u32()
        a_cells = self.parent.cells(True)
        s_cells = self.parent.cells(False)
        stride = a_cells + s_cells
        if stride <= 0 or len(words) % stride:
            raise FdtError(f"reg of {self.path} does not match its parent cells")
        out: list[tuple[int, int]] = []
        for i in range(0, len(words), stride):
            base = 0
            for word in words[i : i + a_cells]:
                base = (base << 32) | word
            size = 0
            for word in words[i + a_cells : i + stride]:
                size = (size << 32) | word
            out.append((base, size))
        return out

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Node({self.path!r}, props={len(self.props)}, children={len(self.children)})"


def parse(data: bytes) -> Node:
    """Parse an FDT blob and return its root node."""
    if len(data) < HEADER_SIZE:
        raise FdtError("blob shorter than an FDT header")
    (
        magic,
        totalsize,
        off_struct,
        off_strings,
        _off_rsvmap,
        version,
        _last_comp,
        _boot_cpuid,
        size_strings,
        size_struct,
    ) = struct.unpack_from(">10I", data, 0)

    if magic != MAGIC:
        raise FdtError(f"bad magic 0x{magic:08x} (expected 0x{MAGIC:08x})")
    if version < 17:
        raise FdtError(f"FDT version {version} unsupported (need >= 17)")
    if totalsize > len(data):
        raise FdtError(f"totalsize {totalsize} exceeds blob length {len(data)}")
    if off_struct + size_struct > len(data) or off_strings + size_strings > len(data):
        raise FdtError("structure or strings block out of bounds")

    block = data[off_struct : off_struct + size_struct]
    strings = data[off_strings : off_strings + size_strings]

    root: Node | None = None
    stack: list[Node] = []
    pos = 0

    while pos < len(block):
        (token,) = struct.unpack_from(">I", block, pos)
        pos += 4

        if token == TOK_BEGIN_NODE:
            end = block.find(b"\x00", pos)
            if end < 0:
                raise FdtError("unterminated node name")
            name = block[pos:end].decode("utf-8", "replace") or "/"
            pos = _align4(end + 1)
            node = Node(name, stack[-1] if stack else None)
            if stack:
                stack[-1].children.append(node)
            elif root is None:
                root = node
            else:
                raise FdtError("second root node")
            stack.append(node)

        elif token == TOK_END_NODE:
            if not stack:
                raise FdtError("END_NODE without BEGIN_NODE")
            stack.pop()

        elif token == TOK_PROP:
            length, nameoff = struct.unpack_from(">II", block, pos)
            pos += 8
            if nameoff >= len(strings):
                raise FdtError("property name offset out of bounds")
            end = strings.find(b"\x00", nameoff)
            if end < 0:
                raise FdtError("unterminated property name")
            name = strings[nameoff:end].decode("utf-8", "replace")
            if pos + length > len(block):
                raise FdtError(f"property {name!r} value out of bounds")
            value = block[pos : pos + length]
            pos = _align4(pos + length)
            if not stack:
                raise FdtError(f"property {name!r} outside a node")
            stack[-1].props[name] = Property(name, value)

        elif token == TOK_NOP:
            continue

        elif token == TOK_END:
            break

        else:
            raise FdtError(f"unknown token {token} at offset {pos - 4}")

    if root is None:
        raise FdtError("no root node found")
    if stack:
        raise FdtError("unbalanced nodes: missing END_NODE")
    return root


def load(path: str | Path) -> Node:
    return parse(Path(path).read_bytes())


def find_nodes(root: Node, *compatible: str) -> list[Node]:
    return [node for node in root.walk() if node.is_compatible_with(*compatible) and node.parent]


def find_path(root: Node, path: str) -> Node | None:
    if path in ("/", ""):
        return root
    node = root
    for part in path.strip("/").split("/"):
        for child in node.children:
            if child.name == part:
                node = child
                break
        else:
            return None
    return node
