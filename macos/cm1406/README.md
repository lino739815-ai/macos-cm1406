# macos/cm1406 — pilotes SoC MT8189/Tarkin

- `soc/` : kext CM1406Soc (plateforme/GICv3, eMMC, USB, PCIe, EC/clavier,
  I2C-HID tactile/pavé, eDP+backlight, HDMI IT61620, AFE+RT5650,
  batterie SBS, Wi-Fi MT7925 côté noyau, sonde GPU Mali).
- `xnu/` : patcher du kernelcache VMAPPLE (HVC→SMC, vmaddr→phys_base) + shim EL1.
- `user/` : démons cm1406-wifid, cm1406-btfw, brightness.
- `include/` : carte des registres CM1406 (`cm1406_regs.h`, valeurs DTS)
  et ABI noyau/userspace (`cm1406_abi.h`).

Statuts : voir `hardware/compatibility.json`. Aucun pilote n'est prouvé sur
matériel tant qu'un journal de boot n'existe pas.
