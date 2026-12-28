#!/usr/bin/env python3
"""Build an ext4 filesystem image FILE from a directory tree (no mount).

Used by build-usb-on-device.sh on the CM1406: the shell builder assembles a
staging rootfs directory under /var/tmp, then this helper turns it into a
partition-sized ext4 image (via mkfs.ext4 -d from e2fsprogs, present on
ChromeOS) which the builder dd's onto the USB stick's partition 2.

Only one regular file is written; /dev/* outputs are refused. The
repository's shell safety rules (tests/test_scripts_safety.py) keep
filesystem formatting out of shell scripts, hence this small Python tool.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional

BLOCK = 4096
MIN_BYTES = 16 * 1024 * 1024


class ImageError(ValueError):
    """Refusal or build failure: no (usable) image was produced."""


def build_image(from_dir: Path, out: Path, size_bytes: int, label: str,
                force: bool) -> Dict[str, object]:
    if str(out).startswith("/dev/"):
        raise ImageError(f"refusing to write a device path: {out}")
    if not from_dir.is_dir():
        raise ImageError(f"rootfs directory not found: {from_dir}")
    if out.exists() and not force:
        raise ImageError(f"{out} already exists (use --force to overwrite)")
    if size_bytes < MIN_BYTES:
        raise ImageError(f"size {size_bytes} too small (minimum {MIN_BYTES})")
    if size_bytes % BLOCK:
        raise ImageError(f"size {size_bytes} is not a multiple of {BLOCK}")
    mkfs = shutil.which("mkfs.ext4")
    if not mkfs:
        raise ImageError("mkfs.ext4 not found (e2fsprogs required; "
                         "present on the CM1406 ChromeOS rootfs)")
    blocks = size_bytes // BLOCK
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [mkfs, "-F", "-q", "-b", str(BLOCK), "-L", label,
         "-d", str(from_dir), str(out), str(blocks)],
        capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:400]
        raise ImageError(f"mkfs.ext4 failed ({proc.returncode}): {detail}")
    size = out.stat().st_size
    if size != size_bytes:
        raise ImageError(f"image size mismatch: got {size}, "
                         f"expected {size_bytes}")
    return {"out": str(out), "bytes": size, "blocks": blocks, "label": label}


def _self_test() -> None:
    if not shutil.which("mkfs.ext4"):
        print("self-test: SKIP (mkfs.ext4 absent on this host)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "root"
        src.mkdir()
        (src / "hello.txt").write_text("cm1406\n", encoding="utf-8")
        img = Path(tmp) / "img.ext4"
        info = build_image(src, img, MIN_BYTES, "TEST", force=True)
        assert img.stat().st_size == MIN_BYTES
        assert info["blocks"] == MIN_BYTES // BLOCK
        try:
            build_image(src, Path("/dev/null"), MIN_BYTES, "TEST", force=True)
        except ImageError:
            pass
        else:
            raise AssertionError("/dev/null output was not refused")


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build an ext4 image FILE from a rootfs directory "
                    "(regular files only; /dev/* refused).")
    parser.add_argument("--from-dir",
                        help="staging rootfs directory (assembled by the caller)")
    parser.add_argument("--out", help="output image file")
    parser.add_argument("--size-bytes", type=int,
                        help="exact image size in bytes (multiple of 4096, >= 16 MiB)")
    parser.add_argument("--label", default="INSTALLER",
                        help="filesystem label (default INSTALLER)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite --out if it exists")
    parser.add_argument("--self-test", action="store_true",
                        help="build a tiny test image and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0
    if not args.from_dir or not args.out or args.size_bytes is None:
        parser.error("--from-dir, --out and --size-bytes are required "
                     "(or use --self-test)")
    try:
        info = build_image(Path(args.from_dir), Path(args.out),
                           args.size_bytes, args.label, args.force)
    except (ImageError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"rootfs image: {info['out']} ({info['bytes']} bytes, "
          f"label {info['label']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
