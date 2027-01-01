# BOOT_PROCESS — de depthcharge à XNU (CM1406)

## 1. Chaîne firmware [DÉMONTRÉ]

`BootROM → coreboot → TF-A BL31 (EL3) → depthcharge → payload`.
Le ChromeOS des Chromebook ARM ne fournit **ni UEFI ni ACPI** : depthcharge
charge un noyau depuis une partition KERN d'un média (interne ou USB en
mode développeur, `Ctrl+U`), vérifie la signature vboot2 (clé développeur
en mode dev), et saute à l'entrée du payload **à EL2** avec le DTB
ChromeOS dans `x0` (`boot/stage0/start.S`).

## 2. Ce que stage0 reçoit et rend

Entrée : `x0` = FDT depthcharge (DTB Tarkin runtime, overlays appliqués),
pile absente, EL2, DAIF masqués par stage0 dès l'entrée.

Sorties (journal UART0 `0x11001000`, 115200 bauds, diviseur 13 @26 MHz) :

```
=== CM1406 stage0 (MT8189/Tarkin) ===
current_el=0x2
id_aa64pfr0_el1=0x...
id_aa64isar1_el1=0x...
feat_pac_present=...
feat_flagm_present=...
cntfrq_hz=...
dram_base=0x40000000
dram_size=...
cpu_count_fdt=8
gicd_ctr=0x...
```

Puis, selon le bundle collé après l'image (`boot/fit/mkpayload.py`) :
`bundle=ABSENT` (sonde, WFI) ou chargement des segments + descente EL1.

## 3. Le FIT — encapsulé en vblock

depthcharge/libvboot n'accepte **pas** un FIT nu dans KERN-A : il exige un
blob vboot (keyblock `CHROMEOS` + préambule signé + body = le FIT), puis
`fit_load()` exige dans le FIT une config avec images `kernel` **et** `fdt`
(choisie par `compatible` ou `default`). Enfin `boot_arm_linux` exige la
magie d'en-tête d'Image arm64 Linux sur le payload et saute à l'offset 0
(le stage0 est donc PIC, lié en base 0, `code0` branche vers `_start`).

depthcharge éteint l'écran au handoff (`display_stop` : backlight
off, eDP muet + `TOP_PWR_STATE=0`, rail panneau coupé, OVL désactivé).
Le stage0 rejoue l'inverse avant chaque boucle WFI de fin de sonde
(et avant le saut XNU) : `boot/stage0/display.c` relit l'adresse du
framebuffer coreboot dans `OVL_L0_ADDR` (0x14002000+0xF40, non
effacé par depthcharge), rallume le rail pp3300_edp (GPIO25),
réinitialise le TX eDP et ré-entraîne le lien — swing/pre-emphasis
issus du training DPCD, jamais forcés (le DTS Permux supprime
même la propriété `swing-level` forcée sur Tarkin) — (capacités DPCD,
EDID via AUX, motifs TPS + clock recovery/channel EQ, MSA/MISC/TU —
`boot/stage0/edp.c`, séquence firmware coreboot MT8189) puis dé-mute
la vidéo, écrit un motif de bandes de couleur
dans le FB, réarme OVL0, rallume le backlight (GPIO13/29).
Le journal UART0 trace chaque registre (`display_*=...`,
`edp_*=...`) : si l'écran reste noir, ce journal localise l'étape
fautive (HPD, EDID, training).
Chaîne complète construite par `scripts/build_all.sh` :
stage0 PIC (+bundle) → `mkpayload.py` (image_size corrigé) → `mk_fit.py`
(FIT kernel+fdt) → `mk_vblock.py` (vblock auto-signé dev) → KERN-A.
Tout écart de format = écran « Invalid external disk » de depthcharge.

`boot/fit/mk_fit.py` produit une FIT FDT standard :
`images/kernel@1` (payload, load/entry `0x40080000` = base DRAM `0x40000000`
+ `text_offset 0x80000` de l'en-tête Image arm64), `images/fdt@1` (DTB),
`configurations/conf@1`, hashes SHA-256 par image.
L'encapsulation vblock est automatique (`boot/fit/mk_vblock.py`, clé RSA
éphémère locale auto-signée, aucun futility requis) ; elle reste un blob
auto-signé : `crossystem dev_boot_signed_only=0 dev_boot_usb=1` est requis
(à poser à la main, jamais par nos scripts).

## 4. Descente EL1 et entrée XNU

Même convention que le N1X : `HCR_EL2 = RW | APK | API`, `VM = 0`,
`SPSR_EL2 = EL1h masqué`, `ELR_EL2 = phys_base + entry_offset`,
`x0 = boot_args`. Différence majeure : les HVC du kernelcache VMAPPLE sont
réécrits en **SMC** (0xD4000002 → 0xD4000003) vers TF-A BL31, qui sert
PSCI/GIC-timer. `macos/cm1406/xnu/el1_shim.S` documente le seam restant
(inventaire ISA réel au premier journal).

## 5. Protocole de test (phase sonde)

1. Construire : `scripts/build_all.sh` (stage0 + FIT + USB sonde).
2. Préparer la machine : mode développeur (perte de données interne —
   **sauvegarder avant**), `crossystem dev_boot_usb=1 dev_boot_signed_only=0`.
3. Brancher la clé, allumer, `Ctrl+U`.
4. Attendu (phase sonde) : le journal UART ci-dessus sur un adaptateur
   série ; à défaut de série, brancher l'écran : depthcharge laisse son
   framebuffer, stage0 ne le reprogramme pas en phase sonde.
5. Journal de référence à archiver dans une issue (serial/MAC masqués).

Ne jamais écrire sur le disque interne : la clé USB est le seul média.
Une clé de recovery ChromeOS TARKIN doit être prête avant tout essai.
