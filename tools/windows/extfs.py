"""Pure-Python ext2/ext4 reader (for the recovery rootfs) and ext2 writer
(for our installer rootfs partition). Stdlib only -- no mkfs, no debugfs,
no 7-Zip needed on Windows.

Reader: handles the ext4 feature set used by ChromeOS root filesystems
(4096-byte blocks, extents incl. multi-level trees,indexed directories,
indirect blocks as a fallback, fast/slow symlinks). Checksums and xattrs
are ignored; inline_data volumes are refused loudly.

Writer: emits a plain ext2 volume (no extents/journal features) that the
stock kernel's ext4 driver mounts as ext2. Layout: 4096-byte blocks,
8192 inodes/group, direct + single/double indirect blocks, linear
directories. Deterministic output (fixed timestamps).
"""

from __future__ import annotations

import os
import struct
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

BLOCK_SIZE = 4096
INODE_SIZE = 128
INODES_PER_GROUP = 8192
BLOCKS_PER_GROUP = 32768
FIRST_INO = 11
FIXED_TIME = 1700000000

S_IFMT = 0o170000
S_IFDIR = 0o040000
S_IFREG = 0o100000
S_IFLNK = 0o120000

EXT4_EXTENTS_FL = 0x80000
EXT4_INDEX_FL = 0x1000
INCOMPAT_64BIT = 0x80
INCOMPAT_INLINE_DATA = 0x8000


class ExtFSError(ValueError):
    """Unsupported/invalid filesystem: nothing was read or written."""


# ===================================================================== reader


class _Inode:
    __slots__ = ("mode", "size", "links", "flags", "blocks512", "iblock")

    def __init__(self, mode, size, links, flags, blocks512, iblock):
        self.mode = mode
        self.size = size
        self.links = links
        self.flags = flags
        self.blocks512 = blocks512
        self.iblock = iblock  # 60 raw bytes

    @property
    def kind(self) -> int:
        return self.mode & S_IFMT


