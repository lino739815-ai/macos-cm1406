"""Tests de installer/tools/validate_usb.sh : la lettre d'énumération
(sda/sdb) ne décide jamais — seul le bus réel (USB/amovible, jamais le
disque système) compte. Régression visée : une clé USB en /dev/sda était
refusée comme « disque interne » par son seul nom."""
import os
import pathlib
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "installer" / "tools" / "validate_usb.sh"


def sim_line(name, tran, rm):
    return f"{name}\t{tran}\t{rm}\t14.5G\tdisk\n"


class ValidateUsbTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.td.name)
        for name in ("sda", "sdb", "sda1", "nvme0n1", "mmcblk0"):
            (self.root / name).touch()

    def tearDown(self):
        self.td.cleanup()

    def run_validate(self, dev_name, sim, system_disk=None):
        env = dict(os.environ)
        env.pop("CM1406_SYSTEM_DISK", None)
        env.update({
            "CM1406_ALLOW_FILE_TARGET": "1",
            "CM1406_LSBLK_OUTPUT": sim,
        })
        if system_disk is not None:
            env["CM1406_SYSTEM_DISK"] = system_disk
        return subprocess.run(
            ["sh", str(SCRIPT), str(self.root / dev_name)],
            capture_output=True, text=True, env=env, timeout=30)

    def test_sda_usb_accepted(self):
        r = self.run_validate("sda", sim_line("sda", "usb", "1"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_sdb_usb_rm0_accepted(self):
        # Certaines clés USB rapportent removable=0 : TRAN=usb suffit.
        r = self.run_validate("sdb", sim_line("sdb", "usb", "0"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_partition_of_usb_disk_accepted(self):
        r = self.run_validate("sda1", sim_line("sda", "usb", "1"))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_sda_sata_refused(self):
        r = self.run_validate("sda", sim_line("sda", "sata", "0"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUS", r.stderr)

    def test_sda_sata_rm1_refused(self):
        # Le bus interne connu l'emporte sur le drapeau amovible.
        r = self.run_validate("sda", sim_line("sda", "sata", "1"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUS", r.stderr)

    def test_internal_classes_refused_despite_usb_sim(self):
        for name in ("nvme0n1", "mmcblk0"):
            r = self.run_validate(name, sim_line(name, "usb", "1"))
            self.assertEqual(r.returncode, 1, name)
            self.assertIn("REFUS", r.stderr)

    def test_system_disk_refused(self):
        r = self.run_validate("sda", sim_line("sda", "usb", "1"),
                              system_disk="sda")
        self.assertEqual(r.returncode, 1)
        self.assertIn("système", r.stderr)

    def test_other_system_disk_does_not_block(self):
        r = self.run_validate("sda", sim_line("sda", "usb", "1"),
                              system_disk="mmcblk0")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_absent_device_refused(self):
        env = dict(os.environ)
        env.pop("CM1406_ALLOW_FILE_TARGET", None)
        r = subprocess.run(
            ["sh", str(SCRIPT), "/dev/cm1406-absent-xyz"],
            capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUS", r.stderr)

    def test_install_sh_delegates_to_validator(self):
        text = (REPO / "install.sh").read_text()
        self.assertIn("installer/tools/validate_usb.sh", text)
        self.assertNotIn("/dev/sda|", text)


if __name__ == "__main__":
    unittest.main()
