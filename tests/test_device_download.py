"""Tests du téléchargement macOS sur l'appareil (--download-macos) :
IPSW factice en file:// contenant un kernelcache synthétique (même
fabrique que test_xnu_patcher) -> extraction, patch sur l'appareil,
reconstruction du bundle, marqueur posé. + refus propre sans réseau."""
import hashlib
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
from machobuilder import make_macho  # noqa: E402

HVC0, RET = 0xD4000002, 0xD65F03C0


def synthetic_kernelcache():
    code = struct.pack("<6I", HVC0, RET, HVC0, HVC0, RET, 0x91000000)
    return make_macho([
        {"name": "__TEXT", "vmaddr": 0xFFFFFFF007004000, "vmsize": 0x10000,
         "fileoff": 0x4000, "filesize": 0x8000, "code": code},
        {"name": "__DATA", "vmaddr": 0xFFFFFFF007020000, "vmsize": 0x4000,
         "fileoff": 0xC000, "filesize": 0x2000},
    ])


class DeviceDownloadTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.td.name)
        self.src = self.root / "src"
        self.src.mkdir()
        copies = [
            ("installer/device/cm1406-device-install.sh", "cm1406-device-install.sh"),
            ("installer/device/write_table.py", "write_table.py"),
            ("installer/device/extract_ipsw.py", "extract_ipsw.py"),
            ("installer/device/CM1406_INSTALLER_ROOT", "CM1406_INSTALLER_ROOT"),
            ("macos/cm1406/xnu/patch_xnu_cm1406.py", "patch_xnu_cm1406.py"),
            ("tools/handoff/macho.py", "macho.py"),
            ("boot/fit/mkpayload.py", "mkpayload.py"),
            ("boot/fit/mk_fit.py", "mk_fit.py"),
            ("boot/fit/mk_vblock.py", "mk_vblock.py"),
            ("tools/device-tree/fdt.py", "fdt.py"),
        ]
        for src_rel, dst_name in copies:
            shutil.copy(REPO / src_rel, self.src / dst_name)
        (self.src / "stage0.bin").write_bytes(b"FAKESTAGE0" * 512)
        (self.src / "adt.bin").write_bytes(b"FAKEADT" * 64)
        (self.src / "boot_args.bin").write_bytes(b"\x00" * 1152)
        self.old_fit = b"OLDPROBE-FIT"
        (self.src / "payload.fit").write_bytes(self.old_fit)
        (self.src / "SHA256SUMS").write_text(
            f"{hashlib.sha256(self.old_fit).hexdigest()}  payload.fit\n")
        # IPSW factice (ZIP) avec un kernelcache synthétique
        self.ipsw = self.root / "fake.ipsw"
        with zipfile.ZipFile(self.ipsw, "w") as z:
            z.writestr("kernelcache.release.fake", synthetic_kernelcache())
            z.writestr("other.txt", "rien")
        self.dl = self.src / "dl"

    def tearDown(self):
        self.td.cleanup()

    def run_installer(self, args):
        env = dict(os.environ)
        env.update({
            "CM1406_SOURCE_DIR": str(self.src),
            "CM1406_DOWNLOAD_DIR": str(self.dl),
            "CM1406_NO_WIFI_PROMPT": "1",
        })
        return subprocess.run(
            ["sh", str(self.src / "cm1406-device-install.sh"), *args],
            capture_output=True, text=True, env=env, timeout=300)

    def test_download_extract_patch_rebuild(self):
        r = self.run_installer(
            ["--download-macos", "--ipsw-url", f"file://{self.ipsw}"])
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("marqueur posé", r.stdout)
        self.assertTrue((self.src / "MACOS_BUNDLE_PRESENT").exists())
        self.assertTrue((self.dl / "extracted" / "kernelcache.patched").exists())
        new_fit = (self.src / "payload.fit").read_bytes()
        self.assertNotEqual(new_fit, self.old_fit)
        self.assertGreater(len(new_fit), len(self.old_fit))
        # Le rebuild doit aussi encapsuler le FIT en vblock (depthcharge
        # refuse un FIT nu dans KERN-A).
        vb = (self.src / "payload.vb").read_bytes()
        self.assertEqual(vb[:8], b"CHROMEOS")
        self.assertIn("payload.vb", (self.src / "SHA256SUMS").read_text())

    def test_download_without_network_refuses_cleanly(self):
        r = self.run_installer(
            ["--download-macos", "--ipsw-url", "http://127.0.0.1:9/nope.ipsw"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Wi-Fi", r.stderr + r.stdout)


if __name__ == "__main__":
    unittest.main()
