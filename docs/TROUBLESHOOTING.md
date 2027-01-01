# TROUBLESHOOTING — CM1406

**Rien à l'écran après Ctrl+U.**
Vérifier : mode développeur actif (« OS verification is OFF »),
`crossystem dev_boot_usb dev_boot_signed_only` = `1`/`0` (ou payload signé),
clé ≥ 1 Go écrite avec l'image complète (pas seulement copiée en fichiers),
partition KERN-A présente (`installer/tools/gpt.py` peut relire l'image).

**Écran noir sans journal.**
La phase sonde n'écrit que sur UART0 (`0x11001000`). Sans port série, la
seule preuve est négative : débrancher/rebrancher, essayer l'autre port
USB-C (le hub SSUSB3 route USB-C0/C1), et archiver l'écran.

**Reboot en boucle.**
Stage0 en WFI ne reboot pas : une boucle dans depthcharge/protobuf indique
un FIT refusé (signature, taille, entrées). Reconstruire avec
`scripts/build_all.sh` et comparer le SHA-256 de l'image.

**« OS verification is OFF » bloqué.**

 depthcharge n'a pas trouvé de KERN bootable : vérifier le GPT
(`python3 -c` avec `installer/tools/gpt.py:parse_gpt`), la taille du FIT
(< KERN-A) et, le cas échéant, la signature (`tools/installer/sign_payload.py`).

**Zéro octet sur la série.**
Pinctrl UART0 : GPIO31 (UTXD0) / GPIO32 (URXD0) doivent être muxés ;
stage0 n'y touche pas (depthcharge/ChromeOS les active). Vérifier le
câble/adaptateur et le mapping broche→broche du connecteur série choisi.
