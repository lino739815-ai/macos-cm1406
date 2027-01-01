# ARCHITECTURE — macos-cm1406 (transposition du projet N1X sur MT8189)

Le projet de référence (`merckhung/macos_n1x`) fait démarrer macOS 27.0 nu
sur un ASUS ProArt P14 NVIDIA N1X via : `n1xboot.efi` (UEFI) → `n1xboot.elf`
(EL2) → XNU EL1 + AuxKC SoC + `NVMetal.bundle` + installeur 3 étapes.
Ce dépôt transpose **la même architecture** sur le CM1406, avec les
différences imposées par la plateforme :

## 1. Chaîne de démarrage (pas d'UEFI)

```text
coreboot -> TF-A BL31 (EL3) -> depthcharge (vboot2/FIT, mode développeur)
  └─> clé USB, partition KERN-A : FIT
        kernel@1 = stage0 Image arm64 (+ bundle optionnel)
        fdt@1    = DTB ChromeOS Tarkin (sonde)
        stage0 (boot/stage0) :
          UART0 0x11001000, sonde (EL2, ID regs, CNTFRQ, GICD_CTR, /memory)
          └─> si bundle valide (SHA-256) : segments -> HCR_EL2(RW|APK|API,VM=0)
                -> ERET EL1 -> XNU VMAPPLE patche (HVC->SMC vers BL31)
                      ├─ CM1406Soc.kext (AuxKC) : Platform/GICv3, eMMC, USB, PCIe,
                      │   EC/clavier, tactile/pavé, eDP/backlight, HDMI, AFE/RT5650,
                      │   batterie SBS, WiFi (shm), GPU sonde
                      ├─ CM1406Framebuffer (IOMobileFramebufferLegacy linéaire)
                      ├─ CM1406Metal : BLOCKED (nil + journal, voir GRAPHICS)
                      └─ démons : cm1406-wifid, cm1406-btfw, audiod, firstboot
```

| Étape N1X | Équivalent CM1406 | Différence |
|---|---|---|
| `n1xboot.efi` + `boot.cfg` | FIT depthcharge (`boot/fit`) | pas d'UEFI : partition KERN-A signée (ou unsigned en dev) |
| `n1xboot.elf` @EL2 | `boot/stage0` (Image arm64 @0x40080000) | même rôle : sonde puis descente EL1 |
| sound_efi pré-UEFI | — (pas d'UEFI pre-boot audio) | audio 100 % dans la kext AFE/RT5650 |
| kernelcache.n1x patche | `patch_xnu_cm1406.py` (HVC→SMC…) | PSCI servi par BL31 EL3, pas d'ESR HVC |
| AuxKC `n1x-nvda.kc` | `CM1406Soc.kext` | GPU : NVDA complet → CM1406GPU **sonde seule** |
| `NVMetal.bundle` | `CM1406Metal` (stub BLOCKED) | Mali : aucun backend n'existe |
| Stage1/2/3 Windows+Linux | `installer/` (make_usb, stage2 sur l'appareil, stage3 plists) | pas de QEMU vmapple interne : USB depthcharge |

## 2. Mémoire

DRAM base `0x40000000` (DTS). Tailles 4/8 Go non mesurées : stage0 lit
`/memory` du FDT depthcharge ; le patcher réécrit les `vmaddr` des segments
sur `phys_base` et `mkpayload.py` scelle le bundle par SHA-256.
Réserves DTS connues : SCP `0x50000000` (+0x2900000, Skywalker),
AFE DMA `0x60000000` (+0x2900000). Le scanout framebuffer phase 1 est celui
laissé par depthcharge (`boot_args.Video`), pas un carveout inventé.

## 3. Organisation du dépôt

| Path | Contenu |
|---|---|
| `boot/stage0/` | payload depthcharge freestanding (ASM+C, UART, FDT, SHA-256) |
| `boot/fit/` | `mkpayload.py` (bundle), `mk_fit.py` (FIT) |
| `macos/cm1406/soc/` | pilotes SoC MT8189 (kext CM1406Soc) |
| `macos/cm1406/xnu/` | patcher kernelcache + shim EL1 |
| `macos/cm1406/user/` | démons (wifid, btfw, brightness) |
| `macos/graphics/` | framebuffer linéaire (seul chemin d'image sans Metal) |
| `macos/metal/` | plugin Metal : stub honnête BLOCKED |
| `installer/` | stage1 hôte (GPT USB), stage2 sur l'appareil, stage3 (plists/firstboot) |
| `tools/` | DTB/ADT, boot_args, Mach-O, inventaire |
| `hardware/` | `compatibility.json` (source de la matrice) |
| `firmware/` | MT7925 redistribuable épinglé SHA-256 ; externe documenté |
| `patches/` | application des correctifs XNU |
| `scripts/` | build, amont, vérification |

## 4. Ce que l'architecture NE prétend pas

- **Pas de bureau accéléré** : sans Metal Mali, WindowServer ARM64 n'a pas
  de device graphique ; le framebuffer linéaire est le seul candidat, et
  son comportement sur la build cible est `[INCONNU]` (verrou V4).
- **Pas d'écriture eMMC/firmware** : l'installation cible la clé USB.
- **Secure Enclave absent** : substituts logiciels uniquement.
