"""Non-régression de la restauration d'écran du stage0.

Contexte matériel (rapport utilisateur : « ça boot mais écran noir ») :
depthcharge éteint l'écran au handoff (display_stop : backlight off,
eDP en panne d'alimentation + muet, rail panneau coupé, OVL désactivé).
Le stage0 doit restaurer la chaîne avant de boucler en sonde (et avant
le saut XNU) : FB coreboot via OVL_L0_ADDR, rail, réinit TX eDP +
link training (le simple dé-mute est resté noir sur matériel), OVL,
backlight.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DISPLAY_C = ROOT / "boot" / "stage0" / "display.c"
EDP_C = ROOT / "boot" / "stage0" / "edp.c"
MAIN_C = ROOT / "boot" / "stage0" / "main.c"
MAKEFILE = ROOT / "boot" / "stage0" / "Makefile"


class TestStage0DisplayRestore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = DISPLAY_C.read_text()
        cls.e = EDP_C.read_text()
        cls.m = MAIN_C.read_text()
        cls.mk = MAKEFILE.read_text()

    def test_display_compiled_in(self):
        self.assertIn("display.c", self.mk)
        self.assertIn("edp.c", self.mk)

    def test_restore_uses_depthcharge_leftovers(self):
        # FB relue dans le registre (depthcharge ne l'efface pas à l'arrêt)
        self.assertIn("OVL_L0_ADDR", self.d)
        self.assertIn("0x14002000", self.d)   # OVL0 Skywalker
        self.assertIn("0x11B70000", self.e)   # eDP TX (dans edp.c)

    def test_restore_reverses_display_stop(self):
        # rail panneau, réinit+training eDP, OVL, dé-mute, backlight
        # (recherche dans le corps de la fonction : le helper de
        # clignotement, avant, utilise les mêmes GPIOs)
        body = self.d[self.d.index("int cm1406_display_restore(void) {"):]
        i_rail = body.index("gpio_out(PAD_PP3300_EDP, 1)")
        i_train = body.index("cm1406_edp_init_and_train(w, h)")
        i_ovl = body.index("*reg32(OVL0_BASE, OVL_EN) = 1")
        i_unmute = body.index("cm1406_edp_enable();")
        i_bl = body.index("gpio_out(PAD_BL_EN, 1)")
        self.assertLess(i_rail, i_train)
        self.assertLess(i_train, i_ovl)
        self.assertLess(i_ovl, i_unmute)
        self.assertLess(i_unmute, i_bl)

    def test_edp_retrain_present(self):
        # La coupure depthcharge perd l'état du lien : il faut ré-entraîner
        # (le simple dé-mute de la PR #41 est resté noir sur matériel).
        self.assertIn("tx_mask(TX_TOP_PWR, 0x3u, 0x3u)", self.e)   # les deux bits
        self.assertIn("DPCD_ADJUST_REQ", self.e)                    # boucle CR/EQ AUX
        self.assertIn("DPCD_TRAIN_PAT", self.e)                     # motifs TPS
        self.assertIn("aux_read(AUX_NATIVE_RD", self.e)
        self.assertIn("edp_hpd_high", self.e)                       # attente HPD loguée
        self.assertIn("waited < 2000", self.e)                  # HPD : marge panneau lent
        self.assertIn("(pre << 5), 0x66u", self.e)              # masque swing|preemph complet
        self.assertNotIn(", 0x46u)", self.e)                      # bug PR42 : bit5 perdu
        self.assertIn("backlight_blink_code", self.d)             # diagnostic sans série
        self.assertIn("display_edp_ret2", self.d)                 # retry cycle rail
        self.assertIn("0x11B70000", self.e)                         # base TX eDP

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
