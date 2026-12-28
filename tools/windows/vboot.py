"""Pure-Python vboot kernel repack (stdlib only) for the Windows builder.

Implements the subset of `futility vbutil_kernel --repack` needed here:
take a stock ChromeOS kernel blob (e.g. extracted from a recovery image),
keep its body byte-for-byte except for the 4 KiB cmdline config area right
after the FIT, and re-sign it with the public ChromeOS developer keys
(kernel.keyblock + kernel_data_key.vbprivk) with flags 0.

The blob layout and RSA signing follow upstream vboot (vb1_helper.c /
2struct.h), reused from tools/installer/sign_offdevice.py (this project):
keyblock | preamble (116-byte header v2.2 + body signature + preamble
signature, zero-padded to 64 KiB total) | body. The produced blob's
signatures are verified against the new keyblock before returning. The
OLD blob is parsed structurally (its MP key may be RSA8192); implausible
structure aborts loudly instead of producing a silently corrupt image.
"""

from __future__ import annotations

import hashlib
import struct
from typing import Dict, Tuple

SECTOR_PAD = 4096
CONFIG_SIZE = 4096
DEFAULT_PAD = 65536
MAX_BLOB = 64 * 1024 * 1024
PREAMBLE_SIZE = 116
KEYBLOCK_MAGIC = b"CHROMEOS"
KEYBLOCK_HEADER_SIZE = 112
DATA_KEY_OFFSET_IN_KEYBLOCK = 80
HEADER_STRUCT = "<II24sIIIIQQII24sQIII"

ALGORITHMS = {
    0: ("sha1", bytes.fromhex("3021300906052b0e03021a05000410")),
    1: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
    2: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440")),
    3: ("sha1", bytes.fromhex("3021300906052b0e03021a05000410")),
    4: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
    5: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440")),
    # RSA8192 group (production/MP signing keys, e.g. recovery images):
    6: ("sha1", bytes.fromhex("3021300906052b0e03021a05000410")),
    7: ("sha256", bytes.fromhex("3031300d060960864801650304020105000420")),
    8: ("sha512", bytes.fromhex("3051300d060960864801650304020305000440")),
}


class VbootError(ValueError):
    """Refusal or invalid blob: nothing was produced."""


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


def _der_sequence_ints(data: bytes) -> list:
    tag, length, pos = _der_tlv(data, 0)
    if tag != 0x30:
        raise VbootError("private key DER: expected SEQUENCE")
    end = pos + length
    values = []
    while pos < end:
        child_tag, child_len, vstart = _der_tlv(data, pos)
        if child_tag == 0x02:
            values.append(int.from_bytes(data[vstart:vstart + child_len], "big"))
        pos = vstart + child_len
    return values


def parse_private_key(data: bytes) -> Tuple[int, int, int, int]:
    """Parse a .vbprivk. Returns (algorithm, n, e, d)."""
    if len(data) < 8:
        raise VbootError("private key file too small")
    algorithm = struct.unpack_from("<I", data, 0)[0]
    if algorithm not in ALGORITHMS:
        raise VbootError(f"unsupported private key algorithm {algorithm}")
    ints = _der_sequence_ints(data[8:])
    if len(ints) < 4:
        raise VbootError("private key DER has fewer than 4 integers")
    _version, n, e, d = ints[0], ints[1], ints[2], ints[3]
    if e != 65537:
        raise VbootError(f"private key exponent is {e}, vb2 packed keys require 65537")
    return algorithm, n, e, d


def parse_keyblock(data: bytes) -> Tuple[int, int, int]:
    """Parse a kernel keyblock. Returns (keyblock_size, algorithm, n)."""
    if len(data) < KEYBLOCK_HEADER_SIZE or data[:8] != KEYBLOCK_MAGIC:
        raise VbootError("keyblock: bad magic (expected CHROMEOS keyblock)")
    size = struct.unpack_from("<I", data, 16)[0]
    if size > len(data) or size < KEYBLOCK_HEADER_SIZE:
        raise VbootError(f"keyblock: implausible keyblock_size {size}")
    base = DATA_KEY_OFFSET_IN_KEYBLOCK
    key_offset = struct.unpack_from("<I", data, base)[0]
    key_size = struct.unpack_from("<I", data, base + 8)[0]
    algorithm = struct.unpack_from("<I", data, base + 16)[0]
    if algorithm not in ALGORITHMS:
        raise VbootError(f"keyblock: unsupported data key algorithm {algorithm}")
    key_start = base + key_offset
    if key_start + 8 > len(data):
        raise VbootError("keyblock: data key extends past end of file")
    arrsize = struct.unpack_from("<I", data, key_start)[0]
    n_bytes = arrsize * 4
    if n_bytes == 0 or 8 + 2 * n_bytes != key_size:
        raise VbootError(f"keyblock: bad RSA blob layout (arrsize={arrsize}, key_size={key_size})")
    if key_start + 8 + n_bytes > len(data):
        raise VbootError("keyblock: data key extends past end of file")
    n_le = data[key_start + 8:key_start + 8 + n_bytes]
    return size, algorithm, int.from_bytes(n_le, "little")


