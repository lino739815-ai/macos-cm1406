#!/usr/bin/env python3
"""Scan a device tree blob (DTB) and report what matters for a macOS bring-up.

Read-only. Never writes, never executes device code. Output is JSON so that the
report can be diffed between firmware versions and machines.

    python3 tools/device-tree/dts_scan.py board.dtb
    python3 tools/device-tree/dts_scan.py board.dtb --json

Tested by tests/test_fdt.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fdt  # noqa: E402  (local module, same directory)

# Compatible strings that identify the blocks we care about. These are names used by
# the Linux/ChromeOS device trees; they are *identification hints*, not claims that
# macOS can drive them.
MMC_HINTS = ("mmc", "sdhci", "mtk-sd", "msdc", "arasan")
I2C_HINTS = ("i2c",)
USB_HINTS = ("usb", "xhci", "dwc3", "dwc-usb", "mtu3")
WIFI_HINTS = ("mt7925", "mt7921", "mt7922", "mt76", "mtk-wifi", "wifi")
SERIAL_HINTS = ("ns16550", "8250", "pl011", "uart", "serial")
PANEL_HINTS = ("panel", "edp", "dsi", "drm")
EC_HINTS = ("cros-ec", "google,cros-ec", "cros_ec")


def _nodes_matching(root: fdt.Node, hints: tuple[str, ...]) -> list[dict]:
    out: list[dict] = []
    for node in root.walk():
        if node.parent is None or not node.props:
            continue
        compat = node.compatible()
        if not compat:
            continue
        if any(hint in c for c in compat for hint in hints):
            entry = {
                "path": node.path,
                "compatible": compat,
                "reg": [{"base": hex(b), "size": hex(s)} for b, s in node.reg()],
            }
            if node.get("interrupts") is not None:
                try:
                    entry["interrupts"] = node.u32("interrupts")
                except fdt.FdtError:
                    entry["interrupts"] = "<malformed>"
            if node.get("bus-width") is not None:
                entry["bus_width"] = node.u32("bus-width")
            out.append(entry)
    return out


def gic_summary(root: fdt.Node) -> dict:
    """Detect the interrupt controller generation from `compatible` strings."""
    nodes = []
    generation = "unknown"
    for node in root.walk():
        compat = node.compatible()
        if not compat:
            continue
        if any("gic" in c for c in compat) and node.get("interrupt-controller") is not None:
            nodes.append(
                {
                    "path": node.path,
                    "compatible": compat,
                    "reg": [{"base": hex(b), "size": hex(s)} for b, s in node.reg()],
                }
            )
            if any("arm,gic-v3" in c for c in compat):
                generation = "v3"
            elif any(c.startswith("arm,gic") and "v3" not in c for c in compat):
                generation = "v2"
    return {"generation": generation, "nodes": nodes}


def memory_summary(root: fdt.Node) -> list[dict]:
    out = []
    for node in root.walk():
        if node.parent is None:
            continue
        if node.string("device_type") == "memory" or node.basename == "memory":
            out.append(
                {
                    "path": node.path,
                    "regions": [{"base": hex(b), "size": hex(s)} for b, s in node.reg()],
                }
            )
    return out


def chosen_summary(root: fdt.Node) -> dict:
    chosen = fdt.find_path(root, "/chosen")
    if chosen is None:
        return {}
    out = {}
    for key in ("bootargs", "stdout-path", "linux,stdout-path", "kaslr-seed"):
        prop = chosen.get(key)
        if prop is not None:
            out[key] = prop.as_string() if key != "kaslr-seed" else "<binary>"
    return out


def summarize(root: fdt.Node) -> dict:
    return {
        "model": root.string("model"),
        "compatible": root.compatible(),
        "address_cells": root.cells(True),
        "size_cells": root.cells(False),
        "memory": memory_summary(root),
        "interrupt_controller": gic_summary(root),
        "chosen": chosen_summary(root),
        "serial": _nodes_matching(root, SERIAL_HINTS),
        "mmc": _nodes_matching(root, MMC_HINTS),
        "i2c": _nodes_matching(root, I2C_HINTS),
        "usb": _nodes_matching(root, USB_HINTS),
        "wifi": _nodes_matching(root, WIFI_HINTS),
        "panel": _nodes_matching(root, PANEL_HINTS),
        "ec": _nodes_matching(root, EC_HINTS),
        "ramoops": _nodes_matching(root, ("ramoops",)),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dtb", type=Path, help="device tree blob to scan")
    parser.add_argument("--json", action="store_true", help="print raw JSON (default: same, pretty)")
    args = parser.parse_args(argv)

    try:
        root = fdt.load(args.dtb)
        report = summarize(root)
    except (OSError, fdt.FdtError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
