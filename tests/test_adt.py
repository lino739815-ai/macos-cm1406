import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "device-tree"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "handoff"))
from adt import convert_linux_dtb, parse_adt  # noqa: E402
from fdt import Builder, parse_dtb  # noqa: E402
from test_fdt import sample_dtb  # noqa: E402


class TestADT(unittest.TestCase):
    def test_convert_roundtrip(self):
        root = parse_dtb(sample_dtb())
        import boot_args as BA
        ba = BA.BootArgs(mem_size=8 << 30, command_line=b"-v").encode()
        adt = convert_linux_dtb(root, dram_size=8 << 30, boot_args=ba)
        (props, children), end = parse_adt(adt)
        self.assertEqual(end, len(adt))
        self.assertEqual(props["model"], b"Google Tarkin board\x00")
        chosen = children[0][0]
        self.assertEqual(int.from_bytes(chosen["dram-size"], "little"), 8 << 30)
        self.assertEqual(chosen["boot-args"], ba)
        self.assertIn("nvram-proxy-data", chosen)

    def test_arm_io_children_present(self):
        root = parse_dtb(sample_dtb())
        adt = convert_linux_dtb(root, dram_size=4 << 30)
        (_, children), _ = parse_adt(adt)
        arm_io_children = children[1][1]
        self.assertGreaterEqual(len(arm_io_children), 3)  # cpus, gic, timer

    def test_cpu_count(self):
        root = parse_dtb(sample_dtb())
        adt = convert_linux_dtb(root, dram_size=4 << 30)
        (_, children), _ = parse_adt(adt)
        cpus_props = children[1][1][0][0]
        self.assertEqual(int.from_bytes(cpus_props["cpu-count"], "little"), 8)


if __name__ == "__main__":
    unittest.main()