# ---------------------------------------------------------------- RSA core


def _emsa_encode(digest: bytes, prefix: bytes, k: int) -> int:
    t = prefix + digest
    if len(t) + 11 > k:
        raise VbootError("key too small for this hash algorithm")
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


# ------------------------------------------------------------------ parsing


def _roundup(value: int, align: int = SECTOR_PAD) -> int:
    return (value + align - 1) // align * align


def _process_config(raw: bytes) -> bytes:
    """Mirror futility's ReadConfigFile: <4 KiB, newlines to spaces, trim."""
    if len(raw) >= CONFIG_SIZE:
        raise VbootError(f"config/cmdline too large ({len(raw)} >= {CONFIG_SIZE})")
    return raw.replace(b"\n", b" ").rstrip(b" ")


def _pack_signature(sig_offset: int, sig_size: int, data_size: int) -> bytes:
    return struct.pack("<IIIIII", sig_offset, 0, sig_size, 0, data_size, 0)


def parse_preamble(blob: bytes) -> Dict[str, object]:
    """Structural parse of a kernel blob (no signature verification).

    Works for any data-key algorithm (recovery/MP keys are RSA8192):
    keyblock_size comes from the keyblock header, the preamble fields by
    offset. Raises VbootError on implausible/truncated structure. The
    returned dict also carries "algorithm" when the keyblock parses."""
    if len(blob) < KEYBLOCK_HEADER_SIZE or blob[:8] != KEYBLOCK_MAGIC:
        raise VbootError("keyblock: bad magic (expected CHROMEOS keyblock)")
    kb_size = struct.unpack_from("<I", blob, 16)[0]
    if kb_size < KEYBLOCK_HEADER_SIZE or kb_size > MAX_BLOB:
        raise VbootError(f"keyblock: implausible keyblock_size {kb_size}")
    pre = kb_size
    if len(blob) < pre + PREAMBLE_SIZE:
        raise VbootError("blob too small for a kernel preamble")
    (preamble_size, _r0, _psig, _maj, _min, kernel_version, _r1,
     body_load, boot_addr, boot_size, _r2, bodysig,
     _vm_addr, _vm_size, _r3, flags) = struct.unpack_from(HEADER_STRUCT, blob, pre)
    if preamble_size < PREAMBLE_SIZE or pre + preamble_size > len(blob):
        raise VbootError(f"implausible preamble_size {preamble_size}")
    (pre_sig_off, _s0, pre_sig_size, _s1, signed_size,
     _s2) = struct.unpack("<IIIIII", _psig)
    b_off, _b_r, b_size, _b_r2, b_data, _b_r3 = struct.unpack("<IIIIII", bodysig)
    body_start = pre + preamble_size
    if b_data == 0 or body_start + b_data > len(blob):
        raise VbootError("blob truncated: body extends past end of file")
    if not (0 < b_off and b_off + b_size <= preamble_size):
        raise VbootError("implausible body signature location")
    if not (0 < pre_sig_off and pre_sig_off + pre_sig_size <= preamble_size):
        raise VbootError("implausible preamble signature location")
    algorithm = None
    try:
        _sz, algorithm, _n = parse_keyblock(blob)
    except VbootError:
        algorithm = None
    return {
        "keyblock_size": kb_size,
        "preamble_size": preamble_size,
        "body_offset": body_start,
        "body_size": b_data,
        "kernel_version": kernel_version,
        "flags": flags,
        "body_load_address": body_load,
        "bootloader_address": boot_addr,
        "bootloader_size": boot_size,
        "algorithm": algorithm,
        "body_sig_offset": b_off,
        "body_sig_size": b_size,
        "pre_sig_offset": pre_sig_off,
        "pre_sig_size": pre_sig_size,
        "signed_size": signed_size,
    }


