import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools" / "device-tree"))
sys.path.insert(0, str(ROOT / "boot" / "fit"))
sys.path.insert(0, str(ROOT / "installer" / "tools"))
from fdt import parse_dtb  # noqa: E402
from gpt import DATA_TYPE_GUID, KERN_TYPE_GUID, build_gpt_image, parse_gpt  # noqa: E402
from mk_fit import make_fit  # noqa: E402
from make_usb import build as build_usb  # noqa: E402


class TestFIT(unittest.TestCase):
    def test_fit_structure(self):
        kernel = b"\x41\x52\x4d\x64" + b"\x00" * 1000
        root = parse_dtb(make_fit(kernel, b"\x00" * 200))
        images = root.find_path("/images")
        self.assertIsNotNone(images)
        kern = images.child("kernel@1")
        self.assertIsNotNone(kern)
        self.assertEqual(kern.props["data"], kernel)
        self.assertEqual(kern.prop_str("type"), "kernel")
        h = kern.child("hash@1")
        self.assertEqual(h.props["value"], hashlib.sha256(kernel).digest())
        conf = root.find_path("/configurations/conf@1")
        self.assertEqual(conf.prop_str("kernel"), "kernel@1")
        self.assertEqual(conf.prop_str("fdt"), "fdt@1")

    def test_fit_without_dtb(self):
        # depthcharge fit_load() exige une image fdt + un choix de config :
        # sans DTB réel, un squelette google,tarkin est embarqué.
        root = parse_dtb(make_fit(b"K" * 64))
        self.assertIsNotNone(root.find_path("/images/kernel@1"))
        fdt_node = root.find_path("/images/fdt@1")
        self.assertIsNotNone(fdt_node)
        dtb_root = parse_dtb(fdt_node.props["data"])
        self.assertIn("google,tarkin", dtb_root.props["compatible"].decode())
        conf = root.find_path("/configurations/conf@1")
        self.assertEqual(conf.prop_str("fdt"), "fdt@1")
        self.assertIn("google,tarkin", conf.props["compatible"].decode())


class TestGPT(unittest.TestCase):
    def test_roundtrip(self):
        img = build_gpt_image(1 << 18, [(KERN_TYPE_GUID, "KERN-A", 8192, 131072), (DATA_TYPE_GUID, "CM1406DATA", 139264, 50000)])
        parts = parse_gpt(img)
        self.assertEqual([p["name"] for p in parts], ["KERN-A", "CM1406DATA"])
        self.assertEqual(parts[0]["type"], str(KERN_TYPE_GUID))
        self.assertEqual(parts[0]["first"], 8192)
        self.assertEqual(parts[0]["last"], 8192 + 131072 - 1)

    def test_too_small_rejected(self):
        with self.assertRaises(ValueError):
            build_gpt_image(100, [(KERN_TYPE_GUID, "KERN-A", 8192, 1000)])


class TestMakeUsb(unittest.TestCase):
    def test_build_and_relocate(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            fit_data = make_fit(b"P" * 8192)
            fit_path = td / "p.fit"; fit_path.write_bytes(fit_data)
            data_path = td / "system.tar.gz"; data_path.write_bytes(b"DATA" * 1000)
            info = build_usb(str(fit_path), str(td / "usb.img"), str(data_path), size_mib=256)
            img = (td / "usb.img").read_bytes()
            self.assertEqual(info["sha256"], hashlib.sha256(img).hexdigest())
            parts = parse_gpt(img)
            kern = next(p for p in parts if p["name"] == "KERN-A")
            got = img[kern["first"] * 512 : kern["first"] * 512 + len(fit_data)]
            self.assertEqual(got, fit_data)
            data_part = next(p for p in parts if p["name"] == "CM1406DATA")
            got_data = img[data_part["first"] * 512 : data_part["first"] * 512 + 4000]
            self.assertEqual(got_data, b"DATA" * 1000)


if __name__ == "__main__":
    unittest.main()
