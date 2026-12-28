#!/usr/bin/env python3
"""Pack+sign a FIT into a vboot kernel blob, off-device (pure Python stdlib).

Status: DEVELOPMENT [EXPÉRIMENTAL]. This reimplements, in stdlib-only Python,
the exact subset of `futility vbutil_kernel --pack` needed for our FIT
payloads, following the upstream vboot sources (mitre/chromiumos vboot,
see docs/INSTALLER_USB.md):

* body blob  = FIT padded to 4 KiB | cmdline config area (4 KiB) |
  params area (4 KiB, zero for non-x86) | bootloader area (4 KiB multiple)
  -- the layout of CreateKernelBlob() in futility/vb1_helper.c;
* preamble   = struct vb2_kernel_preamble (header v2.2, 116 bytes) +
  body signature + preamble signature, zero-padded so that
  keyblock+preamble reaches --pad bytes (default 65536, futility's default);
* signatures = RSA PKCS#1 v1.5 over DigestInfo||digest (SHA1/SHA256/SHA512
  per key algorithm), same construction as vb2_calculate_signature();
* the keyblock file is embedded verbatim, exactly as futility does.

Keys are supplied by path at runtime and are NEVER committed or embedded:
the ChromeOS developer keys (kernel.keyblock + kernel_data_key.vbprivk) are
public test keys shipped on every Chromebook in Developer Mode
(/usr/share/vboot/devkeys/) and mirrored in upstream vboot's tests/devkeys/.

The produced blob is verified internally (both signatures recomputed from
the keyblock's public key) before it is written. That proves structural
validity; whether depthcharge accepts a non-Linux FIT kernel entry remains
[THÉORIQUE] until tried on a real CM1406 (docs/BOOT_PROCESS.md S4).

Writes one regular file only; refuses /dev/* paths and overwrites without
--force. Flashing (mk_usb_image.py) is a separate step.
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import struct
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SECTOR_PAD = 4096
CONFIG_SIZE = 4096
PARAMS_SIZE = 4096
DEFAULT_PAD = 65536
MAX_BLOB = 64 * 1024 * 1024
PREAMBLE_SIZE = 116
KEYBLOCK_MAGIC = b"CHROMEOS"
KEYBLOCK_HEADER_SIZE = 112  # sizeof(struct vb2_keyblock)
DATA_KEY_OFFSET_IN_KEYBLOCK = 80  # offsetof(vb2_keyblock, data_key)

# vb2_crypto_algorithm -> (hashlib name, DigestInfo prefix)
ALGORITHMS = {
    0: ("sha1", bytes.fromhex("3021300906052b0e03021a05000410")),
    1: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
    2: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440")),
    3: ("sha1", bytes.fromhex("3021300906052b0e03021a05000410")),
    4: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
    5: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440")),
}


class SignError(ValueError):
    """Refusal or invalid input: no blob was produced."""


# -------------------------------------------------------------- DER parsing


def _der_tlv(data: bytes, pos: int) -> Tuple[int, int, int]:
    tag = data[pos]
    pos += 1
    first = data[pos]
    pos += 1
    if first & 0x80:
        nbytes = first & 0x7F
        length = int.from_bytes(data[pos:pos + nbytes], "big")
        pos += nbytes
    else:
        length = first
    return tag, length, pos


def _der_sequence_ints(data: bytes) -> List[int]:
    tag, length, pos = _der_tlv(data, 0)
    if tag != 0x30:
        raise SignError("private key DER: expected SEQUENCE")
    end = pos + length
    values: List[int] = []
    while pos < end:
        child_tag, child_len, vstart = _der_tlv(data, pos)
        if child_tag == 0x02:  # INTEGER
            values.append(int.from_bytes(data[vstart:vstart + child_len], "big"))
        pos = vstart + child_len
    return values


def _der_encode_length(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    raw = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(raw)]) + raw


def _der_encode_int(value: int) -> bytes:
    raw = value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big")
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return b"\x02" + _der_encode_length(len(raw)) + raw


def _der_encode_rsa_private(n: int, e: int, d: int) -> bytes:
    """Minimal RSAPrivateKey DER (version,n,e,d,1,1,1,1,1) for test keys."""
    body = b"".join(_der_encode_int(v) for v in (0, n, e, d, 1, 1, 1, 1, 1))
    return b"\x30" + _der_encode_length(len(body)) + body


# ---------------------------------------------------------------- key files


def parse_private_key(data: bytes) -> Tuple[int, int, int, int]:
    """Parse a .vbprivk (vb2_packed_private_key + PKCS#1 DER).

    Returns (algorithm, n, e, d)."""
    if len(data) < 8:
        raise SignError("private key file too small")
    algorithm = struct.unpack_from("<I", data, 0)[0]
    if algorithm not in ALGORITHMS:
        raise SignError(f"unsupported private key algorithm {algorithm} "
                        "(supported: RSA1024/2048 with SHA1/SHA256/SHA512)")
    ints = _der_sequence_ints(data[8:])
    if len(ints) < 4:
        raise SignError("private key DER has fewer than 4 integers")
    _version, n, e, d = ints[0], ints[1], ints[2], ints[3]
    if e != 65537:
        raise SignError(f"private key exponent is {e}, vb2 packed keys "
                        "require 65537")
    return algorithm, n, e, d


def parse_keyblock(data: bytes) -> Tuple[int, int, int]:
    """Parse a kernel keyblock. Returns (keyblock_size, algorithm, n).

    The data_key blob layout follows vb2_unpack_key_data()
    (host/lib/host_key2.c): [arrsize u32][n0inv u32][n limbs][rr limbs],
    limbs little-endian (least significant first); exponent implicitly
    65537. The modulus byte string is therefore reversed to big-endian."""
    if len(data) < KEYBLOCK_HEADER_SIZE or data[:8] != KEYBLOCK_MAGIC:
        raise SignError("keyblock: bad magic (expected CHROMEOS keyblock)")
    size = struct.unpack_from("<I", data, 16)[0]
    if size > len(data) or size < KEYBLOCK_HEADER_SIZE:
        raise SignError(f"keyblock: implausible keyblock_size {size}")
    base = DATA_KEY_OFFSET_IN_KEYBLOCK
    key_offset = struct.unpack_from("<I", data, base)[0]
    key_size = struct.unpack_from("<I", data, base + 8)[0]
    algorithm = struct.unpack_from("<I", data, base + 16)[0]
    if algorithm not in ALGORITHMS:
        raise SignError(f"keyblock: unsupported data key algorithm {algorithm}")
    key_start = base + key_offset
    if key_start + 8 > len(data):
        raise SignError("keyblock: data key extends past end of file")
    arrsize = struct.unpack_from("<I", data, key_start)[0]
    n_bytes = arrsize * 4
    if n_bytes == 0 or 8 + 2 * n_bytes != key_size:
        raise SignError(f"keyblock: bad RSA blob layout (arrsize={arrsize}, "
                        f"key_size={key_size})")
    if key_start + 8 + n_bytes > len(data):
        raise SignError("keyblock: data key extends past end of file")
    n_le = data[key_start + 8:key_start + 8 + n_bytes]
    n = int.from_bytes(n_le, "little")
    return size, algorithm, n


# ---------------------------------------------------------------- RSA core


def _emsa_encode(digest: bytes, prefix: bytes, k: int) -> int:
    t = prefix + digest
    if len(t) + 11 > k:
        raise SignError("key too small for this hash algorithm")
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return int.from_bytes(em, "big")


def rsa_sign(data: bytes, algorithm: int, n: int, d: int) -> bytes:
    hash_name, prefix = ALGORITHMS[algorithm]
    digest = hashlib.new(hash_name, data).digest()
    k = (n.bit_length() + 7) // 8
    return pow(_emsa_encode(digest, prefix, k), d, n).to_bytes(k, "big")


def rsa_verify(data: bytes, signature: bytes, algorithm: int, n: int) -> bool:
    hash_name, prefix = ALGORITHMS[algorithm]
    k = (n.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    digest = hashlib.new(hash_name, data).digest()
    expected = _emsa_encode(digest, prefix, k)
    return pow(int.from_bytes(signature, "big"), 65537, n) == expected


# ------------------------------------------------------------------- packing


def _roundup(value: int, align: int = SECTOR_PAD) -> int:
    return (value + align - 1) // align * align


def _process_config(raw: bytes) -> bytes:
    """Mirror ReadConfigFile: <4 KiB raw, newlines to spaces, trim trailing."""
    if len(raw) >= CONFIG_SIZE:
        raise SignError(f"config file too large ({len(raw)} >= {CONFIG_SIZE})")
    return raw.replace(b"\n", b" ").rstrip(b" ")


def build_body(fit: bytes, config: bytes = b"", bootloader: bytes = b"") -> bytes:
    """Kernel body blob: FIT | config area | params area | bootloader area."""
    body = bytearray()
    body += fit
    body += b"\x00" * (_roundup(len(fit)) - len(fit))
    cfg = _process_config(config)
    body += cfg + b"\x00" * (CONFIG_SIZE - len(cfg))
    body += b"\x00" * PARAMS_SIZE
    body += bootloader
    body += b"\x00" * (_roundup(len(bootloader)) - len(bootloader))
    return bytes(body)


def _pack_signature(sig_offset: int, sig_size: int, data_size: int) -> bytes:
    return struct.pack("<IIIIII", sig_offset, 0, sig_size, 0, data_size, 0)


def pack_blob(fit: bytes, keyblock_data: bytes, privkey_data: bytes,
              config: bytes = b"", bootloader: bytes = b"",
              version: int = 1, flags: int = 0, pad: int = DEFAULT_PAD,
              body_load_address: int = 0) -> bytes:
    """Return the full signed kernel blob (keyblock | preamble | body)."""
    kb_size, kb_alg, kb_n = parse_keyblock(keyblock_data)
    algorithm, n, _e, d = parse_private_key(privkey_data)
    if algorithm != kb_alg or n != kb_n:
        raise SignError("private key does not match the keyblock's data key "
                        "(algorithm or modulus mismatch); refusing to pack")

    body = build_body(fit, config, bootloader)
    kernel_area = _roundup(len(fit))
    bootloader_offset = kernel_area + CONFIG_SIZE + PARAMS_SIZE
    bootloader_size = _roundup(len(bootloader))

    sig_size = (n.bit_length() + 7) // 8
    body_sig = rsa_sign(body, algorithm, n, d)

    signed_size = PREAMBLE_SIZE + sig_size
    preamble_size = max(signed_size + sig_size, pad - kb_size)
    header = struct.pack(
        "<II24sIIIIQQII24sQIII",
        preamble_size, 0,
        _pack_signature(PREAMBLE_SIZE + sig_size, sig_size, signed_size),
        2, 2,  # header version 2.2
        version, 0,
        body_load_address,
        body_load_address + bootloader_offset,
        bootloader_size, 0,
        _pack_signature(PREAMBLE_SIZE, sig_size, len(body)),
        0, 0, 0,  # vmlinuz header addr/size (non-x86: unused), reserved
        flags,
    )
    assert len(header) == PREAMBLE_SIZE
    preamble_sig = rsa_sign(header + body_sig, algorithm, n, d)
    preamble = header + body_sig + preamble_sig
    preamble += b"\x00" * (preamble_size - len(preamble))

    blob = keyblock_data[:kb_size] + preamble + body
    if len(blob) > MAX_BLOB:
        raise SignError(f"signed blob is {len(blob)} bytes, kernel partition "
                        f"holds {MAX_BLOB}")
    return blob


def verify_blob(blob: bytes) -> Dict[str, object]:
    """Verify a packed blob against the public key in its own keyblock.

    Returns a summary dict; raises SignError on any mismatch."""
    kb_size, algorithm, n = parse_keyblock(blob)
    pre = kb_size
    if len(blob) < pre + PREAMBLE_SIZE:
        raise SignError("blob too small for a kernel preamble")
    (preamble_size, _r0, _psig, _maj, _min, kernel_version, _r1,
     _body_load, _boot_addr, _boot_size, _r2, bodysig,
     _vm_addr, _vm_size, _r3, flags) = struct.unpack_from(
        "<II24sIIIIQQII24sQIII", blob, pre)
    body_sig_off, _br, body_sig_size, _br2, body_size, _br3 = struct.unpack(
        "<IIIIII", bodysig)
    pre_sig_off, _pr, pre_sig_size, _pr2, signed_size, _pr3 = struct.unpack(
        "<IIIIII", _psig)
    body_start = pre + preamble_size
    body = blob[body_start:body_start + body_size]
    if len(body) != body_size:
        raise SignError("blob truncated: body extends past end of file")
    body_sig = blob[pre + body_sig_off:pre + body_sig_off + body_sig_size]
    if not rsa_verify(body, body_sig, algorithm, n):
        raise SignError("body signature does NOT verify")
    header = blob[pre:pre + PREAMBLE_SIZE]
    signed = blob[pre:pre + signed_size]
    pre_sig = blob[pre + pre_sig_off:pre + pre_sig_off + pre_sig_size]
    if not rsa_verify(signed, pre_sig, algorithm, n):
        raise SignError("preamble signature does NOT verify")
    return {
        "keyblock_size": kb_size,
        "preamble_size": preamble_size,
        "body_offset": body_start,
        "body_size": body_size,
        "kernel_version": kernel_version,
        "flags": flags,
        "algorithm": algorithm,
        "header_matches": header == signed[:PREAMBLE_SIZE],
    }


def build_signed(out: Path, fit_path: Path, keyblock_path: Path,
                 signprivate_path: Path, config_path: Optional[Path] = None,
                 bootloader_path: Optional[Path] = None,
                 version: int = 1, flags: int = 0, pad: int = DEFAULT_PAD,
                 force: bool = False) -> Dict[str, object]:
    """Read inputs, pack+sign, self-verify, write the blob + .sha256 sidecar."""
    if str(out).startswith("/dev/"):
        raise SignError(f"refusing to write to a device path: {out}")
    if out.exists() and not force:
        raise SignError(f"{out} already exists (use --force to overwrite)")
    fit = fit_path.read_bytes()
    if not fit:
        raise SignError("FIT file is empty")
    config = config_path.read_bytes() if config_path else b""
    bootloader = bootloader_path.read_bytes() if bootloader_path else b""
    blob = pack_blob(fit, keyblock_path.read_bytes(),
                     signprivate_path.read_bytes(), config, bootloader,
                     version=version, flags=flags, pad=pad)
    summary = verify_blob(blob)  # never write an unverified blob
    out.write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    out.with_name(out.name + ".sha256").write_text(
        f"{digest}  {out.name}\n", encoding="utf-8")
    summary["out"] = str(out)
    summary["total_bytes"] = len(blob)
    summary["sha256"] = digest
    return summary


# ------------------------------------------------------------- self-test key


def _generate_test_key(bits: int = 1024) -> Tuple[int, int, int]:
    """Ephemeral RSA key for --self-test only (discarded afterwards)."""
    small = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]

    def is_prime(cand: int) -> bool:
        if any(cand % p == 0 for p in small):
            return cand in small
        d = cand - 1
        r = 0
        while d % 2 == 0:
            d //= 2
            r += 1
        for a in small:
            x = pow(a, d, cand)
            if x in (1, cand - 1):
                continue
            for _ in range(r - 1):
                x = (x * x) % cand
                if x == cand - 1:
                    break
            else:
                return False
        return True

    def gen_prime() -> int:
        while True:
            cand = secrets.randbits(bits) | (1 << (bits - 1)) | 1
            if is_prime(cand):
                return cand

    e = 65537
    while True:
        p, q = gen_prime(), gen_prime()
        if p == q:
            continue
        phi = (p - 1) * (q - 1)
        try:
            d = pow(e, -1, phi)
        except ValueError:
            continue
        return p * q, e, d


def _self_test() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        n, e, dd = _generate_test_key(512)  # primes of 512 bits -> 1024-bit key
        assert rsa_verify(b"abc", rsa_sign(b"abc", 1, n, dd), 1, n)
        # synthetic keyblock (algorithm 1 = RSA1024_SHA256), real blob layout:
        # [arrsize][n0inv][n little-endian][rr]
        n_bytes = (n.bit_length() + 7) // 8
        arrsize = n_bytes // 4
        n0inv = (-pow(n & 0xFFFFFFFF, -1, 1 << 32)) % (1 << 32)
        blob = (struct.pack("<II", arrsize, n0inv)
                + n.to_bytes(n_bytes, "little") + b"\x00" * n_bytes)
        packed_key = struct.pack("<IIIIIIII", 32, 0, len(blob), 0, 1, 0, 1, 0)
        keyblock = bytearray(80 + 32 + len(blob))
        keyblock[0:8] = KEYBLOCK_MAGIC
        struct.pack_into("<II", keyblock, 8, 2, 1)
        struct.pack_into("<I", keyblock, 16, len(keyblock))
        keyblock[80:112] = packed_key
        keyblock[112:112 + len(blob)] = blob
        priv = struct.pack("<II", 1, 0) + _der_encode_rsa_private(n, e, dd)
        out = d / "k.bin"
        fit = d / "f.itb"
        fit.write_bytes(b"FAKEFIT" * 100)
        kb = d / "kernel.keyblock"
        kb.write_bytes(bytes(keyblock))
        sk = d / "kernel_data_key.vbprivk"
        sk.write_bytes(priv)
        summary = build_signed(out, fit, kb, sk)
        assert verify_blob(out.read_bytes())["body_size"] > 0
        assert summary["total_bytes"] == out.stat().st_size


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pack+sign a FIT into a vboot kernel blob, off-device, "
                    "with caller-supplied ChromeOS devkeys (public test keys).")
    parser.add_argument("--fit", help="unsigned FIT (.itb) from mk_fit.py")
    parser.add_argument("--keyblock", help="kernel.keyblock (devkeys)")
    parser.add_argument("--signprivate", help="kernel_data_key.vbprivk (devkeys)")
    parser.add_argument("--out", help="signed kernel blob output file")
    parser.add_argument("--config", help="cmdline file (<4 KiB, default empty)")
    parser.add_argument("--bootloader", help="bootloader stub file (default empty)")
    parser.add_argument("--version", type=int, default=1, help="kernel version (default 1)")
    parser.add_argument("--flags", type=int, default=0,
                        help="preamble flags (default 0; 0x1 froze CM1406 boot)")
    parser.add_argument("--pad", type=int, default=DEFAULT_PAD,
                        help="total keyblock+preamble pad in bytes (default 65536)")
    parser.add_argument("--force", action="store_true",
                        help="overwrite --out if it exists")
    parser.add_argument("--self-test", action="store_true",
                        help="pack+verify with an ephemeral synthetic key")
    args = parser.parse_args(argv)

    if args.self_test:
        _self_test()
        print("self-test: OK")
        return 0
    if not (args.fit and args.keyblock and args.signprivate and args.out):
        parser.error("--fit, --keyblock, --signprivate and --out are required "
                     "(or use --self-test)")

    try:
        summary = build_signed(
            Path(args.out), Path(args.fit), Path(args.keyblock),
            Path(args.signprivate),
            config_path=Path(args.config) if args.config else None,
            bootloader_path=Path(args.bootloader) if args.bootloader else None,
            version=args.version, flags=args.flags, pad=args.pad,
            force=args.force,
        )
    except (SignError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"signed blob : {summary['out']} ({summary['total_bytes']} bytes)")
    print(f"  keyblock {summary['keyblock_size']} + preamble "
          f"{summary['preamble_size']} (pad {args.pad}) + body "
          f"{summary['body_size']} @ {summary['body_offset']}")
    print(f"  kernel_version={summary['kernel_version']} flags={summary['flags']}")
    print(f"sha256      : {summary['sha256']}  (+ .sha256 sidecar)")
    print("verified    : body + preamble signatures OK against keyblock key")
    print("WARNING: structurally valid vboot blob, but depthcharge acceptance "
          "of our non-Linux FIT entry is not yet demonstrated on hardware. "
          "Flash via mk_usb_image.py --payload (external USB only).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
