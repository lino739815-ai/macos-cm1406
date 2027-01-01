import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "macos" / "cm1406" / "xnu"))
sys.path.insert(0, str(ROOT / "tools" / "handoff"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from macho import MachO  # noqa: E402
from machobuilder import make_macho  # noqa: E402
import patch_xnu_cm1406 as P  # noqa: E402

HVC0 = 0xD4000002
SMC0 = 0xD4000003
RET = 0xD65F03C0


def kernelcache_with_hvc():
    code = struct.pack("<6I", HVC0, RET, HVC0, HVC0, RET, 0x91000000)
    return make_macho([
        {"name": "__TEXT", "vmaddr": 0xFFFFFFF007004000, "vmsize": 0x10000, "fileoff": 0x4000, "filesize": 0x8000, "code": code},
        {"name": "__DATA", "vmaddr": 0xFFFFFFF007020000, "vmsize": 0x4000, "fileoff": 0xC000, "filesize": 0x2000},
    ])


class TestXnuPatcher(unittest.TestCase):
    def test_inventory(self):
        inv = P.inventory(kernelcache_with_hvc())
        self.assertTrue(inv["cputype_arm64"])
        names = [s["name"] for s in inv["segments"]]
        self.assertEqual(names, ["__TEXT", "__DATA"])

    def test_hvc_count_dry_run_does_not_modify(self):
        raw = kernelcache_with_hvc()
        data = bytearray(raw)
        text = MachO.parse(raw).segment("__TEXT")
        n = P.patch_hvc_to_smc(data, text.fileoff, text.filesize, execute=False)
        self.assertEqual(n, 3)
        self.assertEqual(bytes(data), raw)  # inchangé en dry-run

    def test_hvc_patch_execute(self):
        raw = kernelcache_with_hvc()
        data = bytearray(raw)
        text = MachO.parse(raw).segment("__TEXT")
        n = P.patch_hvc_to_smc(data, text.fileoff, text.filesize, execute=True)
        self.assertEqual(n, 3)
        insns = struct.unpack_from("<6I", data, text.fileoff)
        self.assertEqual(insns, (SMC0, RET, SMC0, SMC0, RET, 0x91000000))

    def test_segment_rewrite(self):
        raw = kernelcache_with_hvc()
        mo = MachO.parse(raw)
        data = bytearray(raw)
        report = P.rewrite_segment_vmaddrs(data, mo, 0x40000000, execute=True)
        lo = 0xFFFFFFF007004000
        self.assertEqual(report[0]["vmaddr"], hex(lo))
        self.assertEqual(report[0]["new_vmaddr"], hex(0x40000000))
        self.assertEqual(report[1]["new_vmaddr"], hex(0x40000000 + (0xFFFFFFF007020000 - lo)))
        # Vérifié dans le binaire modifié : relire le LC_SEGMENT_64 __TEXT
        mo2 = MachO.parse(bytes(data))
        self.assertEqual(mo2.segment("__TEXT").vmaddr, 0x40000000)


if __name__ == "__main__":
    unittest.main()
