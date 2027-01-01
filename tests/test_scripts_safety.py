import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestScriptsSafety(unittest.TestCase):
    def test_stage2_refuses_internal_targets(self):
        script = ROOT / "installer" / "stage2" / "cm1406-install"
        for target in ("/dev/mmcblk0", "/dev/nvme0n1", "/dev/sda"):
            r = subprocess.run(
                ["sh", str(script), "--fit", "/nonexistent.fit", "--target", target],
                capture_output=True, text=True, timeout=30,
            )
            # FIT absent -> l'installeur doit échouer avant toute écriture.
            self.assertNotEqual(r.returncode, 0, target)
            self.assertIn("introuvable", r.stderr + r.stdout)

    def test_stage2_accepts_sda_usb_letter(self):
        # Régression : /dev/sda n'est plus refusé par son nom — si le bus est
        # USB (ou inconnu en bac à sable), le dry-run affiche le plan.
        script = ROOT / "installer" / "stage2" / "cm1406-install"
        with tempfile.TemporaryDirectory() as td:
            fit = Path(td) / "fake.fit"
            fit.write_bytes(b"FAKEFIT")
            env = dict(os.environ, CM1406_SYSTEM_DISK="mmcblk0")
            r = subprocess.run(
                ["sh", str(script), "--fit", str(fit), "--target", "/dev/sda"],
                capture_output=True, text=True, timeout=30, env=env)
            self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            self.assertIn("plan", r.stdout)
            self.assertNotIn("REFUS", r.stderr + r.stdout)

    def test_stage2_refuses_internal_classes_with_fit(self):
        script = ROOT / "installer" / "stage2" / "cm1406-install"
        with tempfile.TemporaryDirectory() as td:
            fit = Path(td) / "fake.fit"
            fit.write_bytes(b"FAKEFIT")
            for target in ("/dev/mmcblk0", "/dev/nvme0n1"):
                r = subprocess.run(
                    ["sh", str(script), "--fit", str(fit), "--target", target],
                    capture_output=True, text=True, timeout=30)
                self.assertNotEqual(r.returncode, 0, target)
                self.assertIn("REFUS", r.stderr + r.stdout)

    def test_stage2_dry_run_by_default(self):
        text = (ROOT / "installer" / "stage2" / "cm1406-install").read_text()
        self.assertIn("DRYRUN=1", text)
        self.assertIn("INSTALLER", text)
        self.assertNotIn("flashrom", text)

    def test_no_flashrom_in_scripts(self):
        # Aucune ligne de code (hors commentaires) ne doit invoquer flashrom.
        for p in [ROOT / "scripts" / "check.sh", ROOT / "scripts" / "verify_repo.sh",
                  ROOT / "installer" / "stage2" / "cm1406-install"]:
            for line in p.read_text().splitlines():
                if "grep -RInE" in line:
                    continue  # ligne de DÉTECTION (pattern), pas d'exécution
                code = line.split("#", 1)[0]
                self.assertNotIn("flashrom", code, f"{p}: {line}")

    def test_collect_masks_identifiers(self):
        text = (ROOT / "tools" / "hardware-info" / "collect.sh").read_text()
        self.assertIn("mask()", text)
        self.assertIn("MAC", text)

    def test_plists_valid(self):
        import plistlib
        for p in sorted((ROOT / "installer" / "stage3" / "plists").glob("*.plist")):
            plistlib.load(open(p, "rb"))

    def test_required_files_exist(self):
        for rel in [
            "README.md", "AGENTS.md", "LICENSE", "scripts/check.sh", "scripts/gen_matrix.py",
            "hardware/compatibility.json", "boot/stage0/main.c", "boot/fit/mkpayload.py",
            "boot/fit/mk_fit.py", "installer/tools/make_usb.py", "installer/tools/gpt.py",
            "tools/device-tree/fdt.py", "tools/device-tree/adt.py", "tools/handoff/boot_args.py",
            "tools/handoff/macho.py", "macos/cm1406/xnu/patch_xnu_cm1406.py",
            "macos/cm1406/include/cm1406_regs.h", "macos/metal/plugin/CM1406MetalPlugin.mm",
            "firmware/MANIFEST.sha256",
        ]:
            self.assertTrue((ROOT / rel).exists(), rel)


if __name__ == "__main__":
    unittest.main()
