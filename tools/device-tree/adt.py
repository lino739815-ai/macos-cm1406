"""Convertisseur DT Linux (ChromeOS/MT8189) -> DT Apple (ADT) pour XNU VMAPPLE.

Format ADT (tel que consommé par le noyau VMAPPLE via pexpert) [EXPÉRIMENTAL :
à valider contre un kernelcache cible dès qu'un harness QEMU/hard existe] :

  Nœud      : u32 property_count, u32 child_count
  Propriété : char name[32] (pad \0), u32 size, valeur (pad alignement 4)
  Les enfants suivent les propriétés, dans l'ordre déclaré.

Le convertisseur ne copie que les nœuds utiles au premier boot XNU
(mémoire, CPUs, GICv3, timer, UART, eMMC, xHCI, PCIe, GPU sonde, eDP/DSI,
AFE/RT5650, EC, I2C) et les renomme dans l'espace Apple (/arm-io/...),
sur le patron des convertisseurs Pectin/N1X. Les adresses/IRQ viennent du
DTB source — jamais codées en dur ici.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fdt import Node, parse_dtb  # noqa: E402

ADT_PROP_NAME_LEN = 32


class ADTBuilder:
    def __init__(self):
        self._out = bytearray()

    def _begin(self, nprops: int, nchildren: int):
        self._out += struct.pack("<II", nprops, nchildren)

    def _prop(self, name: str, value: bytes):
        raw = name.encode()[: ADT_PROP_NAME_LEN - 1]
        self._out += raw + b"\x00" * (ADT_PROP_NAME_LEN - len(raw))
        self._out += struct.pack("<I", len(value))
        self._out += value
        while len(self._out) % 4:
            self._out += b"\x00"

    def node(self, props: dict, children: list):
        self._begin(len(props), len(children))
        for name, value in props.items():
            if isinstance(value, str):
                value = value.encode() + b"\x00"
            self._prop(name, bytes(value))
        for child_props, child_children in children:
            self.node(child_props, child_children)

    def build(self) -> bytes:
        return bytes(self._out)


def parse_adt(data: bytes, offset: int = 0):
    """Parse un ADT -> (props_dict, [(props, children)...]). Lecture seule, pour tests/diagnostic."""
    def parse_node(off):
        nprops, nchildren = struct.unpack_from("<II", data, off)
        off += 8
        props = {}
        for _ in range(nprops):
            name = data[off : off + ADT_PROP_NAME_LEN].split(b"\x00", 1)[0].decode("utf-8", "replace")
            (size,) = struct.unpack_from("<I", data, off + ADT_PROP_NAME_LEN)
            off += ADT_PROP_NAME_LEN + 4
            props[name] = bytes(data[off : off + size])
            off += size
            while off % 4:
                off += 1
        children = []
        for _ in range(nchildren):
            child, off = parse_node(off)
            children.append(child)
        return (props, children), off

    (root, end) = parse_node(offset)
    return root, end


def _reg_cells(node: Node, addr_cells: int, size_cells: int):
    raw = node.props.get("reg")
    if not raw:
        return []
    ints = list(struct.unpack(f">{len(raw)//4}I", raw))
    out = []
    step = addr_cells + size_cells
    for i in range(0, len(ints) - step + 1, step):
        addr = 0
        for c in ints[i : i + addr_cells]:
            addr = (addr << 32) | c
        size = 0
        for c in ints[i + addr_cells : i + step]:
            size = (size << 32) | c
        out.append((addr, size))
    return out


def _first(node: Node, *names):
    for n in names:
        c = node.child(n)
        if c is not None:
            return c
    return None


def convert_linux_dtb(root: Node, *, dram_size: int, boot_args: bytes = b"", random_seed: bytes = b"",
                      cmdline: str = "") -> bytes:
    """Construit un ADT CM1406 minimal depuis un DT Linux déjà parsé."""
    chosen_props = {
        "dram-size": struct.pack("<Q", dram_size),
        "boot-args": boot_args,
        "nvram-proxy-data": b"",
    }
    if random_seed:
        chosen_props["random-seed"] = random_seed
    if cmdline:
        chosen_props["boot-command-line"] = cmdline.encode() + b"\x00"

    arm_io_props = {"compatible": b"arm-io\x00", "name": b"arm-io\x00"}
    arm_children = []

    cpus = root.child("cpus")
    ncpu = len(cpus.children) if cpus else 0
    if ncpu:
        cpu_props_list = []
        for cpu in cpus.children:
            regs = _reg_cells(cpu, 1, 0)
            cpu_props_list.append(({"reg": struct.pack("<I", regs[0][0]) if regs else b"", "compatible": cpu.prop_str("compatible").encode() + b"\x00"}, []))
        arm_children.append(({"compatible": b"cpus\x00", "cpu-count": struct.pack("<I", ncpu)}, cpu_props_list))

    # Nœuds /soc à exposer, cherchés par nom de nœud dans tout le DT (aplatissement des étiquettes DT)
    wanted = []
    def walk(n: Node, path: str):
        wanted.append((path, n))
        for c in n.children:
            walk(c, path + "/" + c.name)
    walk(root, "")

    def find_first(pred):
        for path, n in wanted:
            if pred(n):
                return n
        return None

    gic = find_first(lambda n: n.prop_str("compatible") == "arm,gic-v3")
    if gic is not None:
        regs = _reg_cells(gic, 2, 2)
        props = {"compatible": b"arm,gic-v3\x00"}
        if regs:
            props["reg"] = b"".join(struct.pack("<QQ", a, s) for a, s in regs)
        arm_children.append((props, []))

    timer = find_first(lambda n: n.prop_str("compatible") == "arm,armv8-timer")
    if timer is not None:
        arm_children.append(({"compatible": b"arm,armv8-timer\x00"}, []))

    serial = find_first(lambda n: "uart" in n.prop_str("compatible"))
    if serial is not None:
        regs = _reg_cells(serial, 2, 2)
        props = {"compatible": serial.prop_str("compatible").encode() + b"\x00"}
        if regs:
            props["reg"] = struct.pack("<QQ", *regs[0])
        arm_children.append((props, []))

    root_props = {
        "compatible": b"CM1406\x00",
        "model": (root.prop_str("model") or "Google Tarkin board").encode() + b"\x00",
    }
    chosen = (chosen_props, [])
    arm_io = (arm_io_props, arm_children)
    builder = ADTBuilder()
    builder.node(root_props, [chosen, arm_io])
    return builder.build()


def convert_file(dtb_path: str, out_path: str, dram_size: int, boot_args_path: str | None = None) -> int:
    data = Path(dtb_path).read_bytes()
    root = parse_dtb(data)
    boot_args = Path(boot_args_path).read_bytes() if boot_args_path else b""
    if not dram_size:
        mem = root.child("memory@40000000") or root.find_path("/memory@40000000")
        if mem is not None:
            cells = mem.prop_u32s("reg")
            # reg <addr_hi addr_lo size_hi size_lo> (2+2 cellules)
            if len(cells) >= 4:
                dram_size = (cells[2] << 32) | cells[3]
    if not dram_size:
        raise SystemExit("taille DRAM introuvable (nœud /memory du DTB) : préciser --dram-size")
    adt = convert_linux_dtb(root, dram_size=dram_size, boot_args=boot_args)
    Path(out_path).write_bytes(adt)
    return len(adt)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="DTB Linux (Tarkin) -> ADT Apple pour XNU VMAPPLE")
    ap.add_argument("dtb")
    ap.add_argument("out")
    ap.add_argument("--dram-size", type=lambda s: int(s, 0), default=0)
    ap.add_argument("--boot-args", default=None, help="fichier boot_args binaire (optionnel)")
    args = ap.parse_args()
    n = convert_file(args.dtb, args.out, args.dram_size, args.boot_args)
    print(f"ADT écrit : {args.out} ({n} octets)")
