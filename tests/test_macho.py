import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "handoff"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from macho import MachO, find_arm64_slice, parse_fat  # noqa: E402
from machobuilder import make_fat, make_macho  # noqa: E402


def sample():
    return make_macho(
        [
            {"name": "__TEXT", "vmaddr": 0xFFFFFFF007004000, "vmsize": 0x10000, "fileoff": 0x4000, "filesize": 0x8000},
            {"name": "__DATA", "vmaddr": 0xFFFFFFF007020000, "vmsize": 0x4000, "fileoff": 0xC000, "filesize": 0x2000},
        ],
        fileset_entries=[("com.apple.kernel", 0x4000, 0xFFFFFFF007004000)],
    )


class TestMachO(unittest.TestCase):
    def test_parse_segments(self):
        mo = MachO.parse(sample())
        self.assertTrue(mo.header.is_arm64)
        self.assertEqual(len(mo.segments), 2)
        self.assertEqual(mo.segment("__TEXT").vmaddr, 0xFFFFFFF007004000)
        self.assertEqual(mo.segment("__DATA").filesize, 0x2000)

    def test_vmaddr_range(self):
        lo, hi = MachO.parse(sample()).vmaddr_range()
        self.assertEqual(lo, 0xFFFFFFF007004000)
        self.assertEqual(hi, 0xFFFFFFF007024000)

    def test_fileset_entries(self):
        mo = MachO.parse(sample())
        self.assertEqual(len(mo.fileset_entries), 1)
        entry_id, fileoff, vmaddr = mo.fileset_entries[0]
        self.assertEqual(entry_id, "com.apple.kernel")
        self.assertEqual(vmaddr, 0xFFFFFFF007004000)

    def test_invalid_magic(self):
        with self.assertRaises(ValueError):
            MachO.parse(b"\x00" * 64)

    def test_fat_slice(self):
        fat = make_fat(sample())
        slices = parse_fat(fat)
        self.assertEqual(len(slices), 2)
        off, size = find_arm64_slice(fat)
        mo = MachO.parse(fat[off : off + size])
        self.assertEqual(mo.segment("__TEXT").name, "__TEXT")

    def test_direct_not_fat(self):
        off, size = find_arm64_slice(sample())
        self.assertEqual((off, size), (0, len(sample())))


if __name__ == "__main__":
    unittest.main()
