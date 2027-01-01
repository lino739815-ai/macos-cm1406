import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "device-tree"))
from fdt import Builder, FDTError, find_dtbs, parse_dtb  # noqa: E402


def sample_dtb():
    b = Builder()
    (b.begin("").prop_str("model", "Google Tarkin board")
     .prop_str("compatible", "google,tarkin")
     .begin("memory@40000000").prop_str("device_type", "memory").prop_u64("reg", 0x40000000, 8 << 30).end_node()
     .begin("cpus"))
    for i in range(8):
        (b.begin(f"cpu@{i:x}")
         .prop_str("compatible", "arm,cortex-a55" if i < 6 else "arm,cortex-a78")
         .prop_u32("reg", i << 8).end_node())
    b.end_node()
    b.begin("interrupt-controller@c000000").prop_str("compatible", "arm,gic-v3").prop_u64("reg", 0x0C000000, 0x40000, 0x0C400000, 0x200000).end_node()
    b.begin("timer").prop_str("compatible", "arm,armv8-timer").end_node()
    b.finish()
    return b.build()


class TestFDT(unittest.TestCase):
    def test_roundtrip_structure(self):
        root = parse_dtb(sample_dtb())
        self.assertEqual(root.prop_str("model"), "Google Tarkin board")
        self.assertEqual(root.prop_str("compatible"), "google,tarkin")
        mem = root.find_path("/memory@40000000")
        self.assertIsNotNone(mem)
        cells = mem.prop_u32s("reg")
        self.assertEqual((cells[0] << 32) | cells[1], 0x40000000)
        self.assertEqual((cells[2] << 32) | cells[3], 8 << 30)

    def test_cpus(self):
        root = parse_dtb(sample_dtb())
        cpus = root.find_path("/cpus")
        self.assertEqual(len(cpus.children), 8)
        self.assertEqual(cpus.children[0].prop_str("compatible"), "arm,cortex-a55")
        self.assertEqual(cpus.children[6].prop_str("compatible"), "arm,cortex-a78")

    def test_invalid_magic(self):
        with self.assertRaises(FDTError):
            parse_dtb(b"\x00" * 64)

    def test_find_dtbs_offsets(self):
        blob = sample_dtb()
        found = find_dtbs(b"\xAA" * 100 + blob + b"\x00" * 50)
        self.assertEqual(found[0][0], 100)
        self.assertEqual(found[0][1], len(blob))

    def test_truncated_rejected(self):
        blob = sample_dtb()
        with self.assertRaises(FDTError):
            parse_dtb(blob[:20])


if __name__ == "__main__":
    unittest.main()
