"""Tests de boot/fit/mk_vblock.py et de l'en-tête arm64 du stage0.

Régression visée (clé flashée « terminée » mais non bootable) :
depthcharge/libvboot exige, dans KERN-A, un vblock (keyblock + préambule
signés) et un FIT contenant une image FDT ; il saute à l'offset 0 de
l'Image arm64, donc code0 doit brancher vers _start (pas boucler).
Ce fichier rejoue, en Python, les contrôles de libvboot
(vb2_verify_keyblock_hash SHA-512, vb2_verify_kernel_preamble,
vb2_verify_data, vb2_unpack_key_buffer) sur le blob produit.
"""
import hashlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "boot" / "fit"))
sys.path.insert(0, str(ROOT / "boot" / "stage0"))
from mk_vblock import generate_key, load_or_generate, pack_vblock  # noqa: E402
from mkimage_header import make_header  # noqa: E402

DIGESTINFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")


def _u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def _sig(b, o):
    return _u32(b, o), _u32(b, o + 8), _u32(b, o + 16)  # sig_offset, sig_size, data_size


class TestVBlock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = generate_key()
        cls.n = int(cls.key["n"], 16)
        cls.e = cls.key["e"]
        cls.fit = b"\xd0\x0d\xfe\xed" + b"\x00" * 4092 + b"PAYLOAD"
        cls.vb = pack_vblock(cls.fit, cls.key)

    def _rsa_verify(self, data, sig):
        em = pow(int.from_bytes(sig, "big"), self.e, self.n).to_bytes(256, "big")
        h = hashlib.sha256(data).digest()
        exp = (b"\x00\x01" + b"\xff" * (256 - len(DIGESTINFO_SHA256) - len(h) - 3)
               + b"\x00" + DIGESTINFO_SHA256 + h)
        self.assertEqual(em, exp)

    def test_keyblock_magic_and_hash(self):
        vb = self.vb
        self.assertEqual(vb[:8], b"CHROMEOS")
        self.assertEqual((_u32(vb, 8), _u32(vb, 12)), (2, 1))
        kbs = _u32(vb, 16)
        self.assertEqual(kbs, 952)
        ho, hs, hds = _sig(vb, 48)
        self.assertEqual((hs, hds), (64, 632))
        self.assertEqual(vb[48 + ho:48 + ho + hs],
                         hashlib.sha512(vb[:hds]).digest())
        # flags dev: DEVELOPER_1 | RECOVERY_0 | MINIOS_0
        self.assertEqual(_u32(vb, 72), 0x16)

    def test_packed_data_key(self):
        vb = self.vb
        ko, ksz, alg, kver = _u32(vb, 80), _u32(vb, 88), _u32(vb, 96), _u32(vb, 104)
        self.assertEqual((ko, ksz, alg, kver), (32, 520, 4, 1))
        kd = vb[80 + ko:80 + ko + ksz]
        arrsize, n0inv = struct.unpack_from("<II", kd, 0)
        self.assertEqual(arrsize, 64)
        self.assertEqual(int.from_bytes(kd[8:264], "little"), self.n)
        self.assertEqual(int.from_bytes(kd[264:520], "little"),
                         pow(1 << 4096, 1, self.n))
        self.assertEqual((n0inv * (self.n & 0xFFFFFFFF)) & 0xFFFFFFFF, 0xFFFFFFFF)

    def test_preamble_and_body_signatures(self):
        vb = self.vb
        kbs = _u32(vb, 16)
        pre = vb[kbs:]
        self.assertEqual(_u32(pre, 0), 628)          # preamble_size
        self.assertEqual((_u32(pre, 32), _u32(pre, 36)), (2, 2))
        pso, pss, psd = _sig(pre, 8)
        bso, bss, bds = _sig(pre, 72)
        self.assertEqual((psd, bds), (372, len(self.fit)))
        self.assertEqual(_u32(pre, 64), 0)           # bootloader_size
        self.assertEqual(_u32(pre, 104), 0)          # vmlinuz_header_size
        self._rsa_verify(self.fit, pre[72 + bso:72 + bso + bss])
        self._rsa_verify(pre[:psd], pre[8 + pso:8 + pso + pss])
        # body_offset (keyblock+préambule) doit tenir dans les 64 Kio lus par vb2
        self.assertLessEqual(kbs + _u32(pre, 0), 65536)

    def test_refuses_non_fit(self):
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.bin"
            bad.write_bytes(b"NOTAFIT" * 100)
            r = subprocess.run(
                [sys.executable, str(ROOT / "boot/fit/mk_vblock.py"),
                 "--fit", str(bad), "--out", str(Path(td) / "o.vb"),
                 "--key-file", str(Path(td) / "k.json")],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 1)
            self.assertIn("REFUS", r.stderr)

    def test_key_file_reused(self):
        with tempfile.TemporaryDirectory() as td:
            kf = Path(td) / "sub" / "devkey.json"
            k1 = load_or_generate(kf)
            k2 = load_or_generate(kf)
            self.assertEqual(k1["n"], k2["n"])


class TestArm64Header(unittest.TestCase):
    def test_header_branches_to_start(self):
        h = make_header(1000)
        code0, code1 = struct.unpack_from("<II", h, 0)
        self.assertEqual(code0, 0x14000010)   # b +64 : saut vers _start (offset 64)
        self.assertEqual(code1, 0xD503201F)   # nop
        self.assertEqual(struct.unpack_from("<Q", h, 8)[0], 0x80000)   # text_offset
        self.assertEqual(struct.unpack_from("<Q", h, 16)[0], 1064)     # image_size
        self.assertEqual(h[56:60], b"\x41\x52\x4d\x64")                # magic ARM\x64


if __name__ == "__main__":
    unittest.main()
