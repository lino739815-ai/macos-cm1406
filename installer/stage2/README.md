# installer/stage2 — installation sur l'appareil

`cm1406-install` construit l'image USB GPT (KERN-A + CM1406DATA) et l'écrit
sur la clé externe choisie. Dry-run par défaut, confirmation `INSTALLER`,
refus explicite de toute cible interne (`mmcblk*`, `nvme*`, `/dev/sda`).

Contrairement au projet N1X (Stage 2 = Linux KVM + QEMU vmapple +
idevicerestore sur le disque interne), ici il n'y a **ni UEFI ni disque
cible** : le Stage 2 prépare une clé USB bootable par depthcharge
(`Ctrl+U`), et le disque interne eMMC n'est jamais touché.
