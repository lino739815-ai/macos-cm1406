#!/usr/bin/env python3
"""Build a FIT image containing a payload (stage0) + a device-tree blob.

Status: DEVELOPMENT [EXPÉRIMENTAL]. The FIT structure produced here is
verified by re-parsing (tests/test_mk_fit.py, our own FDT parser), but
whether depthcharge accepts a FIT whose "kernel" entry is not a Linux
kernel is an open question -- see docs/BOOT_PROCESS.md S4. This tool only
builds the unsigned FIT *body*; signing (futility + ChromeOS devkeys) is a
separate on-device step (tools/installer/sign-kernel.sh), and flashing is
a separate manual step (tools/installer/mk_usb_image.py --payload).

The FDT emitter below is a small, self-contained implementation of the
public Devicetree blob format, written for this tool (the repository's
tools are standalone scripts). The FIT node layout follows the canonical
mkimage structure:

    / {
        description = "...";
        #address-cells = <1>; #size-cells = <1>;
        images {
            kernel@1 { description, data, type="kernel", arch="arm64",
                       os="linux", compression="none", load, entry,
                       phandle=1, hash@1 { algo="sha256", value } };
            fdt@1    { description, data, type="flat_dt", arch="arm64",
                       compression="none", phandle=2, hash@1 { ... } };
        };
        configurations {
            default = "config@1";
            config@1 { description, kernel=<&phandle1>, fdt=<&phandle2> };
        };
    }

FIT blobs built here are deterministic: same inputs, same bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional

MAGIC_FDT = 0xD00DFEED
DEFAULT_LOAD_ADDR = 0x40080000  # same placeholder as stage0's Makefile
KERNEL_PARTITION_BYTES = 64 * 1024 * 1024  # signed blob must fit KERN-A

TOK_BEGIN_NODE = 1
TOK_END_NODE = 2
TOK_PROP = 3
TOK_END = 9


class FitError(ValueError):
    """Refusal or invalid input: no FIT was built."""


# ------------------------------------------------------------ FDT emitter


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
    if isinstance(value, tuple) and len(value) == 2 and value[0] == "u32":
        return struct.pack(f">{len(value[1])}I", *value[1])
    if isinstance(value, (list, tuple)) and value and all(
            isinstance(v, str) for v in value):
        return b"".join(v.encode("utf-8") + b"\x00" for v in value)
    raise FitError(f"unsupported property value type: {type(value).__name__}")


class _Strings:
    def __init__(self) -> None:
        self.data = bytearray()
        self.offsets: Dict[str, int] = {}

    def offset(self, name: str) -> int:
        if name not in self.offsets:
            self.offsets[name] = len(self.data)
            self.data.extend(name.encode("utf-8") + b"\x00")
        return self.offsets[name]


def build_fdt(root: dict) -> bytes:
    """Serialize a {name, props, children} tree into an FDT blob."""
    strings = _Strings()
    block = bytearray()

    def emit(node: dict) -> None:
        block.extend(struct.pack(">I", TOK_BEGIN_NODE))
        block.extend(node.get("name", "").encode("utf-8") + b"\x00")
        _align4(block)
        for prop_name, value in node.get("props", {}).items():
            raw = _encode(value)
            block.extend(struct.pack(
                ">III", TOK_PROP, len(raw), strings.offset(prop_name)))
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
        MAGIC_FDT,
        totalsize,
        off_struct,
        off_strings,
        off_rsvmap,
        17,  # version
        16,  # last compatible version
        0,   # boot cpu id
        len(strings.data),
        len(block),
    )
    return bytes(header) + b"\x00" * 16 + bytes(block) + bytes(strings.data)


# ------------------------------------------------------------------- FIT


def _hash_node(data: bytes) -> dict:
    return {
        "name": "hash@1",
        "props": {
            "algo": "sha256",
            "value": hashlib.sha256(data).digest(),
        },
    }


def make_fit(payload: bytes, dtb: bytes, load_addr: int,
             entry_addr: Optional[int] = None, os_name: str = "linux") -> bytes:
    """Return FIT blob bytes wrapping `payload` (kernel) and `dtb` (flat_dt)."""
    if not payload:
        raise FitError("payload is empty")
    if len(dtb) < 4 or struct.unpack(">I", dtb[:4])[0] != MAGIC_FDT:
        raise FitError("dtb does not start with the FDT magic (0xD00DFEED): "
                       "is this really a .dtb file?")
    if not (0 <= load_addr <= 0xFFFFFFFF):
        raise FitError(f"load address out of u32 range: {load_addr:#x}")
    if entry_addr is None:
        entry_addr = load_addr
    if not (0 <= entry_addr <= 0xFFFFFFFF):
        raise FitError(f"entry address out of u32 range: {entry_addr:#x}")
    if len(payload) + len(dtb) > KERNEL_PARTITION_BYTES:
        raise FitError("payload + dtb already exceed the 64 MiB kernel "
                       "partition, before FIT overhead and signing")

    tree = {
        "name": "",
        "props": {
            "description": "MEDIATEK MAC stage0 FIT",
            "#address-cells": ("u32", [1]),
            "#size-cells": ("u32", [1]),
        },
        "children": [
            {
                "name": "images",
                "children": [
                    {
                        "name": "kernel@1",
                        "props": {
                            "description": "stage0 measurement payload",
                            "data": payload,
                            "type": "kernel",
                            "arch": "arm64",
                            "os": os_name,
                            "compression": "none",
                            "load": ("u32", [load_addr]),
                            "entry": ("u32", [entry_addr]),
                            "phandle": ("u32", [1]),
                        },
                        "children": [_hash_node(payload)],
                    },
                    {
                        "name": "fdt@1",
                        "props": {
                            "description": "google,tarkin device tree",
                            "data": dtb,
                            "type": "flat_dt",
                            "arch": "arm64",
                            "compression": "none",
                            "phandle": ("u32", [2]),
                        },
                        "children": [_hash_node(dtb)],
                    },
                ],
            },
            {
                "name": "configurations",
                "props": {"default": "config@1"},
                "children": [
                    {
                        "name": "config@1",
                        "props": {
                            "description": "stage0 on google,tarkin",
                            "kernel": ("u32", [1]),
                            "fdt": ("u32", [2]),
                        },
                    },
                ],
            },
        ],
    }
    blob = build_fdt(tree)
    if len(blob) > KERNEL_PARTITION_BYTES:
        raise FitError(f"FIT is {len(blob)} bytes, kernel partition holds "
                       f"{KERNEL_PARTITION_BYTES} (signing adds overhead)")
    return blob


def build_fit(out: Path, payload_path: Path, dtb_path: Path,
              load_addr: int = DEFAULT_LOAD_ADDR,
              entry_addr: Optional[int] = None,
              os_name: str = "linux", force: bool = False) -> Dict[str, object]:
    """Write the FIT blob to `out` (+ .sha256 sidecar). Returns a summary."""
    if str(out).startswith("/dev/"):
        raise FitError(f"refusing to write to a device path: {out}")
    if out.exists() and not force:
        raise FitError(f"{out} already exists (use --force to overwrite)")
    payload = payload_path.read_bytes()
    dtb = dtb_path.read_bytes()
    blob = make_fit(payload, dtb, load_addr, entry_addr, os_name)
    out.write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    out.with_name(out.name + ".sha256").write_text(
        f"{digest}  {out.name}\n", encoding="utf-8")
    return {
        "out": str(out),
        "fit_bytes": len(blob),
        "payload_bytes": len(payload),
        "dtb_bytes": len(dtb),
        "load_addr": load_addr,
        "entry_addr": load_addr if entry_addr is None else entry_addr,
        "sha256": digest,
    }


def _parse_u32(text: str) -> int:
    return int(text, 0)


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        payload = d / "payload.bin"
        payload.write_bytes(b"STAGE0-SELFTEST" + bytes(range(256)))
        dtb = build_fdt({"name": "", "props": {"model": "SelfTest"},
                         "children": []})
        dtb_path = d / "board.dtb"
        dtb_path.write_bytes(dtb)
        out = d / "selftest.itb"
        summary = build_fit(out, payload, dtb_path)
        blob = out.read_bytes()
        assert blob[:4] == struct.pack(">I", MAGIC_FDT)
        assert struct.unpack(">I", blob[4:8])[0] == len(blob)  # totalsize
        assert payload.read_bytes() in blob
        assert dtb in blob
        assert hashlib.sha256(payload.read_bytes()).digest() in blob
        assert summary["fit_bytes"] == len(blob)
        # bad dtb magic refused
        bad = d / "bad.dtb"
        bad.write_bytes(b"NOT-A-DTB")
        try:
            build_fit(d / "bad.itb", payload, bad)
            raise AssertionError("expected FitError for bad dtb")
        except FitError:
            pass


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build an unsigned FIT (payload + DTB) for the CM1406 "
                    "USB boot chain. Signing happens on-device; see "
                    "docs/INSTALLER_USB.md.")
    parser.add_argument("--payload", help="kernel-entry payload (e.g. stage0.bin)")
    parser.add_argument("--dtb", help="device-tree blob for google,tarkin")
    parser.add_argument("--out", help="output FIT file (e.g. stage0.itb)")
    parser.add_argument("--load-addr", type=_parse_u32, default=DEFAULT_LOAD_ADDR,
                        help="load address (default 0x40080000, stage0 Makefile)")
    parser.add_argument("--entry", type=_parse_u32, default=None,
                        help="entry address (default: load address)")
    parser.add_argument("--os", default="linux",
                        help="FIT os property (default 'linux', ChromeOS FIT convention)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite --out if it exists")
    parser.add_argument("--self-test", action="store_true",
                        help="run internal assertions and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0
    if not (args.payload and args.dtb and args.out):
        parser.error("--payload, --dtb and --out are required (or use --self-test)")

    try:
        summary = build_fit(
            Path(args.out), Path(args.payload), Path(args.dtb),
            load_addr=args.load_addr, entry_addr=args.entry,
            os_name=args.os, force=args.force,
        )
    except (FitError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"FIT     : {summary['out']} ({summary['fit_bytes']} bytes)")
    print(f"payload : {summary['payload_bytes']} bytes @ {summary['load_addr']:#x} "
          f"(entry {summary['entry_addr']:#x})")
    print(f"dtb     : {summary['dtb_bytes']} bytes")
    print(f"sha256  : {summary['sha256']}  (+ .sha256 sidecar)")
    print("WARNING: unsigned FIT body. Sign on the CM1406 with "
          "tools/installer/sign-kernel.sh, then flash with mk_usb_image.py. "
          "depthcharge acceptance of a non-Linux kernel entry is not yet "
          "demonstrated (docs/BOOT_PROCESS.md S4).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
