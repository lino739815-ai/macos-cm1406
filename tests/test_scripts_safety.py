"""Static guard rails: no script in this repository may be able to damage a machine.

These tests are cheap and blunt on purpose. They fail on patterns that would make an
accident possible (flashing the firmware, writing to an internal block device, piping
a download into a shell, weakening verified boot automatically).
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN = [
    (re.compile(r"\bflashrom\b"), "flashes SPI firmware"),
    (re.compile(r"\bdd\b[^\n]*of=/dev/"), "dd to a block device"),
    # Invocation only: copying the mkfs.ext4 binary *file* for the on-target
    # installer (install -m 755 .../mkfs.ext4, command -v mkfs.ext4) is not
    # formatting; running it as a command in host bash is.
    (re.compile(r"(^|[;\n|&]\s*)(?:sudo\s+)?mkfs(\.ext[234])?\s"),
     "invokes a filesystem formatter in host bash"),
    (re.compile(r"\bcros_install\b|\bchromeos-install\b"), "reinstalls ChromeOS"),
    (re.compile(r"\bcurl\b[^\n|]*\|\s*(ba)?sh"), "pipes a download into a shell"),
    (re.compile(r"dev_boot_signed_only\s*=\s*0"), "automatically weakens verified boot"),
    (re.compile(r"\bwp_screw\b|disable_wp|write.protect.*off"), "disables write protection"),
]


def shell_scripts() -> list[Path]:
    return sorted(p for p in ROOT.rglob("*.sh") if ".git" not in p.parts)


class ShellSafetyTests(unittest.TestCase):
    def test_scripts_exist(self) -> None:
        scripts = shell_scripts()
        self.assertTrue(scripts, "expected at least the inventory script")
        self.assertIn(ROOT / "tools" / "hardware-info" / "collect.sh", scripts)

    def test_every_script_is_strict(self) -> None:
        for script in shell_scripts():
            with self.subTest(script=str(script.relative_to(ROOT))):
                text = script.read_text(encoding="utf-8")
                self.assertIn(
                    "set -euo pipefail",
                    text,
                    "every shell script must fail fast and loudly",
                )

    def test_no_forbidden_pattern(self) -> None:
        for script in shell_scripts():
            text = script.read_text(encoding="utf-8")
            # The install-linux heredoc is a TARGET-side script (runs in the
            # booted installer shell, formats only the confirmed external
            # USB with cgpt/mkfs). It is stripped here and covered by the
            # dedicated guards in TestInstallLinuxScriptGuards below; the
            # host builder outside the heredoc is scanned in full.
            text = re.sub(
                r"<<'CM1406_INSTALL_LINUX_EOF'\n.*?\nCM1406_INSTALL_LINUX_EOF$",
                "<<'CM1406_INSTALL_LINUX_EOF'\n<target script: see guards>\n"
                "CM1406_INSTALL_LINUX_EOF",
                text, flags=re.S | re.M)
            for pattern, why in FORBIDDEN:
                with self.subTest(script=str(script.relative_to(ROOT)), pattern=pattern.pattern):
                    self.assertIsNone(
                        pattern.search(text),
                        f"{script.name} contains a forbidden pattern ({why})",
                    )


class TestInstallLinuxScriptGuards(unittest.TestCase):
    """The on-target installer (vt2) may format ONLY the confirmed
    external USB: every destructive step is gated by typed
    confirmation, board/cmdline checks and a sysfs USB check."""

    def setUp(self) -> None:
        src = (ROOT / "tools" / "installer" / "build-usb-on-device.sh").read_text(
            encoding="utf-8")
        m = re.search(r"<<'CM1406_INSTALL_LINUX_EOF'\n(.*?)\nCM1406_INSTALL_LINUX_EOF$",
                      src, re.S | re.M)
        self.assertIsNotNone(m, "install-linux heredoc missing")
        self.text = m.group(1)  # type: ignore[union-attr]

    def test_confirmation_before_destructive_steps(self) -> None:
        confirm = self.text.index("Tapez INSTALLER")
        self.assertLess(confirm, self.text.index('"$CGPT" create'))
        self.assertLess(confirm, self.text.index('"$MKFS_BIN" -F'))
        self.assertLess(confirm, self.text.index('tar xf - -C "$WORK/target"'))

    def test_preflight_checks_present(self) -> None:
        for needle in ("google,tarkin", "cm1406.installer=j1",
                       "/sys/class/block/", "*usb*", "/proc/mounts",
                       "cm1406-installer", "sha256sum -c", "gzip -t",
                       "pivot_root"):
            self.assertIn(needle, self.text)

    def test_no_literal_device_writes(self) -> None:
        for banned in ("of=/dev/", "/dev/mmcblk0", "dev_boot_signed_only=0",
                       "flashrom", "cros_install"):
            self.assertNotIn(banned, self.text)
        # formatting/writing only ever targets variable-derived devices
        self.assertIn('"/dev/$P2NAME"', self.text)
        self.assertIn('of="/dev/$P1NAME"', self.text)


class CollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = (ROOT / "tools" / "hardware-info" / "collect.sh").read_text(encoding="utf-8")

    def test_collector_masks_identifiers(self) -> None:
        self.assertIn("mask()", self.text)
        self.assertIn("<MAC>", self.text)

    def test_collector_refuses_device_output(self) -> None:
        self.assertIn("/dev/*", self.text)

    def test_collector_does_not_need_privileges(self) -> None:
        self.assertNotIn("sudo ", self.text)


class SignKernelScriptTests(unittest.TestCase):
    """The on-device signing script must stay dry-run by default and file-only."""

    def setUp(self) -> None:
        self.script = ROOT / "tools" / "installer" / "sign-kernel.sh"
        self.text = self.script.read_text(encoding="utf-8")

    def test_script_exists_and_packs_with_flags_0(self) -> None:
        self.assertTrue(self.script.is_file())
        self.assertIn("vbutil_kernel", self.text)
        self.assertIn("--pack", self.text)
        # --flags 0 : 0x1 froze the boot on this board (hardware finding).
        self.assertIn("FLAGS=0", self.text)
        self.assertIn("/dev/*", self.text)  # explicit device refusal

    def _bash(self) -> str:
        import shutil

        bash = shutil.which("bash")
        self.assertIsNotNone(bash, "bash required to test the signing script")
        return bash  # type: ignore[return-value]

    def test_dry_run_creates_nothing(self) -> None:
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            fit = Path(tmp) / "in.itb"
            fit.write_bytes(b"FAKEFIT")
            out = Path(tmp) / "out.bin"
            result = subprocess.run(
                [self._bash(), str(self.script),
                 "--fit", str(fit), "--out", str(out)],
                capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("dry-run", result.stdout)
            self.assertFalse(out.exists())

    def test_execute_without_futility_fails_clearly(self) -> None:
        import os
        import shutil
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            stubbin = Path(tmp) / "bin"
            stubbin.mkdir()
            for tool in ("mktemp", "rm", "tr", "wc"):
                src = shutil.which(tool)
                self.assertIsNotNone(src, f"{tool} needed for the PATH stub")
                (stubbin / tool).symlink_to(src)  # type: ignore[arg-type]
            fit = Path(tmp) / "in.itb"
            fit.write_bytes(b"FAKEFIT")
            out = Path(tmp) / "out.bin"
            env = dict(os.environ)
            env["PATH"] = str(stubbin)  # no futility in this PATH
            result = subprocess.run(
                [self._bash(), str(self.script),
                 "--fit", str(fit), "--out", str(out), "--execute"],
                capture_output=True, text=True, encoding="utf-8",
                env=env, timeout=60,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("futility", result.stderr)
            self.assertFalse(out.exists())

    def test_device_output_refused_even_in_dry_run(self) -> None:
        import subprocess
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            fit = Path(tmp) / "in.itb"
            fit.write_bytes(b"FAKEFIT")
            result = subprocess.run(
                [self._bash(), str(self.script),
                 "--fit", str(fit), "--out", "/dev/null"],
                capture_output=True, text=True, encoding="utf-8", timeout=60,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("/dev/null", result.stderr)


class Stage0Tests(unittest.TestCase):
    """The payload must stay minimal and must not write to storage."""

    def setUp(self) -> None:
        self.dir = ROOT / "boot" / "architecture" / "stage0"

    def test_sources_exist(self) -> None:
        for name in ("start.S", "main.c", "fdt_min.c", "fdt_min.h", "log.h", "log.c", "Makefile"):
            with self.subTest(file=name):
                self.assertTrue((self.dir / name).is_file(), f"missing {name}")

    def test_payload_has_no_block_io(self) -> None:
        for path in self.dir.glob("*.[cSh]"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=path.name):
                for needle in ("mmcblk", "flashrom", "write_lba", "xhci"):
                    self.assertNotIn(needle, text)

    def test_readme_states_it_was_never_run(self) -> None:
        text = " ".join((self.dir / "README.md").read_text(encoding="utf-8").split())
        self.assertIn("jamais exécuté", text)


if __name__ == "__main__":
    unittest.main()
