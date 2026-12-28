"""Tests for tools/handoff/boot_args.py.

The offsets asserted here come from `pexpert/pexpert/arm64/boot.h` (Apple XNU) and from
the LP64 / AArch64 alignment rules — not from the x86 layout Anathema uses.
"""

from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "handoff"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import boot_args as ba  # noqa: E402
import fdtbuilder  # noqa: E402

DTB = fdtbuilder.build(fdtbuilder.tarkin_like_tree())


class LayoutTests(unittest.TestCase):
    def test_offsets_match_abi(self) -> None:
        offsets, size = ba.compute_layout(1024)
        self.assertEqual(offsets["Revision"], 0)
        self.assertEqual(offsets["Version"], 2)
        self.assertEqual(offsets["virtBase"], 8)      # aligned from 4 -> 8
        self.assertEqual(offsets["physBase"], 16)
        self.assertEqual(offsets["memSize"], 24)
        self.assertEqual(offsets["topOfKernelData"], 32)
        self.assertEqual(offsets["video.v_baseAddr"], 40)
        self.assertEqual(offsets["video.v_depth"], 80)
        self.assertEqual(offsets["machineType"], 88)
        self.assertEqual(offsets["deviceTreeP"], 96)  # pointer re-aligned to 8
        self.assertEqual(offsets["deviceTreeLength"], 104)
        self.assertEqual(offsets["CommandLine"], 108)  # char[] is 1-aligned in C
        self.assertEqual(offsets["bootFlags"], 1136)   # 108 + 1024 -> re-aligned to 8
        self.assertEqual(offsets["memSizeActual"], 1144)
        self.assertEqual(size, 1152)

    def test_size_follows_boot_line_length(self) -> None:
        offsets, size = ba.compute_layout(64)
        self.assertEqual(offsets["CommandLine"], 108)
        self.assertEqual(offsets["bootFlags"], 176)   # 108 + 64 -> 172 -> 176
        self.assertEqual(offsets["memSizeActual"], 184)
        self.assertEqual(size, 192)

    def test_structure_is_eight_aligned(self) -> None:
        for length in (16, 64, 1024, 2048, 100):
            _, size = ba.compute_layout(length)
            self.assertEqual(size % 8, 0)


class PackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.block = ba.Arm64BootArgs(
            virt_base=0x40000000,
            phys_base=0x40000000,
            mem_size=4 * 1024**3,
            top_of_kernel_data=0x48000000,
            video=(0x0, 0, 1920 * 4, 1920, 1200, 32),
            machine_type=0,
            device_tree_p=0x48200000,
            device_tree_length=len(DTB),
            command_line="-v keepsyms=1",
            mem_size_actual=4 * 1024**3,
        )
        self.blob = self.block.pack()

    def test_packed_size(self) -> None:
        self.assertEqual(len(self.blob), 1152)

    def test_fields_are_big_endian_at_right_offsets(self) -> None:
        self.assertEqual(struct.unpack_from(">H", self.blob, 0)[0], 2)   # Revision
        self.assertEqual(struct.unpack_from(">H", self.blob, 2)[0], 2)   # Version
        self.assertEqual(struct.unpack_from(">Q", self.blob, 8)[0], 0x40000000)
        self.assertEqual(struct.unpack_from(">I", self.blob, 88)[0], 0)  # machineType at 88
        self.assertEqual(struct.unpack_from(">Q", self.blob, 96)[0], 0x48200000)
        self.assertEqual(struct.unpack_from(">I", self.blob, 104)[0], len(DTB))

    def test_cmdline_is_nul_terminated_and_padded(self) -> None:
        raw = self.blob[108:1132]
        self.assertTrue(raw.startswith(b"-v keepsyms=1\x00"))
        self.assertEqual(raw[14:], b"\x00" * (1024 - 14))

    def test_roundtrip(self) -> None:
        back = ba.Arm64BootArgs.unpack(self.blob)
        self.assertEqual(back.virt_base, self.block.virt_base)
        self.assertEqual(back.mem_size, self.block.mem_size)
        self.assertEqual(back.video, self.block.video)
        self.assertEqual(back.device_tree_p, self.block.device_tree_p)
        self.assertEqual(back.device_tree_length, self.block.device_tree_length)
        self.assertEqual(back.command_line, self.block.command_line)
        self.assertEqual(back.pack(), self.blob)

    def test_long_cmdline_is_truncated_not_overflowing(self) -> None:
        block = ba.Arm64BootArgs(command_line="x" * 5000, boot_line_length=256)
        blob = block.pack()
        self.assertEqual(len(blob), block.size)
        start = block.offset_of("CommandLine")
        chunk = blob[start : start + 256]
        self.assertEqual(chunk[-1], 0)
        self.assertEqual(chunk[:255], b"x" * 255)

    def test_utf8_cmdline_is_not_split_mid_character(self) -> None:
        block = ba.Arm64BootArgs(command_line="é" * 10, boot_line_length=16)
        blob = block.pack()
        raw = blob[block.offset_of("CommandLine") :][:16]
        self.assertTrue(raw.endswith(b"\x00"))
        # 15 bytes available; "é" is 2 bytes -> 7 chars = 14 bytes, next char would overflow
        self.assertEqual(raw.rstrip(b"\x00").decode("utf-8"), "é" * 7)


class HandoffTests(unittest.TestCase):
    def test_for_handoff_sets_dt_pointer_and_length(self) -> None:
        block = ba.Arm64BootArgs.for_handoff(
            dtb=DTB,
            dtb_phys=0x48200000,
            phys_base=0x40000000,
            mem_size=8 * 1024**3,
            kernel_top=0x50000000,
            command_line="-v",
        )
        self.assertEqual(block.device_tree_length, len(DTB))
        self.assertEqual(block.device_tree_p, 0x48200000)
        self.assertEqual(block.mem_size, block.mem_size_actual)
        self.assertEqual(block.boot_flags, 0)

    def test_no_kernel_is_started_by_this_module(self) -> None:
        source = (ROOT / "tools" / "handoff" / "boot_args.py").read_text()
        for forbidden in ("msr ", "br x", "exec", "subprocess", "ctypes"):
            self.assertNotIn(forbidden, source.replace("execution", ""))


class CliTests(unittest.TestCase):
    def test_cli_writes_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "board.dtb"
            dtb.write_bytes(DTB)
            out = Path(tmp) / "args.bin"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "handoff" / "boot_args.py"),
                    "--dtb", str(dtb),
                    "--dtb-phys", "0x48200000",
                    "--phys-base", "0x40000000",
                    "--mem-size", "0x100000000",
                    "--kernel-top", "0x48000000",
                    "--cmdline", "-v",
                    "--out", str(out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            blob = out.read_bytes()
            self.assertEqual(len(blob), 1152)
            self.assertEqual(struct.unpack_from(">Q", blob, 96)[0], 0x48200000)

    def test_cli_rejects_non_fdt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "board.dtb"
            dtb.write_bytes(b"not a dtb")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "handoff" / "boot_args.py"),
                    "--dtb", str(dtb),
                    "--dtb-phys", "0", "--phys-base", "0",
                    "--mem-size", "1", "--kernel-top", "0",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("FDT magic", proc.stderr)

    def test_cli_refuses_dev_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dtb = Path(tmp) / "board.dtb"
            dtb.write_bytes(DTB)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "tools" / "handoff" / "boot_args.py"),
                    "--dtb", str(dtb),
                    "--dtb-phys", "0", "--phys-base", "0",
                    "--mem-size", "1", "--kernel-top", "0",
                    "--out", "/dev/sda",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
