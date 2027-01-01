"""Tests de l'installateur appareil (installer/device/) sur fichier factice :
dry-run sans écriture, refus sans bundle, refus cible=source, confirmations,
et écriture réelle GPT+FIT sur un fichier régulier (jamais un vrai disque)."""
import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
DEV = REPO / "installer" / "device"
PHRASE = "EFFACE-CHROMEOS-ET-INSTALLE-MACOS"
KERN_FIRST = 8192
SECTOR = 512


class DeviceInstallerTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.td.name)
        self.src = self.root / "src"
        self.src.mkdir()
        for name in ["cm1406-device-install.sh", "write_table.py", "CM1406_INSTALLER_ROOT"]:
            shutil.copy(DEV / name, self.src / name)
        self.fit = b"FAKEFIT" * 1024 + bytes(range(256)) * 4
        (self.src / "payload.fit").write_bytes(self.fit)
        (self.src / "SHA256SUMS").write_text(
            f"{hashlib.sha256(self.fit).hexdigest()}  payload.fit\n")
        # cible factice : fichier régulier clairsemé de 512 Mio (le layout
        # KERN-A finit à 270336 secteurs ≈ 138 Mio, + DATA minimale) —
        # autorisé uniquement par l'env de test, jamais un vrai disque.
        self.target = self.root / "emmc.img"
        with open(self.target, "wb") as f:
            f.truncate(512 * 1024 * 1024)
        self.before = self._sample_hash()

    def _sample_hash(self):
        # Échantillon tête (MBR+GPT+FIT@4 Mio) + queue (GPT backup) : rapide
        # sur fichier clairsemé, et couvre toutes les zones qu'on écrit.
        data = self.target.open("rb")
        try:
            head = data.read(16 * 1024 * 1024)
            data.seek(-1024 * 1024, os.SEEK_END)
            tail = data.read()
        finally:
            data.close()
        return hashlib.sha256(head + tail).hexdigest()

    def tearDown(self):
        self.td.cleanup()

    def run_installer(self, args, inp="", extra_env=None):
        env = dict(os.environ)
        env.update({
            "CM1406_SOURCE_DIR": str(self.src),
            "CM1406_TARGET_DEV": str(self.target),
            "CM1406_SOURCE_DEV": "/dev/sdtest-usb",
            "CM1406_ALLOW_FILE_TARGET": "1",
        })
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["sh", str(self.src / "cm1406-device-install.sh"), *args],
            input=inp, capture_output=True, text=True, env=env, timeout=120)

    def unchanged(self):
        return self._sample_hash() == self.before

    def test_dry_run_writes_nothing(self):
        r = self.run_installer([])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("DRY-RUN", r.stdout)
        self.assertTrue(self.unchanged())

    def test_execute_refuses_without_bundle(self):
        r = self.run_installer(["--execute"], inp=f"emmc.img\n{PHRASE}\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("bundle", r.stderr.lower())
        self.assertTrue(self.unchanged())

    def test_execute_refuses_wrong_device_name(self):
        (self.src / "MACOS_BUNDLE_PRESENT").write_text("bundle\n")
        r = self.run_installer(["--execute"], inp="pas-la-cible\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Annulé", r.stdout)
        self.assertTrue(self.unchanged())

    def test_execute_refuses_wrong_phrase(self):
        (self.src / "MACOS_BUNDLE_PRESENT").write_text("bundle\n")
        r = self.run_installer(["--execute"], inp="emmc.img\nmauvaise-phrase\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Annulé", r.stdout)
        self.assertTrue(self.unchanged())

    def test_execute_refuses_target_equals_source(self):
        (self.src / "MACOS_BUNDLE_PRESENT").write_text("bundle\n")
        r = self.run_installer(["--execute"], inp="",
                               extra_env={"CM1406_SOURCE_DEV": str(self.target)})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("source", r.stderr.lower())
        self.assertTrue(self.unchanged())

    def test_happy_path_writes_gpt_and_fit(self):
        (self.src / "MACOS_BUNDLE_PRESENT").write_text("bundle\n")
        r = self.run_installer(["--execute"], inp=f"emmc.img\n{PHRASE}\n")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("sha256=OK", r.stdout)
        data = self.target.read_bytes()
        self.assertEqual(data[512:520], b"EFI PART")
        off = KERN_FIRST * SECTOR
        self.assertEqual(data[off:off + len(self.fit)], self.fit)

    def test_repo_dir_without_payload_refuses(self):
        # Depuis le dossier du dépôt (pas de payload.fit construit) : refus clair.
        env = dict(os.environ)
        env.pop("CM1406_SOURCE_DIR", None)
        r = subprocess.run(
            ["sh", str(DEV / "cm1406-device-install.sh")],
            capture_output=True, text=True, env=env, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("payload.fit", r.stderr)


if __name__ == "__main__":
    unittest.main()
