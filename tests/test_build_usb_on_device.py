"""Unit tests for tools/installer/build-usb-on-device.sh.

The builder runs on the CM1406 itself (it extracts and re-signs the stock
ChromeOS kernel there), so it cannot be executed end-to-end in the sandbox.
What is tested here:

* fidelity to the proven stock-kernel method (futility --repack --flags 0
  with the devkeys, cgpt kernel partition, crossystem dev-boot flags);
* the safety gates (dry-run by default, --execute needs a typed device,
  internal eMMC refused);
* the embedded installer shell, extracted from its heredoc and driven with
  piped input (menu -> stub screen -> back -> exit via item 5).

Nothing here proves the on-device boot itself: that stays [EXPÉRIMENTAL]
until the script has been run on a real CM1406 (docs/PROTOCOLE_TEST_USB.md).
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools" / "installer" / "build-usb-on-device.sh"


def extract_heredoc(marker: str) -> str:
    src = BUILDER.read_text(encoding="utf-8")
    match = re.search(r"<<'%s'\n(.*?)\n%s$" % (marker, marker), src, re.S | re.M)
    assert match, f"heredoc {marker} not found in builder"
    return match.group(1) + "\n"


class TestBuilderStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.src = BUILDER.read_text(encoding="utf-8")

    def test_stock_kernel_repack_method(self) -> None:
        self.assertIn("--repack", self.src)
        self.assertIn("--flags 0", self.src)
        self.assertIn('DEVKEYS_DIR="/usr/share/vboot/devkeys"', self.src)
        self.assertIn("$DEVKEYS_DIR/kernel.keyblock", self.src)
        self.assertIn("kernel_data_key.vbprivk", self.src)
        self.assertIn("PARTNROFF=1", self.src)
        self.assertIn("vbutil_kernel --verify", self.src)

    def test_gpt_layout_matches_board(self) -> None:
        self.assertIn("P1_START=8192", self.src)
        self.assertIn("P1_SECTORS=131072", self.src)
        self.assertIn("P2_START=139264", self.src)
        self.assertIn('cgpt add -i 1 -t kernel -b "$P1_START" -s "$P1_SECTORS" -l KERN-A', self.src)
        self.assertIn('cgpt add -i 2 -t data -b "$P2_START" -s "$P2_SECTORS" -l INSTALLER', self.src)
        self.assertIn("-S 1 -T 1 -P 15", self.src)
        # The GPT is created on the .img regular file (the deliverable).
        self.assertIn('truncate -s "$IMAGE_BYTES" "$IMAGE_PATH"', self.src)
        self.assertIn('cgpt create "$IMAGE_PATH"', self.src)
        self.assertIn('of="$IMAGE_PATH"', self.src)

    def test_install_linux_script_and_payload(self) -> None:
        # vt2 install-linux: heredoc script, installer marker, payload snapshot
        self.assertIn("CM1406_INSTALL_LINUX_EOF", self.src)
        self.assertIn('"$ROOTFS/usr/local/bin/install-linux.sh"', self.src)
        self.assertIn('"$ROOTFS/etc/cm1406-installer"', self.src)
        self.assertIn("usr/local/share/cm1406/system.tar.gz", self.src)
        self.assertIn("sha256sum system.tar.gz", self.src)
        self.assertIn("cgpt", self.src)
        self.assertIn("mkfs.ext4", self.src)
        self.assertIn("alias install-linux=", self.src)

    def test_crossystem_flags_are_read_only(self) -> None:
        # Repo safety rule: no script may weaken verified boot automatically.
        # The builder only READS the flags (readback) and prints the manual
        # commands for the user (protocol step 0).
        self.assertIn("check_usb_boot_flags", self.src)
        self.assertIn("print_flag_instructions", self.src)
        self.assertIn("crossystem dev_boot_signed_only", self.src)  # query only
        self.assertNotIn('crossystem "$n=1"', self.src)
        self.assertNotIn("dev_boot_signed_only=0", self.src)

    def test_safety_gates_present(self) -> None:
        self.assertIn("mmcblk0", self.src)  # internal eMMC refusal
        self.assertIn("EXECUTE needs root", self.src)
        self.assertIn("confirmation mismatch", self.src)
        self.assertIn("DRY-RUN", self.src)
        # Filesystem formatting never happens in host bash: mkfs.ext4 is
        # only *copied* (by name) for the target-side installer heredoc,
        # which is stripped here and guarded in test_scripts_safety.py.
        stripped = re.sub(
            r"<<'CM1406_INSTALL_LINUX_EOF'\n.*?\nCM1406_INSTALL_LINUX_EOF$",
            "", self.src, flags=re.S | re.M)
        self.assertIsNone(re.search(
            r"(^|[;\n|&]\s*)(?:sudo\s+)?mkfs(\.ext[234])?\s", stripped))
        self.assertIn("mk_rootfs_image.py", self.src)
        self.assertIn("set -euo pipefail", self.src)
        # The deliverable is always a regular .img file, never a device path.
        self.assertIn("--image must be a regular file", self.src)
        self.assertIn("already exists (use --force", self.src)

    def test_no_stock_blob_committed(self) -> None:
        # The stock kernel binary must stay on the device: the builder only
        # reads it (dd from the internal kernel partition) and repacks it.
        self.assertIn('dd if="$KERN_PART" of="$WORK/stock.bin"', self.src)


class TestBuilderCli(unittest.TestCase):
    def run_builder(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(BUILDER), *args],
            capture_output=True, text=True, timeout=60, check=False)

    def test_dry_run_prints_plan_writes_nothing(self) -> None:
        proc = self.run_builder()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("DRY-RUN", proc.stdout)
        self.assertIn("--repack", proc.stdout)
        self.assertIn("output .img", proc.stdout)
        self.assertIn("cm1406-shell.img", proc.stdout)

    def test_image_must_be_a_regular_file(self) -> None:
        proc = self.run_builder("--execute", "--image", "/dev/null")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("regular file", proc.stderr)

    def test_image_needs_a_value(self) -> None:
        proc = self.run_builder("--execute", "--image")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--image needs a file path", proc.stderr)


class TestEmbeddedInstallerUi(unittest.TestCase):
    def test_menu_stub_and_exit(self) -> None:
        script = extract_heredoc("CM1406_INSTALLER_UI_EOF")
        # sh syntax check first
        syntax = subprocess.run(["sh", "-n", "/dev/stdin"], input=script,
                                capture_output=True, text=True, timeout=30,
                                check=False)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            ui = Path(tmp) / "installer.sh"
            ui.write_text(script, encoding="utf-8")
            proc = subprocess.run(
                ["sh", str(ui)], input="1\n\n5\n",
                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("INSTALLER CM1406", proc.stdout)
        self.assertIn("1. INSTALLER MACOS", proc.stdout)
        self.assertIn("FONCTION NON IMPLEMENTEE DANS LE SHELL J1", proc.stdout)
        self.assertIn("AUCUNE ECRITURE SUR LE DISQUE INTERNE", proc.stdout)

    def test_embedded_init_syntax(self) -> None:
        script = extract_heredoc("CM1406_INIT_EOF")
        proc = subprocess.run(["sh", "-n", "/dev/stdin"], input=script,
                              capture_output=True, text=True, timeout=30,
                              check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("installer.sh", script)
        # Interactive shells are respawned on the consoles; module loads are
        # logged (never silently swallowed) for on-device diagnosis.
        self.assertIn("spawn_shell", script)
        self.assertIn("sh -i", script)
        self.assertIn("modprobe", script)
        self.assertIn("/var/log/installer-boot.log", script)


if __name__ == "__main__":
    unittest.main()
