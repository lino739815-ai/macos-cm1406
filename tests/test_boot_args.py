import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "handoff"))
import boot_args as BA  # noqa: E402


class TestBootArgs(unittest.TestCase):
    def _sample(self):
        return BA.BootArgs(
            virt_base=0xFFFFFE0000000000,
            phys_base=0x40000000,
            mem_size=8 << 30,
            mem_size_actual=8 << 30,
            top_of_kernel_data=0x50000000,
            video=BA.BootVideo(v_baseAddr=0x5F000000, v_display=1, v_rowBytes=1920 * 4, v_width=1920, v_height=1200, v_depth=32),
            machine_type=0x8189,
            device_tree_ptr=0x41000000,
            device_tree_length=8192,
            command_line=BA.default_command_line("-v debug=0x144"),
            boot_flags=0,
        )

    def test_size_and_header(self):
        enc = self._sample().encode()
        self.assertEqual(len(enc), BA.BOOT_ARGS_SIZE)
        import struct
        self.assertEqual(struct.unpack_from("<H", enc, BA.OFF_REVISION)[0], 2)
        self.assertEqual(struct.unpack_from("<H", enc, BA.OFF_VERSION)[0], 2)

    def test_offsets_match_header(self):
        # Disposition pexpert/arm64/boot.h : champs u64 après le couple u16.
        self.assertEqual(BA.OFF_VIRT_BASE, 8)
        self.assertEqual(BA.OFF_PHYS_BASE, 16)
        self.assertEqual(BA.OFF_MEM_SIZE, 24)
        self.assertEqual(BA.OFF_TOP_KERNEL_DATA, 32)
        self.assertEqual(BA.OFF_VIDEO, 40)
        self.assertEqual(BA.OFF_MACHINE_TYPE, 88)
        self.assertEqual(BA.OFF_DEVICE_TREE_P, 96)
        self.assertEqual(BA.OFF_DEVICE_TREE_LENGTH, 104)
        self.assertEqual(BA.OFF_COMMAND_LINE, 108)
        self.assertEqual(BA.OFF_BOOT_FLAGS, 1136)
        self.assertEqual(BA.OFF_MEM_SIZE_ACTUAL, 1144)
        self.assertEqual(BA.BOOT_ARGS_SIZE, 1152)

    def test_roundtrip(self):
        s = self._sample()
        d = BA.BootArgs.decode(s.encode())
        self.assertEqual(d.phys_base, 0x40000000)
        self.assertEqual(d.mem_size, 8 << 30)
        self.assertEqual(d.video.v_width, 1920)
        self.assertEqual(d.video.v_rowBytes, 1920 * 4)
        self.assertEqual(d.device_tree_ptr, 0x41000000)
        self.assertEqual(d.device_tree_length, 8192)
        self.assertTrue(d.command_line.startswith(b"-v"))

    def test_command_line_truncated(self):
        ba = BA.BootArgs(command_line=b"x" * 5000)
        dec = BA.BootArgs.decode(ba.encode())
        self.assertLessEqual(len(dec.command_line), BA.BOOT_LINE_LENGTH - 1)

    def test_default_command_line_keys(self):
        cmd = BA.default_command_line().decode()
        self.assertIn("cm1406.platform=1", cmd)
        self.assertIn("cm1406.gicv3=1", cmd)
        self.assertIn("nvda-native=0", cmd)

    def test_decode_short_rejected(self):
        with self.assertRaises(ValueError):
            BA.BootArgs.decode(b"\x00" * 100)


if __name__ == "__main__":
    unittest.main()
