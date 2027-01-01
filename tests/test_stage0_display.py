"""Non-régression de la restauration d'écran du stage0.

Contexte matériel (rapport utilisateur : « ça boot mais écran noir ») :
depthcharge éteint l'écran au handoff (display_stop : backlight off,
eDP muet + rail panneau coupé, OVL désactivé). Le stage0 doit rejouer
l'inverse avant de boucler en sonde (et avant le saut XNU), en relisant
l'adresse du framebuffer coreboot dans OVL_L0_ADDR.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DISPLAY_C = ROOT / "boot" / "stage0" / "display.c"
MAIN_C = ROOT / "boot" / "stage0" / "main.c"
MAKEFILE = ROOT / "boot" / "stage0" / "Makefile"


class TestStage0DisplayRestore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = DISPLAY_C.read_text()
        cls.m = MAIN_C.read_text()
        cls.mk = MAKEFILE.read_text()

    def test_display_compiled_in(self):
        self.assertIn("display.c", self.mk)

    def test_restore_uses_depthcharge_leftovers(self):
        # FB relue dans le registre (depthcharge ne l'efface pas à l'arrêt)
        self.assertIn("OVL_L0_ADDR", self.d)
        self.assertIn("0x14002000", self.d)   # OVL0 Skywalker
        self.assertIn("0x11B70000", self.d)   # eDP TX

    def test_restore_reverses_display_stop(self):
        # rail panneau, dé-mute eDP, OVL, backlight — dans cet ordre
        i_rail = self.d.index("gpio_out(PAD_PP3300_EDP, 1)")
        i_unmute = self.d.index("*reg32(EDP_BASE, EDP_TOP_PWR) = 1")
        i_ovl = self.d.index("*reg32(OVL0_BASE, OVL_EN) = 1")
        i_bl = self.d.index("gpio_out(PAD_BL_EN, 1)")
        self.assertLess(i_rail, i_unmute)
        self.assertLess(i_unmute, i_ovl)
        self.assertLess(i_ovl, i_bl)

    def test_pad_numbers(self):
        self.assertIn("PAD_PP3300_EDP   25", self.d)
        self.assertIn("PAD_BL_EN        13", self.d)
        self.assertIn("PAD_BL_PWM       29", self.d)

    def test_called_on_hang_and_before_xnu_jump(self):
        self.assertIn("hang_after_display", self.m)
        self.assertIn("cm1406_display_restore();\n    cm1406_uart_puts(\"stage0: saut EL1",
                      self.m.replace("\\n", "\n") if "\\n" in self.m else self.m)


if __name__ == "__main__":
    unittest.main()
