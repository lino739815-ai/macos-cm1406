#!/usr/bin/env python3
"""Extract device tree blobs (DTB) from any binary container.

Why this exists: the Tarkin device tree is not in the firmware on a Chromebook — it is
shipped *with the kernel*, inside the ChromeOS recovery/kernel image. With this tool you
can answer the hardware questions (GIC generation, mmc/usb/wifi nodes, panel timings)
**from your PC**, without booting, flashing, or even touching the Chromebook.

Typical use, on any Linux/macOS machine:

    python3 tools/device-tree/extract_dtb.py chromeos-recovery.bin --out dtb/
    for f in dtb/*.dtb; do python3 tools/device-tree/dts_scan.py "$f"; done

Read-only with respect to the input file. It only writes the files you ask for.
Tested by tests/test_extract_dtb.py.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fdt  # noqa: E402

MAGIC = b"\xd0\x0d\xfe\xed"
HEADER_SIZE = 40


def _plausible(data: bytes, offset: int) -> int | None:
    """Return the blob size if a valid FDT header starts at `offset`, else None."""
    if offset + HEADER_SIZE > len(data):
        return None
    (magic,) = struct.unpack_from(">I", data, offset)
    if magic != fdt.MAGIC:
        return None
    totalsize, off_struct, off_strings = struct.unpack_from(">3I", data, offset + 4)
    (version,) = struct.unpack_from(">I", data, offset + 20)
    size_strings, size_struct = struct.unpack_from(">2I", data, offset + 32)
    if version < 17:
        return None
    if totalsize < HEADER_SIZE or offset + totalsize > len(data):
        return None
    if off_struct + size_struct > totalsize or off_strings + size_strings > totalsize:
        return None
    return totalsize


def find_candidates(data: bytes, min_size: int = 128, limit: int = 64) -> list[tuple[int, int]]:
    """Return [(offset, size)] for every plausible FDT blob in `data`."""
    out: list[tuple[int, int]] = []
    start = 0
    while len(out) < limit:
        index = data.find(MAGIC, start)
        if index < 0:
            break
        start = index + 4
        size = _plausible(data, index)
        if size is None or size < min_size:
            continue
        out.append((index, size))
    return out


def describe(blob: bytes) -> dict:
    """Parse a blob and return a small, JSON-friendly description."""
    info: dict = {"model": "", "compatible": [], "soc": ""}
    try:
        root = fdt.parse(blob)
    except fdt.FdtError as exc:
        info["error"] = str(exc)
        return info
    info["model"] = root.string("model")
    info["compatible"] = root.compatible()
    for needle in ("mt8189", "mt8195", "mediatek"):
        for item in info["compatible"]:
            if needle in item:
                info["soc"] = item
                break
    return info


def extract(path: Path, out_dir: Path | None, min_size: int, limit: int) -> list[dict]:
    data = path.read_bytes()
    results: list[dict] = []
    for index, size in find_candidates(data, min_size=min_size, limit=limit):
        blob = data[index : index + size]
        entry = {"offset": index, "size": size, "source": path.name}
        entry.update(describe(blob))
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            target = out_dir / f"dtb-{index:08x}.dtb"
            target.write_bytes(blob)
            entry["file"] = str(target)
        results.append(entry)
    return results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("image", type=Path, help="file to scan (recovery image, kernel blob, dump…)")
    parser.add_argument("--out", type=Path, default=None, help="directory to write found DTBs into")
    parser.add_argument("--min-size", type=int, default=128, help="ignore blobs smaller than this")
    parser.add_argument("--limit", type=int, default=64, help="stop after this many blobs")
    args = parser.parse_args(argv)

    if args.out is not None and str(args.out).startswith("/dev/"):
        print("refusing to write into /dev", file=sys.stderr)
        return 2
    if not args.image.is_file():
        print(f"error: {args.image} is not a file", file=sys.stderr)
        return 1

    try:
        results = extract(args.image, args.out, args.min_size, args.limit)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(results, indent=2, ensure_ascii=False))
    if not results:
        print("no device tree found in this file", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
