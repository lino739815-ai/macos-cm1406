# Matériel — Acer Chromebook CM1406

Notes sur le matériel et les pilotes à prévoir.

## Point de départ

Le CM1406 est un **Chromebook** : il démarre via **coreboot + UEFI**.

- le **bootloader UEFI est déjà présent** (un **bootloader UEFI perso** développé
  avec l'équipe) : on le conserve et on s'en sert pour booter `cm1406-xboot` ;
- le SSD interne (et/ou l'eMMC) et les ports USB sont accessibles au UEFI.

## Processeur : MediaTek MT8189 (ARM64)

Le CM1406 est équipé d'un **MediaTek MT8189** (Kompanio 540), un SoC **ARM64**.
C'est la donnée qui définit toute l'architecture du projet : **macOS arm64**
(modèle pectin), loader ciblé `aarch64-unknown-uefi`.

Spécifications du MT8189 :

- **Architecture** : ARM 64-bit ;
- **CPU** : octa-core — 2 (ou 4) cœurs **Cortex-A78** jusqu'à 2.6 GHz +
  6 (ou 4) cœurs **Cortex-A55** jusqu'à 2.0 GHz ;
- **Process** : 6 nm (TSMC) ;
- **GPU** : **Arm Mali-G57 MP2** (2 cores), jusqu'à 1600p/60 Hz (une affiche) ;
- **RAM** : LPDDR5 (jusqu'à 6400 Mbps) / LPDDR4X ;
- **Stockage** : UFS 3.1 / eMMC 5.1 ;
- **Vidéo** : décodage hardware 4K60 (H.264, HEVC, VP9) ;
- **Wi-Fi** : non intégré (nécessite une puce séparée, ex. MediaTek Filogic).

> Le MT8189 est très proche du MT8188 (Kompanio 838) ; la famille « Skywalker »
> regroupe plus de 10 modèles de Chromebooks sur cette plateforme.

## À confirmer sur le matériel

- **stockage interne** : SSD (UFS/eMMC) ou eMMC, taille ;
- **écran** : panneau, résolution, contrôleur ;
- **entrée** : clavier, pavé tactile ;
- **réseau** : puce Wi-Fi utilisée, Ethernet ;
- **audio** : codec, sortie interne ;
- **batterie / alimentation**.

## Kexts / pilotes à prévoir

| Catégorie | Pilote à prévoir |
| --- | --- |
| ACPI / plateforme | descriptions spécifiques CM1406, device tree MT8189 |
| Graphisme | pilote d'écran intégré (panel, backlight), Mali-G57 |
| Entrée | clavier intégrée, pavé tactile |
| Stockage | SSD interne (UFS/eMMC), ports USB |
| Réseau | puce Wi-Fi, Ethernet |
| Audio | sortie interne (codec) |
| Batterie / énergie | gestion batterie, ACPI |
| Divers | Chromebook-specific (touchpad, clavier, capteurs) |

## Contraintes

- **Pas d'OpenCore** : le loader fournit le device tree et la métadonnée des
  kexts.
- **Boot UEFI conservé** : on s'appuie sur le bootloader UEFI perso déjà présent,
  pas de reflash de firmware de bas niveau.
- **arm64** : le kernel chargé est macOS arm64 (comme Pectin), pas x86_64.
- Pilotes à tester en priorité : **écran** (sans lui, pas d'affiche utilisable)
  puis **stockage** (pour installer) et **entrée**.

## Inspiré de

- Anathema : structure du loader UEFI Rust (adapté à arm64).
- Pectin : collection de kexts pour intégration matérielle sur matériel
  non-Apple **ARM** (référence directe).
