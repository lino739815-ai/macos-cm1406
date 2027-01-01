"""Tests de installer/tools/detect_usb.sh : seuls les disques USB amovibles
passent ; internes (sata/nvme/mmc) et partitions exclus ; surcharge test."""
import os
import pathlib
import subprocess
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / "installer" / "tools" / "detect_usb.sh"

SAMPLE = (
    "sdb\tusb\t1\t14.5G\tdisk\n"
    "sda\tsata\t0\t232.9G\tdisk\n"
    "nvme0n1\tnvme\t0\t476.9G\tdisk\n"
    "mmcblk0\tmmc\t0\t29.1G\tdisk\n"
    "sdc\tusb\t0\t7.5G\tdisk\n"
    "sdb1\tusb\t1\t14.5G\tpart\n"
)


def run(env_extra):
    env = dict(os.environ)
    env.pop("CM1406_USB_DEV", None)
    env.pop("CM1406_LSBLK_OUTPUT", None)
    env.update(env_extra)
    r = subprocess.run(["sh", str(SCRIPT)], capture_output=True, text=True,
                       env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    return [l for l in r.stdout.splitlines() if l.strip()]


class DetectUsbTests(unittest.TestCase):
    def test_single_usb_disk(self):
        self.assertEqual(run({"CM1406_LSBLK_OUTPUT": SAMPLE}), ["/dev/sdb 14.5G"])

    def test_multiple_usb_disks(self):
        out = SAMPLE + "sdd\tusb\t1\t31.2G\tdisk\n"
        self.assertEqual(run({"CM1406_LSBLK_OUTPUT": out}),
                         ["/dev/sdb 14.5G", "/dev/sdd 31.2G"])

    def test_no_usb(self):
        out = "sda\tsata\t0\t232.9G\tdisk\nnvme0n1\tnvme\t0\t476.9G\tdisk\n"
        self.assertEqual(run({"CM1406_LSBLK_OUTPUT": out}), [])

    def test_empty_output(self):
        self.assertEqual(run({"CM1406_LSBLK_OUTPUT": ""}), [])

    def test_override_dev_wins(self):
        self.assertEqual(
            run({"CM1406_LSBLK_OUTPUT": SAMPLE, "CM1406_USB_DEV": "/dev/sdz"}),
            ["/dev/sdz"])


if __name__ == "__main__":
    unittest.main()
