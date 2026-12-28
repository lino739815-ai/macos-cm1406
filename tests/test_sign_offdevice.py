"""Unit tests for tools/installer/sign_offdevice.py.

The packer is exercised end-to-end with an ephemeral synthetic RSA key
(the real ChromeOS devkeys are public test keys, but tests must stay
hermetic). The synthetic keyblock uses the real vb2_packed_key blob
layout ([arrsize][n0inv][n limbs little-endian][rr], see
vb2_unpack_key_data in upstream host/lib/host_key2.c).

These tests prove the *structure* and signatures of the produced blob.
They do not prove that depthcharge accepts a non-Linux FIT kernel
entry -- that remains [THÉORIQUE] until run on a real CM1406
(docs/BOOT_PROCESS.md S4).
"""

from __future__ import annotations

import hashlib
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "installer"))

import sign_offdevice as signer  # noqa: E402


def synthetic_keyblock(n: int, algorithm: int = 1) -> bytes:
    """Build a minimal valid kernel keyblock embedding modulus n."""
    n_bytes = (n.bit_length() + 7) // 8
    arrsize = n_bytes // 4
    n0inv = (-pow(n & 0xFFFFFFFF, -1, 1 << 32)) % (1 << 32)
    blob = (struct.pack("<II", arrsize, n0inv)
            + n.to_bytes(n_bytes, "little") + b"\x00" * n_bytes)
    packed_key = struct.pack("<IIIIIIII", 32, 0, len(blob), 0,
                             algorithm, 0, 1, 0)
    keyblock = bytearray(80 + 32 + len(blob))
    keyblock[0:8] = signer.KEYBLOCK_MAGIC
    struct.pack_into("<II", keyblock, 8, 2, 1)          # header v2.1
    struct.pack_into("<I", keyblock, 16, len(keyblock))  # keyblock_size
    keyblock[80:112] = packed_key
    keyblock[112:112 + len(blob)] = blob
    return bytes(keyblock)


def synthetic_privkey(n: int, e: int, d: int, algorithm: int = 1) -> bytes:
    return struct.pack("<II", algorithm, 0) + \
        signer._der_encode_rsa_private(n, e, d)


class TestSignOffDevice(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.n, cls.e, cls.d = signer._generate_test_key(512)  # RSA1024
        cls.keyblock = synthetic_keyblock(cls.n)
        cls.privkey = synthetic_privkey(cls.n, cls.e, cls.d)
        cls.fit = b"FAKEFIT" * 200  # 1400 bytes, not 4 KiB aligned

    def pack(self, **kw):
        return signer.pack_blob(self.fit, self.keyblock, self.privkey, **kw)

    def test_pack_verify_roundtrip(self) -> None:
        blob = self.pack()
        summary = signer.verify_blob(blob)
        self.assertEqual(summary["body_offset"], signer.DEFAULT_PAD)
        self.assertEqual(summary["kernel_version"], 1)
        self.assertEqual(summary["flags"], 0)
        self.assertEqual(summary["algorithm"], 1)
        self.assertTrue(summary["header_matches"])
        self.assertEqual(len(blob) % 4096, 0)

    def test_body_layout(self) -> None:
        blob = self.pack(config=b"console=tty0\nquiet\n")
        summary = signer.verify_blob(blob)
        body = blob[summary["body_offset"]:]
        # FIT verbatim, then zero padding to 4 KiB
        self.assertTrue(body.startswith(self.fit))
        fit_area = signer._roundup(len(self.fit))
        self.assertEqual(body[len(self.fit):fit_area],
                         b"\x00" * (fit_area - len(self.fit)))
        # config area: newlines -> spaces, trailing spaces trimmed
        cfg = body[fit_area:fit_area + signer.CONFIG_SIZE]
        self.assertTrue(cfg.startswith(b"console=tty0 quiet"))
        self.assertEqual(cfg[len(b"console=tty0 quiet"):].strip(b"\x00"),
                         b"")
        # params area: zeros for non-x86
        params_off = fit_area + signer.CONFIG_SIZE
        self.assertEqual(body[params_off:params_off + signer.PARAMS_SIZE],
                         b"\x00" * signer.PARAMS_SIZE)

    def test_tampered_body_rejected(self) -> None:
        blob = bytearray(self.pack())
        summary = signer.verify_blob(bytes(blob))
        blob[summary["body_offset"] + 10] ^= 0xFF
        with self.assertRaises(signer.SignError):
            signer.verify_blob(bytes(blob))

    def test_tampered_preamble_rejected(self) -> None:
        blob = bytearray(self.pack())
        pre = signer.verify_blob(bytes(blob))["keyblock_size"]
        blob[pre + 40] ^= 0x01  # kernel_version low byte, inside signed header
        with self.assertRaises(signer.SignError):
            signer.verify_blob(bytes(blob))

    def test_mismatched_private_key_refused(self) -> None:
        n2, e2, d2 = signer._generate_test_key(512)
        other_priv = synthetic_privkey(n2, e2, d2)
        with self.assertRaises(signer.SignError):
            signer.pack_blob(self.fit, self.keyblock, other_priv)

    def test_bad_keyblock_magic_refused(self) -> None:
        bad = b"NOPE" + self.keyblock[4:]
        with self.assertRaises(signer.SignError):
            signer.pack_blob(self.fit, bad, self.privkey)

    def test_oversized_config_refused(self) -> None:
        with self.assertRaises(signer.SignError):
            signer.build_body(self.fit, b"x" * signer.CONFIG_SIZE)

    def test_oversized_pad_refused(self) -> None:
        with self.assertRaises(signer.SignError):
            self.pack(pad=signer.MAX_BLOB + 4096)

    def test_build_signed_writes_blob_and_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            fit_p = d / "f.itb"
            fit_p.write_bytes(self.fit)
            kb_p = d / "kernel.keyblock"
            kb_p.write_bytes(self.keyblock)
            sk_p = d / "kernel_data_key.vbprivk"
            sk_p.write_bytes(self.privkey)
            out = d / "kernel.bin"
            summary = signer.build_signed(out, fit_p, kb_p, sk_p)
            self.assertEqual(out.stat().st_size, summary["total_bytes"])
            sidecar = (d / "kernel.bin.sha256").read_text(encoding="utf-8")
            expected = hashlib.sha256(out.read_bytes()).hexdigest()
            self.assertTrue(sidecar.startswith(expected + "  kernel.bin"))
            signer.verify_blob(out.read_bytes())
            # overwrite without --force is refused
            with self.assertRaises(signer.SignError):
                signer.build_signed(out, fit_p, kb_p, sk_p)

    def test_device_path_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            fit_p = d / "f.itb"
            fit_p.write_bytes(self.fit)
            kb_p = d / "kernel.keyblock"
            kb_p.write_bytes(self.keyblock)
            sk_p = d / "kernel_data_key.vbprivk"
            sk_p.write_bytes(self.privkey)
            with self.assertRaises(signer.SignError):
                signer.build_signed(Path("/dev/null"), fit_p, kb_p, sk_p,
                                    force=True)

    def test_parse_real_layout_sizes(self) -> None:
        # arrsize*4 must equal the RSA-1024 signature size (128)
        size, algorithm, n = signer.parse_keyblock(self.keyblock)
        self.assertEqual((algorithm, n), (1, self.n))
        self.assertEqual(size, len(self.keyblock))


if __name__ == "__main__":
    unittest.main()
