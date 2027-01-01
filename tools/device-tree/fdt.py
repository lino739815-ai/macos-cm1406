"""Parseur et constructeur DTB (flattened device tree) minimal, stdlib uniquement.

Utilisé pour : lire le DT ChromeOS extrait de l'image de recovery (extract_dtb.py),
fabriquer la FIT depthcharge (boot/fit) et les fixtures de test.
Format : libfdt (token FDT_BEGIN_NODE=1, END_NODE=2, PROP=3, NOP=4, END=9).
"""
from __future__ import annotations

import struct

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9
FDT_VERSION = 17
FDT_LAST_COMP_VERSION = 16


class FDTError(ValueError):
    pass


def _align4(x: int) -> int:
    return (x + 3) & ~3


class Node:
    __slots__ = ("name", "props", "children")

    def __init__(self, name=""):
        self.name = name
        self.props = {}  # name -> bytes
        self.children = []

    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def find_path(self, path):
        node = self
        for part in path.strip("/").split("/") if path.strip("/") else []:
            node = node.child(part)
            if node is None:
                return None
        return node

    def prop_u32s(self, name):
        raw = self.props.get(name)
        if raw is None or len(raw) % 4:
            return []
        return list(struct.unpack(f">{len(raw)//4}I", raw)) if raw else []

    def prop_str(self, name):
        raw = self.props.get(name)
        if not raw:
            return ""
        return raw.split(b"\x00", 1)[0].decode("utf-8", "replace")

    def __repr__(self):
        return f"Node({self.name!r}, props={list(self.props)}, children={len(self.children)})"


def parse_dtb(data: bytes) -> Node:
    if len(data) < 40:
        raise FDTError("DTB trop court")
    (magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp,
     boot_cpuid, size_strings, size_struct) = struct.unpack_from(">10I", data, 0)
    if magic != FDT_MAGIC:
        raise FDTError(f"magic DTB invalide: {magic:#010x}")
    if totalsize > len(data):
        raise FDTError(f"totalsize {totalsize} > données {len(data)}")
    strings = data[off_strings : off_strings + size_strings]
    struct_end = off_struct + size_struct

    def get_str(idx):
        if idx >= len(strings):
            raise FDTError("offset de chaîne hors limites")
        end = strings.find(b"\x00", idx)
        return strings[idx : end if end >= 0 else len(strings)].decode("utf-8", "replace")

    root = None
    stack = []
    off = off_struct
    while off + 4 <= struct_end:
        (token,) = struct.unpack_from(">I", data, off)
        off += 4
        if token == FDT_BEGIN_NODE:
            end = data.find(b"\x00", off, struct_end)
            if end < 0:
                raise FDTError("nom de nœud non terminé")
            name = data[off:end].decode("utf-8", "replace")
            off = _align4(end + 1)  # end+1 relatif au début du blob : l'alignement FDT est sur le token suivant
            # _align4 ci-dessus est sur l'offset absolu dans le blob structuré, conforme libfdt (offsets absolus depuis le début du bloc struct, lui-même aligné 4)
            node = Node(name)
            if stack:
                stack[-1].children.append(node)
            elif root is None:
                root = node
            stack.append(node)
        elif token == FDT_END_NODE:
            if stack:
                stack.pop()
        elif token == FDT_PROP:
            if off + 8 > struct_end or not stack:
                raise FDTError("propriété hors limites")
            length, nameoff = struct.unpack_from(">II", data, off)
            off += 8
            if off + length > struct_end:
                raise FDTError("valeur de propriété hors limites")
            value = bytes(data[off : off + length])
            off += _align4(length)
            stack[-1].props[get_str(nameoff)] = value
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            raise FDTError(f"token inconnu {token} à {off-4}")
    if root is None:
        raise FDTError("aucun nœud racine")
    return root


def find_dtbs(data: bytes):
    """Balaye un blob pour toutes les signatures DTB plausibles. Retourne [(offset, totalsize)]."""
    out = []
    needle = struct.pack(">I", FDT_MAGIC)
    start = 0
    while True:
        i = data.find(needle, start)
        if i < 0:
            break
        if i + 40 <= len(data):
            totalsize = struct.unpack_from(">I", data, i + 4)[0]
            version = struct.unpack_from(">I", data, i + 20)[0]
            if 40 <= totalsize <= len(data) - i and 16 <= version <= 17:
                out.append((i, totalsize))
        start = i + 4
    return out


class Builder:
    """Construit un DTB : racine + nœuds + propriétés (strings dédoublonnées)."""

    def __init__(self):
        self._strings = bytearray(b"\x00")
        self._string_offsets = {"": 0}
        self._body = bytearray()

    def _str_off(self, s: str) -> int:
        if s not in self._string_offsets:
            self._string_offsets[s] = len(self._strings)
            self._strings += s.encode() + b"\x00"
        return self._string_offsets[s]

    def begin(self, name: str) -> "Builder":
        self._body += struct.pack(">I", FDT_BEGIN_NODE) + name.encode() + b"\x00"
        while len(self._body) % 4:
            self._body += b"\x00"
        return self

    def end_node(self) -> "Builder":
        self._body += struct.pack(">I", FDT_END_NODE)
        return self

    def finish(self) -> "Builder":
        """Ferme le nœud courant (racine incluse) par FDT_END_NODE ; build() ajoute FDT_END."""
        return self.end_node()

    def prop(self, name: str, value: bytes) -> "Builder":
        self._body += struct.pack(">III", FDT_PROP, len(value), self._str_off(name)) + value
        while len(self._body) % 4:
            self._body += b"\x00"
        return self

    def prop_u32(self, name: str, *values: int) -> "Builder":
        return self.prop(name, struct.pack(f">{len(values)}I", *[v & 0xFFFFFFFF for v in values]))

    def prop_u64(self, name: str, *values: int) -> "Builder":
        return self.prop(name, struct.pack(f">{len(values)}Q", *[v & 0xFFFFFFFFFFFFFFFF for v in values]))

    def prop_str(self, name: str, value: str) -> "Builder":
        return self.prop(name, value.encode() + b"\x00")

    def prop_empty(self, name: str) -> "Builder":
        return self.prop(name, b"")

    def build(self, boot_cpuid: int = 0) -> bytes:
        struct_block = bytes(self._body) + struct.pack(">I", FDT_END)
        while len(struct_block) % 4:
            struct_block += b"\x00"
        header_size = 40
        rsv_size = 16  # une entrée vide (0,0)
        off_mem_rsv = header_size
        off_struct = off_mem_rsv + rsv_size
        off_strings = off_struct + len(struct_block)
        totalsize = off_strings + len(self._strings)
        totalsize = (totalsize + 3) & ~3  # totalsize doit décrire le blob final, padding inclus
        header = struct.pack(
            ">10I", FDT_MAGIC, totalsize, off_struct, off_strings, off_mem_rsv,
            FDT_VERSION, FDT_LAST_COMP_VERSION, boot_cpuid, len(self._strings), len(struct_block),
        )
        rsv = struct.pack(">QQ", 0, 0)
        blob = header + rsv + struct_block + bytes(self._strings)
        return blob + b"\x00" * (totalsize - len(blob))
