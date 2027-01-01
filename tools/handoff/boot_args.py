"""Encodeur boot_args ARM64 conforme a pexpert/arm64/boot.h (xnu-12377.1.9).

Disposition (little-endian, alignement naturel LP64), vérifiée champ par champ
contre le header amont (APSL-2.0, cité — pas copié) :

    0x00 u16 Revision (=2, kBootArgsRevision2)
    0x02 u16 Version  (=2, kBootArgsVersion2)
    0x04 u32 padding
    0x08 u64 virtBase
    0x10 u64 physBase
    0x18 u64 memSize
    0x20 u64 topOfKernelData
    0x28 Boot_Video (5 x u64) : v_baseAddr, v_display, v_rowBytes, v_width, v_height, v_depth
         -> en fait 6 champs u64 : offsets 40,48,56,64,72,80 ; fin à 88
    0x58 u32 machineType   (88)
    0x5C u32 padding
    0x60 void* deviceTreeP (96)   -- adresse physique du DT Apple
    0x68 u32 deviceTreeLength (104)
    0x6C char CommandLine[1024] (108)  -- BOOT_LINE_LENGTH=1024 (valeur simulateur,
                                          IBOOT_MAX_ENV_VAR_DATA_SIZE non publié)
    0x46C u64 bootFlags (1132 -> aligné 1136)
    0x470 u64 memSizeActual (1144)
    taille totale 1152 octets.

[EXPÉRIMENTAL] La valeur exacte de BOOT_LINE_LENGTH pour la cible VMAPPLE
n'est pas publiée ; 1024 est la valeur utilisée par le projet macos_n1x.
À reconfirmer par comparaison avec un kernelcache cible dès qu'un journal
de boot existe.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

BOOT_LINE_LENGTH = 1024
K_BOOT_ARGS_REVISION2 = 2
K_BOOT_ARGS_VERSION2 = 2
K_BOOT_FLAGS_DARK_BOOT = 1 << 0

# Décalages (octets), dérivés de la disposition ci-dessus.
OFF_REVISION = 0
OFF_VERSION = 2
OFF_VIRT_BASE = 8
OFF_PHYS_BASE = 16
OFF_MEM_SIZE = 24
OFF_TOP_KERNEL_DATA = 32
OFF_VIDEO = 40
OFF_MACHINE_TYPE = 88
OFF_DEVICE_TREE_P = 96
OFF_DEVICE_TREE_LENGTH = 104
OFF_COMMAND_LINE = 108
OFF_BOOT_FLAGS = 1136
OFF_MEM_SIZE_ACTUAL = 1144
BOOT_ARGS_SIZE = 1152

VIDEO_FIELDS = ("v_baseAddr", "v_display", "v_rowBytes", "v_width", "v_height", "v_depth")


@dataclass
class BootVideo:
    v_baseAddr: int = 0
    v_display: int = 0
    v_rowBytes: int = 0
    v_width: int = 0
    v_height: int = 0
    v_depth: int = 0  # depth | rotate<<8 | scale<<16 | bootRotate<<24

    def pack_into(self, buf: bytearray) -> None:
        for i, name in enumerate(VIDEO_FIELDS):
            struct.pack_into("<Q", buf, OFF_VIDEO + 8 * i, getattr(self, name) & 0xFFFFFFFFFFFFFFFF)


@dataclass
class BootArgs:
    virt_base: int = 0
    phys_base: int = 0x40000000  # MT8189 DRAM base (memory@40000000)
    mem_size: int = 0
    top_of_kernel_data: int = 0
    video: BootVideo = field(default_factory=BootVideo)
    machine_type: int = 0
    device_tree_ptr: int = 0  # adresse physique du DT Apple (ADT)
    device_tree_length: int = 0
    command_line: bytes = b""
    boot_flags: int = 0
    mem_size_actual: int = 0
    revision: int = K_BOOT_ARGS_REVISION2
    version: int = K_BOOT_ARGS_VERSION2

    def encode(self) -> bytes:
        buf = bytearray(BOOT_ARGS_SIZE)
        struct.pack_into("<H", buf, OFF_REVISION, self.revision)
        struct.pack_into("<H", buf, OFF_VERSION, self.version)
        struct.pack_into("<Q", buf, OFF_VIRT_BASE, self.virt_base & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into("<Q", buf, OFF_PHYS_BASE, self.phys_base & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into("<Q", buf, OFF_MEM_SIZE, self.mem_size & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into("<Q", buf, OFF_TOP_KERNEL_DATA, self.top_of_kernel_data & 0xFFFFFFFFFFFFFFFF)
        self.video.pack_into(buf)
        struct.pack_into("<I", buf, OFF_MACHINE_TYPE, self.machine_type & 0xFFFFFFFF)
        struct.pack_into("<Q", buf, OFF_DEVICE_TREE_P, self.device_tree_ptr & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into("<I", buf, OFF_DEVICE_TREE_LENGTH, self.device_tree_length & 0xFFFFFFFF)
        cmd = self.command_line[: BOOT_LINE_LENGTH - 1]
        buf[OFF_COMMAND_LINE : OFF_COMMAND_LINE + len(cmd)] = cmd
        struct.pack_into("<Q", buf, OFF_BOOT_FLAGS, self.boot_flags & 0xFFFFFFFFFFFFFFFF)
        struct.pack_into("<Q", buf, OFF_MEM_SIZE_ACTUAL, self.mem_size_actual & 0xFFFFFFFFFFFFFFFF)
        return bytes(buf)

    @classmethod
    def decode(cls, data: bytes) -> "BootArgs":
        if len(data) < BOOT_ARGS_SIZE:
            raise ValueError(f"boot_args trop court: {len(data)} < {BOOT_ARGS_SIZE}")
        u16 = lambda off: struct.unpack_from("<H", data, off)[0]
        u32 = lambda off: struct.unpack_from("<I", data, off)[0]
        u64 = lambda off: struct.unpack_from("<Q", data, off)[0]
        video = BootVideo(**{n: u64(OFF_VIDEO + 8 * i) for i, n in enumerate(VIDEO_FIELDS)})
        cmd = data[OFF_COMMAND_LINE : OFF_COMMAND_LINE + BOOT_LINE_LENGTH].split(b"\x00", 1)[0]
        return cls(
            revision=u16(OFF_REVISION),
            version=u16(OFF_VERSION),
            virt_base=u64(OFF_VIRT_BASE),
            phys_base=u64(OFF_PHYS_BASE),
            mem_size=u64(OFF_MEM_SIZE),
            top_of_kernel_data=u64(OFF_TOP_KERNEL_DATA),
            video=video,
            machine_type=u32(OFF_MACHINE_TYPE),
            device_tree_ptr=u64(OFF_DEVICE_TREE_P),
            device_tree_length=u32(OFF_DEVICE_TREE_LENGTH),
            command_line=bytes(cmd),
            boot_flags=u64(OFF_BOOT_FLAGS),
            mem_size_actual=u64(OFF_MEM_SIZE_ACTUAL),
        )


def default_command_line(extra: str = "") -> bytes:
    """Ligne de commande par défaut CM1406 (mêmes clés que le projet N1X, adaptées)."""
    base = (
        "-v keepsyms=1 "
        "debug=0x144 "
        "cm1406.platform=1 cm1406.gicv3=1 "
        "nvda-native=0 "  # pas de Metal Mali : framebuffer linéaire seulement
        + extra
    )
    return base.encode("ascii")
