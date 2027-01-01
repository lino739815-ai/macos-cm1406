# boot/stage0 — payload depthcharge CM1406

Équivalent, pour le CM1406, du `n1xboot.elf` du projet N1X — avec une différence
majeure : **pas d'UEFI**. depthcharge charge une image FIT (noyau arm64 Image)
depuis la partition KERN-A d'une clé USB, en mode développeur, puis saute à
l'entrée du payload à EL2 avec le FDT ChromeOS dans x0.

`stage0` fait, dans cet ordre :

1. console UART0 (`0x11001000`, 115200) ;
2. sonde complète de la plateforme : EL courant, `ID_AA64PFR0_EL1`,
   `ID_AA64ISAR1_EL1` (PAC/FlagM présents ?), `CNTFRQ_EL0`, mémoire et CPUs
   depuis le FDT depthcharge, `GICD_CTR` ;
3. si un bundle (kernelcache patche + ADT + boot_args, cf. `boot/fit/mkpayload.py`)
   est collé après l'image et que son SHA-256 est valide : chargement des
   segments, `HCR_EL2 = RW|APK|API, VM=0`, ERET vers EL1 à l'entrée XNU ;
4. sinon, boucle `WFI` — le journal UART est alors le livrable (phase sonde).

Statut : `DEVELOPMENT` [EXPÉRIMENTAL]. Aucun boot matériel observé à ce jour ;
voir `docs/BOOT_PROCESS.md` pour le protocole de test.

## Construire

```sh
pip install ziglang            # ou aarch64-linux-gnu-gcc système
make                           # produit stage0.bin (Image arm64)
```
