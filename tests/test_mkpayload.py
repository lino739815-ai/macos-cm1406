import hashlib
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "boot" / "fit"))
from mkpayload import BUNDLE_HDR_SIZE, BUNDLE_MAGIC, assemble, make_bundle  # noqa: E402


class TestMkpayload(unittest.TestCase):
    def setUp(self):
        self.kc = b"KC" * 300
        self.adt = b"ADT" * 100
        self.ba = b"BA" * 50
        self.bundle = make_bundle(self.kc, self.adt, self.ba, entry_offset=0x1234, phys_base=0x40000000, allow_jump=True)

    def test_header_fields(self):
        magic, entry, phys, kc_off, kc_size, adt_off, adt_size, ba_off, ba_size = struct.unpack_from("<QQQQQQQQQ", self.bundle, 0)
        self.assertEqual(magic, BUNDLE_MAGIC)
        self.assertEqual(entry, 0x1234)
        self.assertEqual(phys, 0x40000000)
        self.assertEqual(kc_off, BUNDLE_HDR_SIZE)
        self.assertEqual(kc_size, len(self.kc))
        self.assertEqual(adt_off % 8, 0)
        self.assertEqual(ba_off % 8, 0)
        digest = self.bundle[72:104]
        self.assertEqual(digest, hashlib.sha256(self.kc + self.adt + self.ba).digest())
        flags = struct.unpack_from("<I", self.bundle, 104)[0]
        self.assertEqual(flags & 1, 1)

    def test_payload_roundtrip(self):
        kc_off, = struct.unpack_from("<Q", self.bundle, 24)
        self.assertEqual(self.bundle[kc_off : kc_off + len(self.kc)], self.kc)

    def test_no_jump_flag(self):
        b = make_bundle(self.kc, self.adt, self.ba, entry_offset=0, allow_jump=False)
        flags = struct.unpack_from("<I", b, 104)[0]
        self.assertEqual(flags & 1, 0)

    def test_assemble_patches_image_size(self):
        # depthcharge copie image_size octets du nœud kernel du FIT :
        # l'en-tête arm64 doit couvrir stage0 + bundle.
        hdr = bytearray(64)
        hdr[56:60] = b"\x41\x52\x4d\x64"
        stage0 = bytes(hdr) + b"S" * 100
        out = assemble(stage0, self.bundle)
        image_size, = struct.unpack_from("<Q", out, 16)
        self.assertEqual(image_size, len(out))

    def test_assemble_alignment(self):
        out = assemble(b"S" * 100, self.bundle)
        # bundle commence à l'offset aligné 8 après stage0
        self.assertEqual(out[104:112], self.bundle[:8])
        self.assertEqual(assemble(b"S" * 8, None), b"S" * 8)


if __name__ == "__main__":
    unittest.main()
