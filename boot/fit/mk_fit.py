"""Construit une image FIT (Flattened Image Tree) pour depthcharge.

Structure : images/kernel@1 (payload stage0+bundle, load/entry 0x40080000),
images/fdt@1 (DTB ChromeOS Tarkin, conservé pour la sonde), configurations.
Chaque image porte un hash sha256 vérifiable par le constructeur et les tests.
Le FIT est ensuite encapsulé en vblock dev par boot/fit/mk_vblock.py
(depthcharge refuse un FIT nu).
"""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "device-tree"))
from fdt import Builder  # noqa: E402

LOAD_ADDR = 0x40080000


def _image_node(b: Builder, name: str, data: bytes, type_: str, arch: str = "arm64", load=None, entry=None):
    b.begin(name)
    b.prop("data", data)
    b.prop_str("type", type_)
    b.prop_str("arch", arch)
    b.prop_str("compression", "none")
    if load is not None:
        b.prop_u32("load", load)
    if entry is not None:
        b.prop_u32("entry", entry)
    b.begin("hash@1")
    b.prop_str("algo", "sha256")
    b.prop("value", hashlib.sha256(data).digest())
    b.end_node()
    b.end_node()


def minimal_dtb() -> bytes:
    """DTB minimal pour depthcharge (sonde).

    fit_load() exige une image fdt dans la config et choisit la config par
    le `compatible` (propriété de la config ou du FDT). Sans --dtb réel,
    on embarque ce squelette `google,tarkin` : suffisant pour la sonde
    stage0 (x0 = ce FDT). Le boot XNU utilise l'ADT du bundle, pas ce DTB.
    """
    b = Builder()
    b.begin("")
    b.prop_str("model", "ASUS Chromebook CM14 CM1406 (squelette sonde)")
    b.prop("compatible", b"google,tarkin\x00")
    b.prop_u32("#address-cells", 1)
    b.prop_u32("#size-cells", 1)
    b.begin("memory@40000000")
    b.prop_str("device_type", "memory")
    b.prop("reg", struct.pack(">II", 0x40000000, 0x80000000))
    b.end_node()
    b.begin("chosen")
    b.end_node()
    b.finish()
    return b.build()


def make_fit(kernel_data: bytes, dtb_data: bytes | None = None, description: str = "CM1406 stage0 payload") -> bytes:
    if dtb_data is None:
        dtb_data = minimal_dtb()
    b = Builder()
    b.begin("")
    b.prop_str("description", description)
    b.prop_u32("#address-cells", 1)
    b.prop_u32("#size-cells", 1)
    b.begin("images")
    _image_node(b, "kernel@1", kernel_data, "kernel", load=LOAD_ADDR, entry=LOAD_ADDR)
    _image_node(b, "fdt@1", dtb_data, "flat_dt")
    b.end_node()  # images
    b.begin("configurations")
    b.prop_str("default", "conf@1")
    b.begin("conf@1")
    b.prop_str("description", "CM1406")
    b.prop("compatible", b"google,tarkin\x00")
    b.prop_str("kernel", "kernel@1")
    b.prop_str("fdt", "fdt@1")
    b.end_node()
    b.end_node()  # configurations
    b.finish()
    return b.build()


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Image FIT depthcharge CM1406")
    ap.add_argument("--kernel", required=True, help="payload (stage0.bin ou payload.bin de mkpayload)")
    ap.add_argument("--dtb", default=None, help="DTB Tarkin extrait de la recovery (optionnel)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--description", default="CM1406 stage0 payload")
    a = ap.parse_args()
    kernel = Path(a.kernel).read_bytes()
    dtb = Path(a.dtb).read_bytes() if a.dtb else None
    fit = make_fit(kernel, dtb, a.description)
    Path(a.out).write_bytes(fit)
    print(f"FIT écrit : {a.out} ({len(fit)} octets, kernel {len(kernel)} octets)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