class ExtFSReader:
    """Read-only ext2/3/4 access over a file object at a byte offset."""

    def __init__(self, f, base: int = 0, max_bytes: Optional[int] = None):
        self.f = f
        self.base = base
        self.max_bytes = max_bytes
        try:
            self._init_super(base)
            return
        except ExtFSError:
            pass
        # Some partition images pad the filesystem start (alignment):
        # probe for the superblock magic in the first MiBs and retry.
        probed = self._probe_bases(base)
        for cand in probed:
            try:
                self._init_super(cand)
                return
            except ExtFSError:
                continue
        raise ExtFSError(
            f"no ext superblock found at partition start or probed offsets "
            f"(candidates tried: {[c - base for c in probed]})")

    def _probe_bases(self, base: int) -> List[int]:
        """Candidate fs-start offsets: superblock magic (0xEF53 little-endian
        bytes 53 EF) at fs_start+1024+56. Searches the first 64 MiB at any
        offset (padding/alignment surprises), aligned candidates first;
        full initialization validation rejects false positives."""
        limit = self.max_bytes or (64 * 1024 * 1024)
        scan = min(limit, 64 * 1024 * 1024)
        self.f.seek(base)
        data = self.f.read(scan)
        out: List[int] = []
        start = 0
        while len(out) < 32:
            off = data.find(b"\x53\xef", start)
            if off < 0:
                break
            if off >= 1080:
                cand = base + off - 1080
                if cand not in out:
                    out.append(cand)
            start = off + 1
        out.sort(key=lambda c: (0 if (c - base) % 1024 == 0 else 1, c))
        return out

    def _init_super(self, base: int) -> None:
        self.base = base
        f = self.f
        f.seek(base + 1024)
        sb = f.read(1024)
        if len(sb) < 1024:
            raise ExtFSError("superblock truncated")
        magic = struct.unpack_from("<H", sb, 56)[0]  # s_magic
        if magic != 0xEF53:
            raise ExtFSError(f"bad ext superblock magic 0x{magic:04x}")
        incompat = struct.unpack_from("<I", sb, 96)[0]  # s_feature_incompat
        if incompat & INCOMPAT_INLINE_DATA:
            raise ExtFSError("inline_data ext4 volumes are not supported by this reader")
        self.inodes_count = struct.unpack_from("<I", sb, 0)[0]
        self.blocks_count = struct.unpack_from("<I", sb, 4)[0]
        self.first_data_block = struct.unpack_from("<I", sb, 20)[0]
        log_bs = struct.unpack_from("<I", sb, 24)[0]
        self.block_size = 1024 << log_bs
        if self.block_size not in (1024, 2048, 4096):
            raise ExtFSError(f"implausible block size log {log_bs}")
        self.blocks_per_group = struct.unpack_from("<I", sb, 32)[0]
        self.inodes_per_group = struct.unpack_from("<I", sb, 40)[0]
        rev = struct.unpack_from("<I", sb, 76)[0]  # s_rev_level
        self.inode_size = struct.unpack_from("<H", sb, 88)[0]  # s_inode_size if rev >= 1 else 128
        if self.inode_size < 128:
            self.inode_size = 128
        self.desc_size = 32
        self._gdt_block = self.first_data_block + 1
        candidates: List[int] = []
        if incompat & INCOMPAT_64BIT:
            cand = struct.unpack_from("<H", sb, 254)[0]
            if cand >= 32:
                candidates.append(cand)
            candidates += [64, 32]
        else:
            candidates = [32]
        last_err: Optional[Exception] = None
        for ds in dict.fromkeys(candidates):
            try:
                self._try_desc_size(ds)
                self.desc_size = ds
                root = self.read_inode(2)
                if root.kind != S_IFDIR:
                    raise ExtFSError("root inode is not a directory")
                break
            except Exception as exc:  # noqa: BLE001 - try next candidate
                last_err = exc
        else:
            raise ExtFSError(f"cannot parse group descriptors: {last_err}")

    # -- low level helpers -------------------------------------------------

    def _read_at(self, offset: int, size: int) -> bytes:
        self.f.seek(self.base + offset)
        return self.f.read(size)

    def _read_block(self, phys: int) -> bytes:
        if phys < 0 or phys >= self.blocks_count:
            raise ExtFSError(f"block {phys} out of range (count {self.blocks_count})")
        return self._read_at(phys * self.block_size, self.block_size)

    def _group_desc(self, group: int) -> Tuple[int, int, int]:
        """(block_bitmap, inode_bitmap, inode_table) physical blocks."""
        off = self._gdt_block * self.block_size + group * self.desc_size
        raw = self._read_at(off, self.desc_size)
        if len(raw) < 32:
            raise ExtFSError("group descriptor truncated")
        bb, ib, it = struct.unpack_from("<III", raw, 0)
        if self.desc_size >= 64:
            bb_hi, ib_hi, it_hi = struct.unpack_from("<III", raw, 32)
            bb |= bb_hi << 32
            ib |= ib_hi << 32
            it |= it_hi << 32
        return bb, ib, it

    def _try_desc_size(self, ds: int) -> None:
        saved = self.desc_size
        self.desc_size = ds
        try:
            bb, ib, it = self._group_desc(0)
            for v in (bb, ib, it):
                if v == 0 or v >= self.blocks_count:
                    raise ExtFSError("implausible group descriptor")
        finally:
            self.desc_size = saved

    def read_inode(self, ino: int) -> _Inode:
        group = (ino - 1) // self.inodes_per_group
        index = (ino - 1) % self.inodes_per_group
        _bb, _ib, table = self._group_desc(group)
        off = table * self.block_size + index * self.inode_size
        raw = self._read_at(off, 128)
        if len(raw) < 128:
            raise ExtFSError(f"inode {ino} truncated")
        mode, _uid, size_lo = struct.unpack_from("<HHI", raw, 0)
        _at, _ct, _mt, _dt = struct.unpack_from("<IIII", raw, 8)
        _gid, links = struct.unpack_from("<HH", raw, 24)
        blocks_lo, = struct.unpack_from("<I", raw, 28)
        flags, = struct.unpack_from("<I", raw, 32)
        iblock = raw[40:100]
        size = size_lo
        if (mode & S_IFMT) == S_IFREG:
            size_hi, = struct.unpack_from("<I", raw, 108)
            size |= size_hi << 32
        return _Inode(mode, size, links, flags, blocks_lo, iblock)

    # -- block mapping ------------------------------------------------------

    def _extent_entries(self, node_bytes: bytes) -> List[Tuple[int, Optional[int], int]]:
        """Parse one extent-table node (inode area or a leaf/index block).

        Returns (logical, physical|None-if-unwritten, length) triples."""
        magic, entries, _max, depth = struct.unpack_from("<HHHH", node_bytes, 0)
        if magic != 0xF30A:
            raise ExtFSError("bad extent header magic")
        out: List[Tuple[int, Optional[int], int]] = []
        pos = 12
        for _ in range(entries):
            if depth == 0:
                ee_block, ee_len, ee_hi, ee_lo = struct.unpack_from("<IHHI", node_bytes, pos)
                phys = ee_lo | (ee_hi << 32)
                if ee_len > 32768:
                    out.append((ee_block, None, ee_len - 32768))
                elif ee_len > 0:
                    out.append((ee_block, phys, ee_len))
            else:
                _ei_block, ei_lo, ei_hi, _u = struct.unpack_from("<IIHH", node_bytes, pos)
                leaf = ei_lo | (ei_hi << 32)
                out.extend(self._extent_entries(self._read_block(leaf)))
            pos += 12
        return out

    def _block_map(self, inode: _Inode) -> Dict[int, Optional[int]]:
        """logical block -> physical block (None = unwritten/zero)."""
        mapping: Dict[int, Optional[int]] = {}
        if inode.flags & EXT4_EXTENTS_FL:
            for logical, phys, length in self._extent_entries(inode.iblock):
                for i in range(length):
                    mapping[logical + i] = None if phys is None else phys + i
            return mapping
        ptrs = struct.unpack("<15I", inode.iblock)
        for i in range(12):
            if ptrs[i]:
                mapping[i] = ptrs[i]
        ppb = self.block_size // 4

        def indirect(block_no: int, logical_base: int, level: int) -> int:
            """Walk an indirect subtree; always advance logical_base by the
            full span (sparse holes included). Returns the next logical."""
            if level == 1:
                if block_no:
                    ptr_list = struct.unpack(f"<{ppb}I", self._read_block(block_no))
                    for i, p in enumerate(ptr_list):
                        if p:
                            mapping[logical_base + i] = p
                return logical_base + ppb
            if block_no:
                ptr_list = struct.unpack(f"<{ppb}I", self._read_block(block_no))
                for p in ptr_list:
                    logical_base = indirect(p, logical_base, level - 1)
                return logical_base
            return logical_base + ppb ** level

        nxt = indirect(ptrs[12], 12, 1)
        nxt = indirect(ptrs[13], nxt, 2)
        indirect(ptrs[14], nxt, 3)
        return mapping

    def _data_blocks(self, inode: _Inode) -> List[bytes]:
        """All data blocks of a file/dir in logical order (zeros padded)."""
        nblocks = (inode.size + self.block_size - 1) // self.block_size
        mapping = self._block_map(inode)
        blocks = []
        for logical in range(nblocks):
            phys = mapping.get(logical)
            blocks.append(b"\x00" * self.block_size if phys is None else self._read_block(phys))
        return blocks

    # -- high level API -----------------------------------------------------

    def read_bytes(self, path: str) -> bytes:
        inode = self._lookup(path)
        if inode.kind == S_IFLNK:
            return self.readlink_inode(inode).encode("utf-8", "surrogateescape")
        if inode.kind != S_IFREG:
            raise ExtFSError(f"{path}: not a regular file")
        return b"".join(self._data_blocks(inode))[:inode.size]

    def read_bytes_follow(self, path: str) -> bytes:
        """Regular-file bytes at path, following a final symlink too."""
        inode = self._lookup(path, follow_final=True)
        if inode.kind != S_IFREG:
            raise ExtFSError(f"{path}: not a regular file")
        return b"".join(self._data_blocks(inode))[:inode.size]

    def read_to_file(self, path: str, out) -> int:
        inode = self._lookup(path)
        if inode.kind != S_IFREG:
            raise ExtFSError(f"{path}: not a regular file")
        remaining = inode.size
        written = 0
        for block in self._data_blocks(inode):
            if remaining <= 0:
                break
            chunk = block[:remaining]
            out.write(chunk)
            written += len(chunk)
            remaining -= len(chunk)
        return written

    def readlink_inode(self, inode: _Inode) -> str:
        if inode.blocks512 == 0:
            raw = inode.iblock[:inode.size]
        else:
            raw = b"".join(self._data_blocks(inode))[:inode.size]
        return raw.decode("utf-8", "surrogateescape")

    def readlink(self, path: str) -> str:
        inode = self._lookup(path)
        if inode.kind != S_IFLNK:
            raise ExtFSError(f"{path}: not a symlink")
        return self.readlink_inode(inode)

    def stat(self, path: str) -> Tuple[int, int]:
        inode = self._lookup(path)
        return inode.mode, inode.size

    def listdir(self, path: str) -> List[Tuple[str, int, int]]:
        """(name, inode, file_type) entries of a directory (no '.'/'..')."""
        inode = self._lookup(path, follow_final=True)
        if inode.kind != S_IFDIR:
            raise ExtFSError(f"{path}: not a directory")
        return self._listdir_inode(inode)

    def _listdir_inode(self, inode: _Inode) -> List[Tuple[str, int, int]]:
        entries: List[Tuple[str, int, int]] = []
        blocks = self._data_blocks(inode)
        for idx, data in enumerate(blocks):
            if inode.flags & EXT4_INDEX_FL:
                if idx == 0:
                    # dx root block: fake '.'/'..' + index only, the leaf
                    # dirents live in blocks >= 1 (kernel make_index_block
                    # sets the first index entry's block to 1).
                    continue
                if self._is_dx_internal(data):
                    continue  # dx internal node: index only, no leaf entries
            entries.extend(self._parse_dir_block(data, 0))
        return [(n, i, t) for (n, i, t) in entries if n not in (".", "..")]

    @staticmethod
    def _is_dx_internal(data: bytes) -> bool:
        """True for a dx internal node block: it starts with a fake
        dirent {inode=0, rec_len=blocksize, name_len=0, file_type=0}
        followed by the dx_countlimit (kernel dx_node layout; e2fsck
        set_int_node does the same). A leaf block whose FIRST entry is
        deleted also starts with inode=0 but its rec_len is the deleted
        entry's own span (< blocksize unless it is the only entry), so
        the full-block rec_len is required -- a plain inode==0 test
        would wrongly skip such leaf blocks."""
        if len(data) < 16:
            return False
        ino, rec_len, name_len, ftype = struct.unpack_from("<IHBB", data, 0)
        return ino == 0 and rec_len == len(data) and name_len == 0 and ftype == 0

    @staticmethod
    def _parse_dir_block(data: bytes, pos: int) -> List[Tuple[str, int, int]]:
        out = []
        end = len(data)
        while pos + 8 <= end:
            ino, rec_len, name_len, ftype = struct.unpack_from("<IHBB", data, pos)
            if rec_len < 8 or rec_len % 4 != 0 or pos + rec_len > end + 4:
                break
            if ino and name_len and pos + 8 + name_len <= end:
                name = data[pos + 8:pos + 8 + name_len].decode("utf-8", "surrogateescape")
                out.append((name, ino, ftype))
            pos += rec_len
        return out

    def _lookup(self, path: str, follow_final: bool = False) -> _Inode:
        """Resolve a path to an inode, following symlinks in intermediate
        components (ChromeOS rootfs is merged-/usr: /bin, /lib, /sbin are
        symlinks to /usr/...). Relative targets resolve against the
        containing directory; the final component is followed only when
        follow_final is set (lstat semantics otherwise)."""
        parts = [p for p in path.split("/") if p not in ("", ".")]
        stack: List[_Inode] = [self.read_inode(2)]
        queue = list(parts)
        hops = 0
        while queue:
            comp = queue.pop(0)
            if comp == "..":
                if len(stack) > 1:
                    stack.pop()
                continue
            found = None
            for name, ino, _t in self._listdir_inode(stack[-1]):
                if name == comp:
                    found = self.read_inode(ino)
                    break
            if found is None:
                raise ExtFSError(f"path not found: {path}")
            is_final = not queue
            if found.kind == S_IFLNK and (not is_final or follow_final):
                hops += 1
                if hops > 40:
                    raise ExtFSError(f"too many symlinks resolving {path}")
                target = self.readlink_inode(found)
                tparts = [p for p in target.split("/") if p not in ("", ".")]
                if target.startswith("/"):
                    stack = [self.read_inode(2)]
                queue = tparts + queue
                continue
            if is_final:
                return found
            if found.kind != S_IFDIR:
                raise ExtFSError(f"{path}: component {comp} is not a directory")
            stack.append(found)
        return stack[-1]

    def extract_tree(self, src_path: str, dest_dir: Path) -> Dict[str, str]:
        """Recursively extract a tree into dest_dir (created as needed).

        Symlinks are NOT created on the host (Windows may refuse them);
        instead a {relative_posix_path: target} map is returned for the
        writer. Returns the symlink map."""
        dest_dir = Path(dest_dir)
        dest_dir.mkdir(parents=True, exist_ok=True)
        symlinks: Dict[str, str] = {}
        stack: List[Tuple[str, Path]] = [(src_path.rstrip("/") or "/", dest_dir)]
        while stack:
            src, dst = stack.pop()
            for name, ino, ftype in self.listdir(src):
                child_src = (src.rstrip("/") + "/" + name) if src != "/" else "/" + name
                child_dst = dst / name
                inode = self.read_inode(ino)
                kind = inode.kind
                if kind == S_IFDIR:
                    child_dst.mkdir(parents=True, exist_ok=True)
                    stack.append((child_src, child_dst))
                elif kind == S_IFLNK:
                    rel = child_dst.relative_to(dest_dir).as_posix()
                    symlinks[rel] = self.readlink_inode(inode)
                elif kind == S_IFREG:
                    child_dst.parent.mkdir(parents=True, exist_ok=True)
                    with open(child_dst, "wb") as out:
                        remaining = inode.size
                        for block in self._data_blocks(inode):
                            if remaining <= 0:
                                break
                            out.write(block[:remaining])
                            remaining -= len(block[:remaining])
                else:
                    raise ExtFSError(f"{child_src}: unsupported file type 0o{kind:o}")
        return symlinks