def parse_and_verify(blob: bytes) -> Dict[str, object]:
    """parse_preamble + verify both signatures with the blob's own key."""
    info = parse_preamble(blob)
    if info["algorithm"] is None:
        raise VbootError("unsupported data key algorithm in keyblock")
    _sz, algorithm, n = parse_keyblock(blob)
    pre = info["keyblock_size"]
    body = blob[info["body_offset"]:info["body_offset"] + info["body_size"]]
    body_sig = blob[pre + info["body_sig_offset"]:
                    pre + info["body_sig_offset"] + info["body_sig_size"]]
    if not rsa_verify(body, body_sig, algorithm, n):
        raise VbootError("body signature does NOT verify")
    signed = blob[pre:pre + info["signed_size"]]
    pre_sig = blob[pre + info["pre_sig_offset"]:
                   pre + info["pre_sig_offset"] + info["pre_sig_size"]]
    if not rsa_verify(signed, pre_sig, algorithm, n):
        raise VbootError("preamble signature does NOT verify")
    return info


def repack_blob(old_blob: bytes, keyblock_data: bytes, privkey_data: bytes,
                cmdline: bytes, pad: int = DEFAULT_PAD) -> bytes:
    """Re-sign a stock kernel blob with new keys + new cmdline (flags 0).

    The body is preserved byte-for-byte except the 4 KiB config (cmdline)
    area located right after the FIT (roundup of the FDT totalsize to
    4 KiB) -- the same surgery futility --repack performs. The result is
    verified against the new keyblock before being returned. The OLD blob
    is only parsed structurally: its MP/recovery key (RSA8192) does not
    need to verify for the body to be preserved and re-signed."""
    info = parse_preamble(old_blob)
    body = bytearray(old_blob[info["body_offset"]:info["body_offset"] + info["body_size"]])
    if len(body) < 8 or body[:4] != b"\xd0\x0d\xfe\xed":
        raise VbootError("kernel body does not start with an FDT/FIT magic; "
                         "refusing to guess the config area offset")
    fit_size = struct.unpack_from(">I", body, 4)[0]
    cfg_off = _roundup(fit_size)
    if cfg_off + CONFIG_SIZE > len(body):
        raise VbootError(f"implausible FIT size {fit_size}: config area out of body")
    cfg = _process_config(cmdline)
    body[cfg_off:cfg_off + CONFIG_SIZE] = cfg + b"\x00" * (CONFIG_SIZE - len(cfg))

    kb_size, kb_alg, kb_n = parse_keyblock(keyblock_data)
    algorithm, n, _e, d = parse_private_key(privkey_data)
    if algorithm != kb_alg or n != kb_n:
        raise VbootError("private key does not match the keyblock's data key")
    sig_size = (n.bit_length() + 7) // 8
    body_sig = rsa_sign(bytes(body), algorithm, n, d)
    signed_size = PREAMBLE_SIZE + sig_size
    preamble_size = max(signed_size + sig_size, pad - kb_size)
    header = struct.pack(
        HEADER_STRUCT,
        preamble_size, 0,
        _pack_signature(PREAMBLE_SIZE + sig_size, sig_size, signed_size),
        2, 2,
        info["kernel_version"], 0,
        info["body_load_address"],
        info["bootloader_address"],
        info["bootloader_size"], 0,
        _pack_signature(PREAMBLE_SIZE, sig_size, len(body)),
        0, 0, 0,
        0,  # flags: 0 (devkeys-repacked stock kernel, like futility --flags 0)
    )
    assert len(header) == PREAMBLE_SIZE
    preamble_sig = rsa_sign(header + body_sig, algorithm, n, d)
    preamble = header + body_sig + preamble_sig
    preamble += b"\x00" * (preamble_size - len(preamble))
    blob = keyblock_data[:kb_size] + preamble + bytes(body)
    if len(blob) > MAX_BLOB:
        raise VbootError(f"repacked blob is {len(blob)} bytes, kernel partition holds {MAX_BLOB}")
    parse_and_verify(blob)
    return blob