# ====================================================================== writer


class _Node:
    __slots__ = ("rel", "kind", "mode", "size", "target", "children",
                 "ino", "links", "direct", "single", "double", "nblocks512")

    def __init__(self, rel: str, kind: int, mode: int, size: int = 0,
                 target: Optional[str] = None):
        self.rel = rel            # posix relative path, "" for root
        self.kind = kind          # S_IFDIR / S_IFREG / S_IFLNK
        self.mode = mode          # permission bits only
        self.size = size
        self.target = target
        self.children: List[str] = []
        self.ino = 0
        self.links = 1
        self.direct: List[int] = []
        self.single = 0
        self.double = 0
        self.nblocks512 = 0


class Ext2Writer:
    """Build an ext2 image from a staging directory tree.

    symlinks_extra: {posix_rel_path: target} for symlinks that could not be
    created on the host during extraction (Windows). mode_overrides:
    {posix_rel_path: permission bits} (host modes are unreliable on Windows).
    """

    def __init__(self, staging: Path, out_path: Path,
                 symlinks_extra: Optional[Dict[str, str]] = None,
                 mode_overrides: Optional[Dict[str, int]] = None,
                 volume_label: str = "INSTALLER"):
        self.staging = Path(staging)
        self.out_path = Path(out_path)
        self.symlinks_extra = dict(symlinks_extra or {})
        self.mode_overrides = dict(mode_overrides or {})
        self.volume_label = volume_label
        self.nodes: Dict[str, _Node] = {}
        self._scan()

    # -- staging scan -------------------------------------------------------

    def _scan(self) -> None:
        root = _Node("", S_IFDIR, 0o755)
        self.nodes[""] = root
        for dirpath, dirnames, filenames in os.walk(self.staging):
            rel_dir = os.path.relpath(dirpath, self.staging)
            rel_dir = "" if rel_dir == "." else Path(rel_dir).as_posix()
            parent = self.nodes[rel_dir]
            for name in list(dirnames):
                full = Path(dirpath) / name
                rel = (rel_dir + "/" + name) if rel_dir else name
                if full.is_symlink():
                    dirnames.remove(name)
                    self._add_link(rel, full)
                else:
                    node = _Node(rel, S_IFDIR, self._mode(rel, 0o755))
                    self.nodes[rel] = node
                    parent.children.append(name)
            for name in filenames:
                full = Path(dirpath) / name
                rel = (rel_dir + "/" + name) if rel_dir else name
                if full.is_symlink():
                    self._add_link(rel, full)
                else:
                    size = full.stat().st_size
                    node = _Node(rel, S_IFREG, self._mode(rel, 0o644), size=size)
                    self.nodes[rel] = node
                    parent.children.append(name)
        for rel, target in sorted(self.symlinks_extra.items()):
            if rel in self.nodes:
                continue
            parent_rel = rel.rsplit("/", 1)[0] if "/" in rel else ""
            if parent_rel not in self.nodes:
                raise ExtFSError(f"symlink {rel}: parent dir missing in staging")
            self.nodes[rel] = _Node(rel, S_IFLNK, 0o777, size=len(target), target=target)
            self.nodes[parent_rel].children.append(rel.rsplit("/", 1)[-1])
        # link counts for directories
        for node in self.nodes.values():
            if node.kind == S_IFDIR:
                sub = sum(1 for c in node.children
                          if self.nodes[(node.rel + "/" + c) if node.rel else c].kind == S_IFDIR)
                node.links = 2 + sub

    def _add_link(self, rel: str, full: Path) -> None:
        target = os.readlink(full)
        parent_rel = rel.rsplit("/", 1)[0] if "/" in rel else ""
        self.nodes[rel] = _Node(rel, S_IFLNK, 0o777, size=len(target), target=target)
        self.nodes[parent_rel].children.append(rel.rsplit("/", 1)[-1])

    def _mode(self, rel: str, default: int) -> int:
        return self.mode_overrides.get(rel, default)

    # -- layout -------------------------------------------------------------

    def _assign_inodes(self) -> None:
        self.nodes["lost+found"] = _Node("lost+found", S_IFDIR, 0o700)
        self.nodes[""].children.append("lost+found")
        self.nodes[""].links += 1  # lost+found is a real subdirectory
        ordered = [self.nodes[""], self.nodes["lost+found"]] + [
            n for rel, n in sorted(self.nodes.items())
            if rel not in ("", "lost+found")]
        for node in ordered:
            if node is self.nodes[""]:
                node.ino = 2
            elif node is self.nodes["lost+found"]:
                node.ino = FIRST_INO
            # assigned below in a second pass to keep 3..10 free
        nxt = FIRST_INO + 1
        for node in ordered:
            if node.ino == 0:
                node.ino = nxt
                nxt += 1
        self.max_ino = nxt - 1

    def _pack_dir(self, node: _Node) -> List[bytes]:
        parent_ino = self.nodes[node.rel.rsplit("/", 1)[0] if "/" in node.rel else ""].ino
        entries = [(".", node.ino, 2), ("..", parent_ino, 2)]
        for name in sorted(node.children):
            rel = (node.rel + "/" + name) if node.rel else name
            child = self.nodes[rel]
            ftype = {S_IFDIR: 2, S_IFREG: 1, S_IFLNK: 7}[child.kind]
            entries.append((name, child.ino, ftype))
        blocks: List[bytes] = []
        cur = bytearray(BLOCK_SIZE)
        off = 0
        last_start = 0
        for name, ino, ftype in entries:
            nb = name.encode("utf-8", "surrogateescape")
            elen = (8 + len(nb) + 3) & ~3
            if off + elen > BLOCK_SIZE:
                struct.pack_into("<H", cur, last_start + 4, BLOCK_SIZE - last_start)
                blocks.append(bytes(cur))
                cur = bytearray(BLOCK_SIZE)
                off = 0
            struct.pack_into("<IHBB", cur, off, ino, elen, len(nb), ftype)
            cur[off + 8:off + 8 + len(nb)] = nb
            last_start = off
            off += elen
        struct.pack_into("<H", cur, last_start + 4, BLOCK_SIZE - last_start)
        blocks.append(bytes(cur))
        return blocks

    @staticmethod
    def _blocks_for_size(size: int) -> int:
        return (size + BLOCK_SIZE - 1) // BLOCK_SIZE if size > 0 else 0

    def _estimate(self, dir_blocks: Dict[str, List[bytes]]) -> Tuple[int, int, int]:
        content = 0
        for node in self.nodes.values():
            if node.kind == S_IFREG:
                b = self._blocks_for_size(node.size)
                content += b
                if b > 12:
                    content += 1  # single-indirect block
                if b > 12 + BLOCK_SIZE // 4:
                    over = b - 12 - BLOCK_SIZE // 4
                    content += 1 + (over + BLOCK_SIZE // 4 - 1) // (BLOCK_SIZE // 4)  # double + its singles
            elif node.kind == S_IFDIR:
                content += len(dir_blocks.get(node.rel, []))
            elif node.kind == S_IFLNK and node.size >= 60:
                content += 1
        content += 1  # lost+found block
        groups = max(1, (self.max_ino + INODES_PER_GROUP - 1) // INODES_PER_GROUP)
        for _ in range(4):
            desc_blocks = (groups * 32 + BLOCK_SIZE - 1) // BLOCK_SIZE
            per_group_meta = desc_blocks + 3 + (INODES_PER_GROUP * INODE_SIZE) // BLOCK_SIZE
            total = content + groups * per_group_meta + BLOCK_SIZE
            need = (total + BLOCKS_PER_GROUP - 1) // BLOCKS_PER_GROUP
            if need <= groups:
                break
            groups = need
        return groups, groups * BLOCKS_PER_GROUP, content

    # -- allocation ---------------------------------------------------------

    def _build(self) -> int:
        self._assign_inodes()
        dir_blocks = {rel: self._pack_dir(n) for rel, n in self.nodes.items()
                      if n.kind == S_IFDIR and rel != "lost+found"}
        groups, total_blocks, _content = self._estimate(dir_blocks)
        desc_blocks = (groups * 32 + BLOCK_SIZE - 1) // BLOCK_SIZE
        itable_blocks = (INODES_PER_GROUP * INODE_SIZE) // BLOCK_SIZE
        # per group: superblock(1) + GDT(desc_blocks) + block bitmap(1)
        #          + inode bitmap(1) + inode table(itable_blocks)
        meta_per_group = desc_blocks + 3 + itable_blocks

        block_bitmap = bytearray(total_blocks // 8)
        inode_bitmap = bytearray(groups * INODES_PER_GROUP // 8)

        def set_bit(arr: bytearray, bit: int) -> None:
            arr[bit // 8] |= 1 << (bit % 8)

        def clear_bits(arr: bytearray) -> int:
            return sum(8 - bin(b).count("1") for b in arr)

        group_block0 = []
        inode_table0 = []
        for g in range(groups):
            start = g * BLOCKS_PER_GROUP
            group_block0.append(start)
            inode_table0.append(start + meta_per_group - itable_blocks)
            for b in range(start, min(start + meta_per_group, total_blocks)):
                set_bit(block_bitmap, b)

        hint = [0]

        def alloc_block() -> int:
            i = hint[0]
            while i < total_blocks:
                if not (block_bitmap[i // 8] >> (i % 8)) & 1:
                    set_bit(block_bitmap, i)
                    hint[0] = i + 1
                    return i
                i += 1
            raise ExtFSError("filesystem full during allocation (layout underestimate)")

        # inode bitmaps: 1..10 reserved, assigned inodes used
        for ino in range(1, FIRST_INO):
            set_bit(inode_bitmap, ino - 1)
        for node in self.nodes.values():
            set_bit(inode_bitmap, node.ino - 1)

        out = open(self.out_path, "w+b")
        out.truncate(total_blocks * BLOCK_SIZE)

        def write_block(no: int, data: bytes) -> None:
            out.seek(no * BLOCK_SIZE)
            out.write(data.ljust(BLOCK_SIZE, b"\x00")[:BLOCK_SIZE])

        def alloc_data(node: _Node, chunks: Iterator[bytes], total_size: int) -> None:
            """Allocate + write a regular file/dir payload into node fields."""
            direct: List[int] = []
            singles: List[int] = []
            cur_single: Optional[bytearray] = None
            double_map: Optional[bytearray] = None
            double_singles: List[Tuple[int, bytearray]] = []
            logical = 0
            for chunk in chunks:
                blk = alloc_block()
                write_block(blk, chunk)
                node.nblocks512 += 8
                if logical < 12:
                    direct.append(blk)
                elif logical < 12 + BLOCK_SIZE // 4:
                    if cur_single is None:
                        cur_single = bytearray(BLOCK_SIZE)
                        node.single = alloc_block()
                        node.nblocks512 += 8
                    struct.pack_into("<I", cur_single, (logical - 12) * 4, blk)
                    singles.append(blk)
                else:
                    idx = logical - 12 - BLOCK_SIZE // 4
                    sidx, within = divmod(idx, BLOCK_SIZE // 4)
                    while len(double_singles) <= sidx:
                        if double_map is None:
                            double_map = bytearray(BLOCK_SIZE)
                            node.double = alloc_block()
                            node.nblocks512 += 8
                        sb_no = alloc_block()
                        node.nblocks512 += 8
                        struct.pack_into("<I", double_map, len(double_singles) * 4, sb_no)
                        double_singles.append((sb_no, bytearray(BLOCK_SIZE)))
                    struct.pack_into("<I", double_singles[sidx][1], within * 4, blk)
                logical += 1
            node.direct = direct
            if cur_single is not None:
                write_block(node.single, bytes(cur_single))
            for sb_no, buf in double_singles:
                write_block(sb_no, bytes(buf))
            if double_map is not None:
                write_block(node.double, bytes(double_map))
            assert logical == self._blocks_for_size(total_size) or total_size == 0

        try:
            # file payloads (streamed)
            for node in self.nodes.values():
                if node.kind == S_IFREG:
                    src = self.staging / node.rel
                    with open(src, "rb") as fh:
                        def chunks(fh=fh, _node=node):
                            while True:
                                data = fh.read(BLOCK_SIZE)
                                if not data:
                                    break
                                yield data
                        alloc_data(node, chunks(), node.size)
            # directory payloads (pre-packed blocks)
            for rel, blocks in dir_blocks.items():
                node = self.nodes[rel]
                alloc_data(node, iter(blocks), len(blocks) * BLOCK_SIZE)
                node.size = len(blocks) * BLOCK_SIZE
            # slow symlinks
            for node in self.nodes.values():
                if node.kind == S_IFLNK and node.size >= 60:
                    blk = alloc_block()
                    write_block(blk, node.target.encode("utf-8", "surrogateescape"))
                    node.direct = [blk]
                    node.nblocks512 += 8
            # lost+found data block (zeroed; already allocated? give it one)
            lf = self.nodes["lost+found"]
            blk = alloc_block()
            write_block(blk, b"\x00" * BLOCK_SIZE)
            lf.direct = [blk]
            lf.nblocks512 += 8
            lf.size = BLOCK_SIZE

            # ---- inode table
            itable = bytearray(groups * INODES_PER_GROUP * INODE_SIZE)
            for node in self.nodes.values():
                iblock = bytearray(60)
                if node.kind == S_IFLNK and node.size < 60:
                    tb = node.target.encode("utf-8", "surrogateescape")
                    iblock[:len(tb)] = tb
                else:
                    for i, p in enumerate(node.direct):
                        struct.pack_into("<I", iblock, i * 4, p)
                    if node.single:
                        struct.pack_into("<I", iblock, 48, node.single)
                    if node.double:
                        struct.pack_into("<I", iblock, 52, node.double)
                mode_full = node.kind | node.mode
                struct.pack_into(
                    "<HHIIIIIHHIII60sIIII12s", itable, (node.ino - 1) * INODE_SIZE,
                    mode_full, 0, node.size, FIXED_TIME, FIXED_TIME, FIXED_TIME, 0,
                    0, node.links, node.nblocks512, 0, 0,
                    bytes(iblock), 0, 0, 0, 0, b"\x00" * 12)
            for g in range(groups):
                out.seek(inode_table0[g] * BLOCK_SIZE)
                out.write(itable[g * INODES_PER_GROUP * INODE_SIZE:
                                 (g + 1) * INODES_PER_GROUP * INODE_SIZE])

            # ---- bitmaps (tail bits beyond total_blocks marked used)
            for b in range(total_blocks, groups * BLOCKS_PER_GROUP):
                set_bit(block_bitmap, b)
            for g in range(groups):
                base = group_block0[g]
                bb_block = base + (1 if g == 0 else 1) + desc_blocks
                ib_block = bb_block + 1
                write_block(bb_block, bytes(block_bitmap[
                    g * BLOCKS_PER_GROUP // 8:(g + 1) * BLOCKS_PER_GROUP // 8]))
                write_block(ib_block, bytes(inode_bitmap[
                    g * INODES_PER_GROUP // 8:(g + 1) * INODES_PER_GROUP // 8]))

            # ---- group descriptors
            descs = bytearray()
            for g in range(groups):
                bb_block = group_block0[g] + 1 + desc_blocks
                ib_block = bb_block + 1
                free_b = sum(8 - bin(x).count("1") for x in block_bitmap[
                    g * BLOCKS_PER_GROUP // 8:(g + 1) * BLOCKS_PER_GROUP // 8])
                free_b = min(free_b, BLOCKS_PER_GROUP)
                # tail beyond total_blocks already marked used; clamp:
                valid = max(0, min(BLOCKS_PER_GROUP, total_blocks - g * BLOCKS_PER_GROUP))
                used = sum(bin(x).count("1") for x in block_bitmap[
                    g * BLOCKS_PER_GROUP // 8:(g + 1) * BLOCKS_PER_GROUP // 8])
                free_b = valid - min(used, valid)
                free_i = sum(8 - bin(x).count("1") for x in inode_bitmap[
                    g * INODES_PER_GROUP // 8:(g + 1) * INODES_PER_GROUP // 8])
                used_dirs = sum(1 for n in self.nodes.values()
                                if n.kind == S_IFDIR and (n.ino - 1) // INODES_PER_GROUP == g)
                descs += struct.pack(
                    "<IIIHHHHIHHHH",
                    bb_block, ib_block, inode_table0[g],
                    free_b, free_i, used_dirs, 0, 0, 0, 0, 0, 0)
            descs_padded = bytes(descs).ljust(desc_blocks * BLOCK_SIZE, b"\x00")
            for g in range(groups):
                out.seek((group_block0[g] + 1) * BLOCK_SIZE)
                out.write(descs_padded)

            # ---- superblocks
            free_blocks_total = groups * BLOCKS_PER_GROUP - sum(
                bin(x).count("1") for x in block_bitmap)
            free_blocks_total = max(0, free_blocks_total)
            free_inodes_total = groups * INODES_PER_GROUP - sum(
                bin(x).count("1") for x in inode_bitmap)
            sb = bytearray(1024)
            struct.pack_into("<IIIII", sb, 0,
                             groups * INODES_PER_GROUP, total_blocks, 0,
                             free_blocks_total, free_inodes_total)
            struct.pack_into("<I", sb, 20, 0)              # first_data_block
            struct.pack_into("<I", sb, 24, 2)              # log2(4096/1024)
            struct.pack_into("<I", sb, 28, 2)
            struct.pack_into("<III", sb, 32,
                             BLOCKS_PER_GROUP, BLOCKS_PER_GROUP, INODES_PER_GROUP)
            struct.pack_into("<HH", sb, 52, 0, 0xFFFF)     # mnt_count, max (-1)
            struct.pack_into("<HHHH", sb, 56, 0xEF53, 1, 1, 0)  # magic, state, errors, minor
            struct.pack_into("<I", sb, 72, 0)              # creator_os = Linux
            struct.pack_into("<I", sb, 76, 1)              # rev_level = dynamic
            struct.pack_into("<IHH", sb, 84, FIRST_INO, INODE_SIZE, 0)  # first_ino, inode_size, block_group_nr
            struct.pack_into("<III", sb, 92, 0, 0, 0)      # feature compat/incompat/ro_compat: plain ext2
            sb[120:120 + len(self.volume_label)] = self.volume_label.encode("ascii")[:16]
            for g in range(groups):
                copy = bytearray(sb)
                struct.pack_into("<H", copy, 90, g)  # s_block_group_nr in backup sb
                out.seek(group_block0[g] * BLOCK_SIZE + 1024)
                out.write(bytes(copy))
            out.flush()
        finally:
            out.close()
        return total_blocks

    def build(self) -> int:
        """Write the image; returns the number of 4096-byte blocks."""
        if str(self.out_path).startswith("/dev/"):
            raise ExtFSError(f"refusing to write a device path: {self.out_path}")
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        return self._build()
