# macOS sur ASUS Chromebook CM14 (CM1406) — étude de faisabilité

**Cible** : ASUS Chromebook CM14 `CM1406`, carte `google,tarkin` (famille Skywalker), MediaTek MT8189 (Kompanio 540), ARM64, eMMC, MediaTek MT7925, GPU ARM Mali-G57 MC2, firmware Chromebook (coreboot + depthcharge).

**Projets analysés** : [Pectin](https://github.com/Cosmo/pectin) (macOS sur Raspberry Pi 5 / CM5 / 500+), [Anathema](https://github.com/summythq/anathema) et son site [anathema.summyt.net](https://anathema.summyt.net/) (macOS 27 sur PC x86_64).

**Date de l'analyse** : 28 décembre 2026. Derniers commits lus : Pectin `5d751dd`, Anathema `bcd547d`.

---

## 0. Résumé exécutif

### Verdict en une phrase

Le portage de macOS sur le CM1406 **n'est pas démontré, n'est pas démontrable à court terme, et se heurte à un mur identifié : le GPU Mali**. La technique de Pectin est, elle, partiellement transposable : ce qui se réutilise est son **cadre noyau** (injection de pilotes dans le kernelcache de la machine virtuelle Apple, patchs par symbole, shims EL1/EL2, émulation des instructions ARM absentes, génération du Device Tree Apple, substituts de keystore) — pas ses pilotes, qui sont spécifiques au BCM2712/RP1. Anathema n'apporte **rien d'exploitable au niveau du chargeur**, et son noyau est le noyau Intel : il n'existe aucune voie « Anathema ARM64 ».

### Réponses courtes aux 7 questions

| # | Question | Réponse courte |
|---|---|---|
| 1 | Adapter Pectin au MT8189 ? | **Partiellement.** Le cadre noyau (~10 k lignes, `kernel/`) est réutilisable en principe ; les ~47 k lignes de pilotes BCM2712/RP1 ne le sont pas. Aucune ligne de Pectin ne parle MediaTek aujourd'hui. |
| 2 | Réutiliser son approche de démarrage et ses patchs XNU ? | **Les patchs XNU oui** (approche par symbole, shim EL1, émulation d'instructions, DT Apple, keystore). **Le démarrage non** : il dépend du firmware VideoCore du Raspberry Pi (`config.txt`, `kernel_2712.img`, mailbox VC). |
| 3 | Adapter Anathema à ARM64 ? | **Non.** Anathema est x86_64 de bout en bout (chargeur UEFI x86_64, noyau Intel, kexts KDK Intel, ACPI, recompilateur arm64→x86). La traduction d'un noyau ARM64 a été tentée puis **abandonnée** (cf. `FAQ.md`). |
| 4 | Réutiliser son chargeur UEFI ? | **Non.** C'est un binaire `BOOTX64.EFI` (cible `x86_64-unknown-uefi`). Le CM1406 n'a **pas d'UEFI** : il démarre par coreboot → TF-A BL31 → depthcharge. |
| 5 | Quelles modifications noyau / DT / pilotes ? | Voir §9 et §10. En résumé : DT Apple dérivé du DT ChromeOS, shim EL2→EL1, nouveau contrôleur d'interruptions **GICv3** (Pectin ne code que du GIC-400/GICv2), suite de pilotes MediaTek écrite de zéro, injection dans le kernelcache à la place d'un kext Apple. |
| 6 | GPU Mali, écran, clavier, pavé, Wi-Fi, eMMC ? | Écran eDP : difficile mais borné. Clavier (EC) et pavé (I²C-HID) : difficile. Wi-Fi MT7925 : très difficile (aucun pilote macOS existant pour ce chip). eMMC : difficile mais contournable (démarrer sur USB d'abord). **GPU Mali : bloquant** — aucun pilote Metal pour Mali n'existe, et Metal est nécessaire au compositeur de macOS sur ARM64. |
| 7 | QEMU pour tester ? | **Oui pour des composants, non pour le portage.** QEMU ne fait pas tourner XNU. Il sert à tester le shim (GICv3 sous `-M virt`), les pilotes sous Linux ARM64, les modèles de périphériques (méthode Anathema), et toute l'outillage hôte. |

### Niveau de preuve utilisé dans ce document

| Marque | Signification |
|---|---|
| ✅ **Démontré** | Résultat publié par le projet, avec matériel réel ou code source consultable. |
| 🧪 **Expérimental** | Code présent, résultat partiel, ou non confirmé sur matériel réel. |
| 🔬 **Théorique** | Raisonnement d'ingénierie à partir des sources ; **jamais exécuté sur CM1406**. |
| ❌ **Non applicable / faux** | Contredit par les sources. |

> ⚠️ **Aucune affirmation de ce document ne dit que Pectin ou Anathema fonctionnent sur le CM1406.** Ils ne fonctionnent pas, et personne ne l'a tenté publiquement à ce jour.

---

## 1. Méthode, sources, et ce que je n'affirme pas

### 1.1 Ce qui a été lu

* **Pectin** : `README.md`, `docs/status.md`, `docs/runtime.md`, `docs/memory.md`, `docs/keystore.md`, `docs/apple-usb.md`, `docs/displays.md`, `ACKNOWLEDGMENTS.md`, `config/config.txt`, `kernel/interfaces/build.py`, `kernel/pack.py`, `kernel/image.py`, `kernel/shim/el2.c`, `kernel/translation/{el1.py,flagm.h,complex_float.h,unaligned.h,lanes.h,x86_float.h,gic.h,kept_sites.h}`, arborescence `drivers/` et `graphics/`.
* **Anathema** : `README.md`, `ARCHITECTURE.md`, `PROGRESS.md`, `FAQ.md`, `docs/hardware.md`, `docs/qemu-patches.md`, `tools/m27/drivers/handoff/laptop.md`, site public.
* **XNU open source** (pour les contraintes plateforme ARM64) : `osfmk/arm64/proc_reg.h`, `pexpert/pexpert/arm64/AIC.h`, arborescence `pexpert/pexpert/arm64/`.
* **Plateforme MT8189** : documentation Trusted Firmware-A (plateforme `mt8189`), annonce/nomenclature Kompanio 540, coreboot 25.09 (ajout de la carte `Google Tarkin`), fils de discussion Linux sur les quirks GICv3 des Chromebooks MediaTek.

### 1.2 Ce que je n'affirme pas

* Je **ne** prétends pas que le kernelcache ARM64 d'Apple (« vma2 ») peut démarrer sur un Cortex-A78/A55 : c'est **plausible** (Pectin le fait sur Cortex-A76) mais non démontré sur ce SoC.
* Je **ne** prétends pas connaître les adresses, versions de silicium, ou erratas du MT8189 : il n'existe pas de TRM public.
* Je **ne** prétends pas que les projets communautaires CM1406 (Arch/NixOS/postmarketOS sur `google,tarkin`) fonctionnent sur une machine physique : leurs propres README disent que le démarrage physique n'a pas été confirmé sur Tarkin. Ils sont cités comme **piste de méthode**, pas comme preuve.
* Aucun pilote, dépôt ou commande n'est inventé : tout ce qui est nommé existe dans les sources citées.

### 1.3 Cadre légal (à lire avant toute technique)

* La licence de macOS (SLA Apple, §2.J, citée par Pectin dans `docs/runtime.md`) **restreint l'usage de macOS au matériel de marque Apple**. Faire tourner macOS sur un Chromebook contrevient à cette licence, indépendamment de la faisabilité technique. Pectin et Anathema le disent tous les deux explicitement.
* Ni Pectin ni Anathema ne distribuent de code Apple : ils distribuent des outils, et l'utilisateur fournit macOS (téléchargé chez Apple) et le KDK.
* Conséquence pratique : ce document décrit une **recherche** sur le fonctionnement de la plateforme, pas un mode d'emploi de production. Aucun usage de données personnelles, de compte Apple réel ou de machine de travail.

---

## 2. Le matériel réel : ce que dit le CM1406

| Élément | Fait vérifiable | Source |
|---|---|---|
| SoC | MediaTek **MT8189** = **Kompanio 540**, 6 nm, annoncé octobre 2025 | [Notebookcheck](https://www.notebookcheck.net/MediaTek-Kompanio-540-MT8189-Processor-Benchmarks-and-Specs.1451380.0.html), annonce MediaTek |
| CPU | **2× Cortex-A78 @ 2,6 GHz + 6× Cortex-A55 @ 2,0 GHz**, ARMv8.2-A, pas de SMT | idem |
| GPU | **ARM Mali-G57 MC2** (2 cœurs, ~64 unités d'ombrage, ~243 GFLOPS FP32) | idem |
| Mémoire | LPDDR4X-4266 / LPDDR5-6400 | idem |
| Stockage | **eMMC 5.1** ou UFS 3.1 selon SKU (CM1406 : eMMC, `mmcblk0`) | idem + rapport utilisateur |
| Écran interne | **eDP 1.4b / MIPI-DSI 4 voies**, jusqu'à 1600p | idem |
| USB | 2× USB 3.2 Gen1 (dont DRD), 3× USB 2.0 ; PCIe Gen2 ×1 | idem |
| Chaîne de boot | **BootROM → coreboot → TF-A BL31 → depthcharge → noyau** | [doc TF-A plateforme mt8189](https://tf-a.docs.trustedfirmware.org/en/lts-v2.14.9/plat/mt8189.html) |
| Firmware | coreboot, carte **`Google Tarkin`** ajoutée dans coreboot 25.09 | [Phoronix](https://www.phoronix.com/news/Coreboot-25.09-Released) |
| Interruptions | MediaTek = **GICv3** + contrôleur secondaire `sysirq` (documenté pour mt8183/mt8186/mt8195 ; à confirmer sur le DT Tarkin) | DT `mt8183.dtsi`, fil Linux `mediatek,gicr-save-quirk` |
| Device Tree | **non cuit dans le firmware** : les DT de Chromebooks sont fournis avec le noyau (donc par le payload) | fil Linux irqchip/gic-v3 MediaTek |
| Linux amont | **MT8189 n'est pas dans le noyau amont** ; le DT `mt8189-skywalker-tarkin.dts` n'existe que dans l'arbre ChromeOS | rapports communautaires + absence dans `arch/arm64/boot/dts/mediatek` |

### 2.1 Trois conséquences techniques majeures (et favorables)

1. **Le Device Tree est fourni par le noyau, pas par le firmware.** Sur un Chromebook ARM, le FIT contient noyau + DTB. Un payload « macOS » peut donc **imposer son propre DT**, sans se battre avec un DT figé en SPI. C'est un point commun structurel avec Pectin, qui synthétise un DT Apple à partir d'un DT Linux.
2. **Le noyau ChromeOS (GPL) est la documentation du SoC.** Les pilotes `mtk-sd` (eMMC), `mtk_drm`/`mtk-dsi`/`mtk-dp`, `mt7925`, `cros_ec`, `i2c-hid`, `pinctrl-mt8189`, `clk-mt8189` sont dans l'arbre ChromiumOS. Sans TRM public, c'est la **seule** source registre par registre.
3. **Le handoff se fait au niveau EL2** sur les Chromebooks ARM (nécessaire à KVM pour ARCVM/Crostini). C'est exactement le niveau d'exception dont Pectin a besoin pour son shim. 🔬 À confirmer sur Tarkin en lisant `CurrentEL` depuis un payload de test (voir §12, phase 3).

### 2.2 Ce qui manque, et qui manquera toujours

* **Pas de TRM MediaTek public** pour MT8189.
* **Pas de Secure Enclave** : ni Apple Pay, ni FairPlay, ni attestation matérielle (même conclusion que Pectin).
* **Pas de firmware UEFI** pour Chromebook ARM (à ma connaissance aucun firmware UEFI public n'existe pour ces machines ; l'écosystème MrChromebox cible x86). Donc **aucune voie UEFI**.
* **Pas de pilote Metal pour Mali**, chez personne, à ce jour.

---

## 3. Anatomie de Pectin : ce qu'il fait vraiment

Pectin n'est **pas** un émulateur, ni un « Hackintosh Pi ». C'est un **portage du noyau macOS d'Apple pour machine virtuelle Apple silicon** sur BCM2712, avec réécriture complète de la couche matérielle.

### 3.1 La chaîne de démarrage (démontrée ✅)

```
Firmware VideoCore (EEPROM du Pi)
  ├─ lit config.txt :  kernel=kernel_2712.img   kernel_address=0x80000
  ├─ applique DTB Linux (bcm2712-*.dtb) + overlays, framebuffer 32 bits
  └─ saute dans l'image (format « Image » ARM64 Linux)
        │
        ▼
  Stage 1 + shim EL2 (kernel/shim/el2.c, 64 KiB @ 0x40080000)
  ├─ configure GIC-400 (GICD/GICC), timer, UART, PSCI
  ├─ construit la table de pages, le DT Apple, les boot_args
  └─ eret → XNU ARM64 à EL1 (kernelcache @ 0x43004000)
        │
        ▼
  XNU 26B131 (« vma2_arm64_e.img », noyau de la VM Apple)
  └─ + suite de pilotes pectin injectée dans le kernelcache
```

Adresses réelles tirées de `kernel/pack.py` : DT Apple `0x48200000`, `boot_args` `0x48280000`, kernelcache `0x43004000`, ramdisk `0x48400000`, shim EL2 `0x40080000`.

### 3.2 Le noyau : celui d'Apple, patché (✅ démontré)

Point capital, souvent mal compris : **Pectin ne compile pas XNU**. Il part du **kernelcache de la machine virtuelle Apple** (`vma2`, modèle `VirtualMac2,1`) et le modifie :

* `kernel/interfaces/build.py` : « Build and inject the C++20 Raspberry Pi 5 (BCM2712) hardware driver suite (`pi5_kext`) into macOS 27.2.1 `vma2_arm64_e.img` ». Les pilotes sont placés **dans l'espace du kext Xsan (`acfs`) d'Apple**, mis hors service, avec un unique `bl` détourné dans `bsd_init` (`_IOFindBSDRoot` → `pectin_find_bsd_root`).
* `kernel/patch.py` : patchs **résolus par symbole** (pas d'adresses codées en dur quand c'est évitable) ; il n'en reste que deux localisés, documentés dans `docs/keystore.md`.
* `kernel/translation/compatibility_26b131.py` : règles de compatibilité **par version de macOS**. Le portage est donc **épinglé à une build** (ici 26B131).

### 3.3 Le problème des instructions ARM « Apple » (✅ démontré, très instructif)

Le noyau et les kexts d'Apple sont compilés pour les cœurs Apple (ARMv8.5+ et spécificités non-ARM). Le Cortex-A76 du Pi 5 est ARMv8.2. Pectin doit donc **émuler ou réécrire** :

| Manque matériel | Utilisé par | Traitement dans Pectin |
|---|---|---|
| `FEAT_FlagM` / `FlagM2` (v8.4/8.5 : `CFINV`, `XAFLAG`, `AXFLAG`, `SETF8/16`, `RMIF`) | Rosetta 2, noyau | table de sites patchés + émulation (`flagm.h`, `flag_sites.h`, `kept_sites.h`, `fast_path.S`) |
| `FEAT_FCMA` / `FEAT_FHM` (nombres complexes, FMLAL) | libBLAS d'Apple | émulation entière (`complex_float.h`) |
| `FEAT_LSE2` (atomiques non alignées) | allocations non alignées | réparation par CAS 8/16 octets (`unaligned.h`) |
| Comportement FP « x86 » des cœurs Apple (partie haute conservée, NaN/zéros façon SSE) | code traduit par Rosetta 2 | `x86_float.h` + `tools/rosetta/hook.c` |
| `SHA3`/`SHA512` vectoriels | crypto | émulation entière par voies 64 bits (`lanes.h`) |
| PAC (`pacibsp`, etc.) | kernel arm64e | patch de sites (`VMM_HOOK_EXPECTED_INSN = 0xd503237f` dans `build.py`) |

> C'est la partie **la plus réutilisable** du projet pour un autre SoC ARMv8.2, et la plus sous-estimée : elle est **indépendante du SoC**.

### 3.4 Les pilotes : 47 000 lignes, toutes Broadcom/Raspberry Pi

`drivers/` = 47 427 lignes (C/C++/ASM) : NVMe, SDHCI, USB (pont vers le `AppleUSBXHCIPCI` d'Apple), HDMI/display BCM2712, V3D, CSI-2, HEVC, CYW43455 (Wi-Fi/BT Broadcom), audio HDMI, GPIO/UART/I²C/SPI RP1, RTC, ventilateur, capteurs.

Détail intéressant pour le portage : **Pectin réutilise le pilote USB d'Apple** (`AppleUSBXHCIPCI`) en lui présentant les contrôleurs xHCI de RP1 comme des périphériques PCI, avec un pont DMA et un routeur d'interruptions (`docs/apple-usb.md`). C'est un patron directement transposable au bloc USB d'un SoC non-Apple — **si** le contrôleur est bien xHCI standard (c'est le cas des MediaTek récents, à confirmer sur MT8189).

### 3.5 Les graphismes : ~41 000 lignes, spécifiques V3D

`graphics/` = 41 245 lignes, dont `metal/` (19 399), `v3d/` (7 867), `compiler/` (23 751, avec du généré). Pectin implémente :
* un **pilote Metal** (client utilisateur + nœuds IOAccelerator) pour le VideoCore VII ;
* un **compilateur de shaders** : Metal AIR → NIR → ISA V3D, en s'appuyant sur LLVM et sur des adaptations de Mesa (`acknowledgments`).

C'est **le** précédent qui rend crédible une réponse honnête sur le Mali : même avec un GPU à l'architecture **documentée** (V3D est documenté par Broadcom et outillé par Mesa), il a fallu ~40 k lignes. Le Mali-G57 (Valhall) est **reverse-engineered** (Panfrost/Panthor), pas documenté.

### 3.6 Keystore : le substitut du Secure Enclave (✅ démontré)

`docs/keystore.md` : Pectin fournit `IOAESAccelerator` (AES sur `FEAT_AES` du A76) et `AppleNVMeEAN` (partition GPT `PECTNV01`), ce qui suffit à faire tourner **sans modification** `AppleVPKeyStore` et `AppleVirtualPlatformXART`. UID0 = `SHA-256("pectin-uid-v1" || tier || identité de carte)`, avec repli sur OTP utilisateur, et **fail-closed** si l'identité est illisible.

Limites explicites : pas de GID Apple, pas de clés SEP matérielles, pas d'Apple Pay/FairPlay/attestation matérielle. C'est **exactement** le niveau de sécurité atteignable sur un Chromebook avec la même méthode (identité VPD/MAC au lieu du serial Pi).

---

## 4. Anatomie d'Anathema : ce qu'il fait vraiment

```
Firmware UEFI (x86_64)
  → anathema-xboot (Rust, cible x86_64-unknown-uefi, EFI/BOOT/BOOTX64.EFI)
  → noyau macOS 27 Intel (patché en mémoire)
  → collection de kexts du projet (xkc.bin ; zéro kext de Tahoe)
  → launchd / dyld / WindowServer / Finder
```

* **Noyau** : noyau **Intel** de macOS 27 + kexts **Intel** du KDK (`26C60`), liés par `tools/kcbuild.py` / crate `anathema-kc`. `ARCHITECTURE.md` est explicite : « 26C60 Intel kexts ».
* **Chargeur** : `anathema-xboot`, Rust, UEFI x86_64 ; il fournit **device tree (format Apple), boot args, métadonnées de kernel collection**, patche le noyau avec des **octets attendus** (`patches.rs`) et des adresses spécifiques à la build.
* **Userspace** : Apple ne livre plus que de l'arm64 pour une grande partie de macOS 27 ; Anathema **recompile** ~1 008 programmes arm64e vers x86_64 avec `m27aot` (26 516 lignes de Rust), en pontant les appels vers les bibliothèques Intel.
* **Substituts** : `AnathemaAMFI` (entitlements non vérifiés, trust cache reconstruit), Sandbox non appliqué, `AnathemaACPIPlatform` (NVRAM, ACPI), `AnathemaPS2`, `AnathemaI2CHID`, `AnathemaEC` (EC **ACPI**), Wi-Fi `AnxWiFi80211` (Intel AX2xx, MediaTek **MT7921/MT7922**, Qualcomm, Realtek RTL8852CE).
* **Sécurité** : explicitement dégradée ; « ne pas utiliser pour quoi que ce soit de privé ».
* **QEMU** : méthode sérieuse — QEMU patché (`anthem/v11.1.4`) avec **modèles de périphériques** (dont des cartes Wi-Fi émulées, AX200 puis MediaTek), pour tester les pilotes sans matériel.

**Ce qu'il faut retenir** : l'exploit d'ingénierie d'Anathema est la **recompilation arm64→x86 du userspace**. Sur une cible ARM64 native, ce problème **disparaît** (Apple fournit tout en arm64). Anathema est donc, pour notre sujet, une **mine d'idées sur les substituts et les tests QEMU**, pas une base de code.

---

## 5. Tableau de compatibilité Pectin / Anathema / ASUS CM1406

### 5.1 Vue d'ensemble

| Dimension | **Pectin** | **Anathema** | **CM1406 (MT8189)** |
|---|---|---|---|
| Architecture cible | ARM64 (AArch64) | x86_64 | ARM64 |
| Noyau utilisé | kernelcache **VM Apple** `vma2` (26B131), patché | noyau **Intel** 27.3 (26C62) + kexts KDK | aucun aujourd'hui |
| Userspace | arm64 d'Apple, natif | x86 natif + **AOT arm64→x86** | arm64 natif (avantage : rien à traduire) |
| Amorçage | firmware VideoCore → `kernel_2712.img` | **UEFI** → `BOOTX64.EFI` | coreboot → TF-A BL31 → **depthcharge** |
| Firmware requis | VideoCore + EEPROM Pi | UEFI + ACPI | coreboot/depthcharge (pas d'UEFI) |
| Contrôleur d'interruptions | GIC-400 (GICv2) codé dans le shim | APIC x86 | **GICv3** + `sysirq` |
| Pages mémoire | 16 KiB (XNU ARM64) | 4 KiB | 16 KiB côté XNU ; à valider côté IOMMU/DMA MediaTek |
| Description matérielle | DT Linux → **DT Apple** généré | ACPI + DT Apple généré | DT ChromeOS existant (arbre ChromeOS) |
| Pilotes | ~47 k lignes, BCM2712/RP1 | kexts C++ IOKit, x86_64 | **0** |
| GPU accéléré | **oui**, Metal sur V3D ✅ | partiel (NVIDIA en test), sinon logiciel | **non, aucun pilote Metal Mali** ❌ |
| Chargement de kexts | **non** (injection dans le kernelcache) | oui (collection liée + AMFI substitut) | devra être injection aussi |
| Secure Enclave | substitué (UID0 logiciel) | absent | substituable (identité VDB/board) |
| Wi-Fi | CYW43455 (Broadcom) | Intel AX2xx, MT7921/22, QCOM, RTL8852 | **MT7925 : non supporté** ❌ |
| Cartes validées | Pi 5, CM5, Pi 500+ (3) ✅ | dizaines de PC x86 (résultats inégaux) 🧪 | **aucune** |
| Licence code | MIT (+ Apple fourni par l'utilisateur) | MIT | — |
| Réutilisable pour CM1406 | cadre noyau, shims, émulation, keystore, DT | idées (substituts AMFI/sandbox), modèles QEMU, sources de pilotes | — |

### 5.2 Matrice par sous-système

| Sous-système | Pectin (Pi 5) | Anathema (x86) | CM1406 | Écart à combler |
|---|---|---|---|---|
| Amorçage | ✅ firmware VC | ✅ UEFI | ❌ rien | **payload depthcharge/FIT** |
| EL2 → EL1 | ✅ shim | n/a | 🔬 EL2 disponible ? | shim à adapter |
| Timer / horloge | ✅ ARM generic timer + RTC | ✅ TSC/HPET | 🔬 ARM generic timer | réutilisable en principe |
| Interruptions | ✅ GIC-400 | ✅ APIC/MSI | GICv3 | **réécriture** |
| Stockage racine | ✅ NVMe, SD, USB | ✅ AHCI/NVMe/USB | eMMC (msdc) | pilote neuf ; **contournement USB** |
| USB | ✅ via pilote Apple xHCI | ✅ xHCI | xHCI/DWC3 | réutilisable si xHCI standard |
| Écran | ✅ HDMI ×2 | 🧪 framebuffer/GPU partiel | eDP interne, sans EDID | pilote neuf + timing panneau |
| GPU/Metal | ✅ V3D | 🧪 NVIDIA partiel | Mali-G57 | **aucun précédent** |
| Clavier | ✅ USB | 🧪 PS/2, I²C-HID (QEMU) | **EC ChromeOS** | pilote neuf |
| Pavé tactile | ✅ USB | 🧪 I²C-HID (QEMU) | I²C-HID (à confirmer) | pilote neuf |
| Wi-Fi | ✅ CYW43455 | 🧪 Intel/MT7921/22 | MT7925 | **pilote neuf** |
| Audio | ✅ HDMI | 🧪 2 PC | RT5650 (à confirmer) | pilote neuf |
| Veille | ❌ non | ❌ non | — | hors périmètre |
| Keystore | ✅ substitut | ❌ | substitut possible | réutilisable |
| Mise à jour macOS | ❌ épinglé | ❌ désactivé | — | à assumer |

---

## 6. Analyse ARM64 vs x86_64 (et pourquoi Anathema ne « bascule » pas)

| Sujet | ARM64 (cible CM1406) | x86_64 (Anathema) |
|---|---|---|
| Noyau Apple disponible | uniquement celui des **machines virtuelles Apple** (`vma2`), orienté plateforme Apple | noyau Intel classique, proche d'un PC |
| Détection matérielle | **Device Tree** (Apple DT en production, DT Linux côté ChromeOS) | **ACPI** + tables |
| Pages | 16 KiB dans la configuration Apple/Rosetta (`ARM_PGSHIFT 14` sous `__ARM_16K_PG__` ; `kHostPageSize = 16384` dans Pectin) | 4 KiB |
| Interruptions | GIC — l'arbre open source `pexpert/pexpert/arm64/` ne livre **que** un pilote AIC et des en-têtes de puces H13..H16 ; Pectin constate que XNU prend les IRQ d'un GIC-400 sans relais, et route lui-même les SPI depuis EL2 | APIC/IOAPIC/MSI |
| Extensions CPU utilisées par Apple | FlagM, FCMA/FHM, LSE2, PAC, comportement FP « x86 » | SSE/AVX, TSC |
| Kexts | **pas de chargement dynamique** chez Pectin → injection dans le kernelcache | collection liée, AMFI substitué |
| Userspace | Apple livre tout en arm64 | Apple livre surtout arm64 → Anathema **recompile** |
| Chemin « émulation » | aucune ; natif | x86 natif (Anathema) ou Rosetta 2 (émulation x86→ARM, sens inverse) |

**Point de confusion à éviter absolument** : « Anathema fait tourner du code arm64 » est faux au sens propre — il **recompile statiquement** des programmes arm64 vers x86_64 (`m27aot`) et utilise le **noyau Intel**. Ce n'est ni de l'émulation d'exécution, ni une exécution ARM. À l'inverse, Rosetta 2 (utilisable via Pectin) traduit du **x86 → ARM** à l'exécution. Sur le CM1406, la cible naturelle est : **noyau ARM64 Apple + userspace ARM64 natif**, avec Rosetta 2 optionnel pour les vieilles apps Intel.

---

## 7. Comparaison des noyaux et des chargeurs de démarrage

| | Pectin | Anathema | Chromebook CM1406 (état natif) |
|---|---|---|---|
| Chargeur | firmware VideoCore (propriétaire, EEPROM) + shim maison | `anathema-xboot` (Rust, UEFI x86_64) | **coreboot + TF-A BL31 + depthcharge** (signés Google) |
| Vérification | aucune (firmware Pi non signé par défaut) | Secure Boot désactivé | **vboot2** (mode développeur requis) |
| Format de l'image | `Image` ARM64 Linux (`kernel_2712.img`, `kernel_address=0x80000`) | PE/COFF `.efi` | **FIT** (noyau + DTB) dans la partition KERNEL, enveloppe vboot |
| Ce que le chargeur doit fournir au noyau | DT Apple, `boot_args` 26B131, trust cache, mappings, entrée EL1 | DT Apple, boot args, métadonnées KC, patchs mémoire | (noyau Linux : DT + cmdline) |
| Niveau d'exception | shim à **EL2**, XNU à EL1 | n/a | payload BL33 à EL1 ou EL2 🔬 |
| Réutilisable pour CM1406 | le shim (code) | rien | — |

**Conclusion de la comparaison** : Pectin et le CM1406 partagent la même *forme* de problème (firmware qui saute dans une image ARM64, noyau qui attend une description matérielle fournie par le porteur), mais **pas le même firmware**. Anathema ne partage rien.

---

## 8. Réponses détaillées aux 7 questions

### Q1 — Peut-on adapter Pectin au MT8189 ?

**Partiellement, et pas par simple portage.** 🔬

Ce qui se transpose :

* la **méthode** : partir du kernelcache `vma2`, l'étendre, y injecter une suite de pilotes à la place d'un kext Apple, patcher par symbole ;
* les **10 517 lignes de `kernel/`** : génération du DT Apple (`platform/device-tree/appledt.py`), `boot_args`, trust cache, shim EL1 (`translation/el1.py`), émulation d'instructions, keystore (`keystore_identity.*`, `nvstore_ean.*`, `aes_accel.*`), identité VMM ;
* l'**outillage hôte** (`kernel/fileset.py`, `kernel/image.py`, `kernel/patch.py`).

Ce qui ne se transpose pas :

* les **47 427 lignes de `drivers/`** (BCM2712, RP1, CYW43455, V3D, HDMI, NVMe Pi) ;
* `kernel/shim/el2.c` en l'état : GICD/GICC aux adresses du BCM2712, UART PL011, PSCI Pi ;
* `config/config.txt`, les DTB Broadcom, la mailbox VideoCore ;
* tout le modèle mémoire (adresses fixes de `pack.py`).

Estimation honnête : **le cadre est réutilisable à ~10–15 %**, et les 85 % restants sont des pilotes MediaTek à écrire.

### Q2 — Peut-on réutiliser son approche de démarrage et ses modifications XNU ?

**Les modifications XNU : oui, c'est le cœur de la valeur.** **Le démarrage : non.**

Détail du « oui » :

1. patchs **résolus par symbole** plutôt que par adresse (robuste aux rebuilds) ;
2. **shim EL1** de 16 KiB logé dans le code Xsan d'Apple, accroché sur `sleh_synchronous` (ESR_EC == 0) : c'est ce qui permet d'émuler les instructions manquantes **sans** toucher au reste ;
3. **génération du DT Apple** depuis un DT source + table de correspondance des devices ;
4. **substituts de services** (AES/UID0/NVStore) pour que le keystore Apple tourne ;
5. **hook unique** dans `bsd_init` pour la recherche du volume racine (indispensable quand on démarre sur un bus non-Apple).

Détail du « non » : le contrat d'entrée (registres, `boot_args`, position de l'image, framebuffer laissé par le firmware) est celui du firmware Raspberry Pi. Sur depthcharge, c'est un autre contrat (FIT, `x0` = adresse du DT ou paramètre de `boot`), à réécrire.

### Q3 — Peut-on adapter Anathema à ARM64 ?

**Non. Anathema est, par construction, un projet x86_64.** ❌

* Le noyau visé est le noyau **Intel** (`26C60`/`26C62`) ; il n'existe pas de version ARM64 produite par ce pipeline.
* Le chargeur est un binaire **UEFI x86_64** qui construit des tables de pages x86, lit l'ACPI, gère TSC/APIC.
* Le problème central d'Anathema (userspace 27 majoritairement arm64-only → recompilation) **n'existe pas** sur une cible ARM64 : Apple fournit tout en arm64.
* La traduction d'un noyau arm64 a été **essayée puis abandonnée** : « The old experiment translated an arm64 **kernel** at runtime. Its crates remain in Git history » (`FAQ.md`).

Ce qui reste utilisable d'Anathema, au niveau **idées et sources** :

* la démarche « substituts plutôt que portage » (AMFI, sandbox, NVRAM) — mais Pectin garde AMFI actif et fait mieux ;
* `anathema-media` (lecture/écriture APFS, décryptage AEA, extraction KDK) : **outillage hôte** utile pour préparer un disque APFS depuis Linux ;
* `AnathemaPS2`, `AnathemaI2CHID`, `AnathemaEC` : sources de pilotes d'entrée (x86/ACPI, testés en QEMU seulement) — **inspiration**, pas réutilisation directe (l'EC d'un Chromebook n'est pas un EC ACPI) ;
* la **méthode QEMU** avec modèles de périphériques (dont des cartes Wi-Fi MediaTek émulées).

### Q4 — Peut-on réutiliser son chargeur UEFI pour mon Chromebook ?

**Non, pour deux raisons indépendantes.** ❌

1. `anathema-xboot` est compilé pour `x86_64-unknown-uefi` et produit `BOOTX64.EFI`. Il n'existe pas de version AArch64.
2. **Le CM1406 n'expose pas d'UEFI.** Sa chaîne est coreboot → TF-A BL31 → depthcharge. Sans firmware UEFI (inexistant publiquement pour les Chromebooks ARM), un `.efi` n'a rien pour l'exécuter. Flasher un coreboot + payload EDK2 ARM64 serait (a) hors du périmètre « ne pas modifier le firmware », (b) sans support connu pour MT8189, (c) réversible seulement avec un programmateur externe.

La bonne cible n'est donc pas un chargeur UEFI mais un **payload accepté par depthcharge** (FIT/vboot en mode développeur).

### Q5 — Quelles modifications du noyau, du Device Tree et des pilotes ?

**(a) Noyau** 🔬 — mêmes classes de travaux que Pectin, sur une autre base matérielle :

| Travail | Pourquoi | Base de départ |
|---|---|---|
| Shim EL2→EL1 + shim EL1 | XNU ARM64 attend l'état d'entrée d'iBoot | `kernel/shim/el2.c`, `kernel/translation/el1.py` |
| Gestion des interruptions **GICv3** | MT8189 = GICv3 ; Pectin ne code que GIC-400/GICv2 | à écrire (spec GICv3 publique, + `sysirq` MediaTek) |
| Timer, horloge, RTC | timebase + `rtc_nanotime` | code Pectin (ARM generic timer) |
| Patchs XNU | PS, root device, `vmm_present`, keystore, `SecureRoot` | `kernel/patch.py` (2 patchs symboliques restants) |
| Émulation d'instructions | A78/A55 = ARMv8.2 (comme A76) | `kernel/translation/*` **réutilisable** |
| Injection de pilotes | pas de kext externe | `kernel/interfaces/build.py` (modèle à adapter au format de KC + aux offsets de la build) |
| Keystore | pas de SEP | `kernel/runtime/{aes_accel,nvstore_ean,keystore_identity}.*` |
| Identité plateforme | nom/modèle/serial | `platform/PectinTypes.bundle` + propriétés DT |

**(b) Device Tree** 🔬 :

* source : `mt8189-skywalker-tarkin.dts` (arbre ChromeOS) ;
* transformation : DT Linux → **DT Apple** (`appledt.py`), en renseignant : `/chosen` (`dram-size`, `random-seed`, `nvram-*`, `boot-args`, `effective-production-status-ap`), `/device-tree/model`, les nœuds `arm-io/*`, la description des écrans, le nœud cpus, et le **détachement** des nœuds dont les adresses tombent sur du matériel MediaTek non conforme (Pectin fait exactement ça avec `iosurface-mapper`) ;
* attention : ne **jamais** réutiliser tel quel un DT Apple d'une autre machine ; Pectin construit le sien.

**(c) Pilotes** : voir §10, colonne « à réécrire ». Aucun pilote existant de Pectin ne parle à un bloc MediaTek.

### Q6 — GPU Mali, écran interne, clavier, pavé tactile, Wi-Fi, eMMC

| Bloc | Difficulté | Analyse |
|---|---|---|
| **GPU Mali-G57 MC2** | ⛔ **bloquant** | macOS ARM64 fait dessiner le desktop par WindowServer via Metal ; Pectin fournit un pilote Metal complet pour V3D (~40 k lignes, Mesa/LLVM). Pour Mali : ISA **non documentée** (reverse engineering Panfrost/Panthor), aucun backend Metal existant, et il faudrait un compilateur AIR→ISA Mali. Aucune équipe publique n'a fait ça. **Sans ce pilote, il n'y a vraisemblablement pas de desktop** (et je n'ai trouvé **aucune** preuve d'un chemin logiciel non-Metal sur macOS ARM64). |
| **Écran interne eDP** | 🔴 difficile mais borné | Pas d'EDID sur un panneau interne : il faut coder le timing depuis le DT/ChromeOS, programmer le contrôleur display MediaTek (`mtk_drm` : OVL/RDMA/DSI/eDP) et le rétroéclairage (PWM). Le **patron** de Pectin (`drivers/display/`, 11 915 lignes) est réutilisable en structure : layer desktop + plan curseur + matrices de couleur + gestion des modes. Les registres, non. |
| **Clavier** | 🔴 difficile | Sur un Chromebook, le clavier est derrière l'**EC** (Google EC), pas un simple contrôleur PS/2. Il faut un pilote de transport EC (SPI/eSPI selon le SoC, à confirmer sur Tarkin) + un pilote HID produisant des événements IOHIDFamily. Aucune base dans Pectin (clavier du Pi 500+ = USB). Anathema a un `AnathemaEC` **ACPI** : protocole différent. |
| **Pavé tactile** | 🟠 sérieux | Très probablement **I²C-HID** (Elan/Synaptics) : il faut un pilote I²C maître MediaTek + I²C-HID + HID multitouch. `AnathemaI2CHID` (x86/QEMU) est un point de départ conceptuel ; Pectin n'a rien sur I²C-HID. |
| **Wi-Fi MT7925** | 🔴 très difficile | macOS n'a **aucun** pilote 802.11 générique ; le seul pilote 802.11 macOS ouvert est `AnxWiFi80211` d'Anathema, qui couvre **MT7921/MT7922** (famille mt76) — **pas MT7925** (autre génération MAC/PHY, autre API firmware). Il faut aussi la couche `io80211` et la livraison du firmware (licence MediaTek). Contournement réaliste : Ethernet par adaptateur USB, ou clé USB Wi-Fi supportée. |
| **eMMC (msdc)** | 🟠 sérieux, **contournable** | macOS n'a pas de pilote eMMC ; Pectin a écrit SDHCI et NVMe. Un pilote `msdc` MediaTek (IOBlockStorageDevice) est très faisable en s'appuyant sur `mtk-sd` (ChromeOS). **Mais** rien ne l'exige au départ : Pectin démarre depuis USB, et le CM1406 démarre déjà depuis USB en mode développeur. **Recommandation : eMMC = phase tardive, ou jamais.** |

### Q7 — QEMU pour tester avant de toucher au Chromebook ?

**Oui, comme banc d'essai de composants ; non, comme banc d'essai du portage.** 🔬

| Utilisable | Pourquoi |
|---|---|
| `qemu-system-aarch64 -M virt,gic-version=3` | tester le **shim** : vecteurs EL2, configuration GICv3, timer, construction du DT, passage EL2→EL1 (le shim plantera à l'entrée de XNU : c'est attendu et c'est déjà informatif) |
| Linux ARM64 invité | tester la **logique** des pilotes (init de blocs, séquences de registres) sur un modèle périphérique, avant de la porter en C++ IOKit |
| Modèles de périphériques | la méthode d'Anathema (QEMU patché, cartes émulées) est transposable : on peut modéliser MT7925 ou msdc côté QEMU, et faire tourner un invité **Linux** dessus |
| Outillage hôte | construction du FIT/vboot, transformation DT, APFS, vérifications de signatures : testables sans matériel |

| Non utilisable | Pourquoi |
|---|---|
| Faire tourner XNU/macOS ARM64 dans QEMU | le kernelcache `vma2` attend la **plateforme Apple** (AIC, `AppleARMPE`, périphériques de la VM Apple, DT Apple) ; QEMU n'existe pas pour ça, et aucun projet public ne le fait. Anathema lui-même ne teste macOS qu'en x86_64. |
| Modéliser le MT8189 | aucun modèle QEMU du SoC ; les blocs MediaTek de Chromebook sont spécifiques (SMI/IOMMU, SCPSYS, mtk_drm). |
| Valider la stabilité réelle | les quirks (GICR MediaTek, timings eDP, EC) ne se voient qu'en vrai. |

---

## 9. Architecture théorique d'un portage

> 🔬 **Tout ce schéma est théorique.** Aucune de ces étapes n'a été exécutée sur un CM1406.

```
[1] Firmware Google (inchangé, jamais flashé)
    BootROM → coreboot → TF-A BL31 (EL3, PSCI) → depthcharge
    depthcharge : mode développeur, dev_boot_signed_only=0
        │  charge un FIT « noyau » depuis USB
        ▼
[2] Payload « stage0 » (à écrire, dans l'esprit de kernel/pack.py + shim/el2.c)
    • tourne à EL2 (à confirmer : CurrentEL)
    • console UART / framebuffer laissé par le firmware
    • lit son DT (fourni dans le FIT), le convertit en DT Apple
    • construit boot_args 26B131, trust cache, mappings
    • configure GICv3 (redistributeurs, PPI/SPI), timer
    • copie kernelcache patché + kext injecté en mémoire
        │  eret
        ▼
[3] XNU ARM64 (kernelcache vma2 patché)
    • patchs symboliques (root device, vmm_present, keystore, SecureRoot)
    • shim EL1 pour les instructions ARM absentes (FlagM/FCMA/LSE2/PAC)
        │
        ▼
[4] Suite de pilotes MediaTek (injectée dans le kernelcache, pas de kext externe)
    ordre de démarrage imposé par XNU :
      storage (USB/xHCI d'abord)  →  racine APFS  →  launchd
      display (eDP)               →  WindowServer
      input (EC clavier, I²C-HID) →  loginwindow
      réseau (USB-Ethernet, puis MT7925) →  iCloud/réseau
      eMMC, audio, thermique, DVFS  →  usage quotidien
        │
        ▼
[5] GPU (Mali) → pilote Metal
    ⛔ hors d'atteinte à court terme ; conditionne le desktop
```

### 9.1 Deux voies de démarrage, et laquelle choisir

| Voie | Description | Avantages | Inconvénients |
|---|---|---|---|
| **A. Payload via depthcharge (recommandée)** | USB bootable, mode développeur, `Ctrl+U` ; aucune écriture sur eMMC ni sur le firmware | réversible, zéro risque pour la machine, itération rapide | dépend de l'acceptation du FIT par depthcharge ; nécessite de re-signer (clés de dev) ou `dev_boot_signed_only=0` |
| B. Remplacement du noyau ChromeOS | réutiliser le noyau Google re-signé | c'est ce que font les projets Linux CM1406 | **inutilisable ici** : le noyau Google n'est pas XNU et n'aide en rien macOS |

La voie A est la seule compatible avec la contrainte « ne pas modifier le firmware ».

### 9.2 Modèle mémoire (à définir)

Le kernelcache Apple et le code Pectin utilisent des adresses physiques **fixes** (Pi : `KC_PA 0x43004000`, `DT_PA 0x48200000`…). Sur le CM1406, la carte mémoire réelle (réservée par coreboot, `dram-size` vu par le payload, zones eMMC/IOMMU) devra être **mesurée** avant d'être figée. C'est un travail de mise au point, pas de conception.

---

## 10. Composants réutilisables / à réécrire

### 10.1 Réutilisables (avec adaptation)

| Composant | Source | Nature de l'adaptation | Effort |
|---|---|---|---|
| Injection de kext dans le kernelcache + hook `bsd_init` | Pectin `kernel/interfaces/build.py` | offsets/symboles de la build macOS visée ; format de KC | moyen |
| Patchs noyau par symbole | `kernel/patch.py`, `translation/compatibility_26b131.py` | nouveaux symboles/versions | moyen |
| Shim EL1 (émulation d'instructions) | `kernel/translation/*` (≈2 460 lignes, logées dans une fenêtre de 16 KiB) | **quasi direct** : A78/A55 sont ARMv8.2 comme A76 | faible |
| Shim EL2 | `kernel/shim/el2.c` | remplacer GIC/UART/PSCI Pi par MediaTek | moyen |
| Générateur de DT Apple | `platform/device-tree/appledt.py` | nouveau mapping de nœuds | moyen |
| `boot_args` / image layout | `kernel/image.py`, `kernel/pack.py` | modèle mémoire CM1406 | faible |
| Keystore (AES + NVStore + UID0) | `kernel/runtime/*` | identité = VPD/MAC Chromebook | faible-moyen |
| Pont USB vers pilote Apple xHCI | `drivers/usb/apple_usb*.cpp`, `docs/apple-usb.md` | si le contrôleur MT8189 est xHCI standard | moyen |
| Patron de pilote display (layers, curseur, couleurs) | `drivers/display/*` | registres MediaTek entièrement neufs | élevé |
| Outillage APFS / médias Apple | Anathema `crates/anathema-media` | aucun (outil hôte) | faible |
| Méthode QEMU + modèles de périphériques | Anathema `docs/qemu-patches.md` | étendre aux blocs MediaTek | moyen |
| Idées AMFI/sandbox/trust cache | Anathema `ARCHITECTURE.md` | Pectin garde AMFI actif : à évaluer | — |

### 10.2 À écrire de zéro (aucune base existante)

| Bloc | Base documentaire | Difficulté |
|---|---|---|
| Contrôleur d'interruptions GICv3 + `sysirq` MediaTek | spec ARM GICv3 + `irq-mtk-sysirq.c` | 🔴 |
| Horloges / domaines d'alimentation (`SCPSYS`, `clk-mt8189`) | pilotes ChromeOS | 🔴 (arbre d'horloges énorme) |
| Pinctrl / GPIO MediaTek | `pinctrl-mt8189.c` | 🟠 |
| SMI/IOMMU (M4U) — **critique avec des pages de 16 K** | pilotes ChromeOS, faible documentation | 🔴 |
| eMMC (`mtk-sd` → `msdc`) | `drivers/mmc/host/mtk-sd.c` | 🟠 |
| Display eDP/DSI + rétroéclairage | `mtk_drm`, `mtk_dsi`, `mtk_dp` | 🔴 |
| HDMI/DP externe | idem | 🟠 (hors périmètre initial) |
| Clavier via EC | `cros_ec`, `cros_ec_keyb` | 🔴 |
| Pavé tactile I²C-HID | `i2c-mt65xx`, `i2c-hid` | 🟠 |
| Wi-Fi MT7925 + `io80211` | `mt7925` (Linux) + firmware MediaTek | 🔴 |
| Audio (codec + I2S) | `mt8189_rt5650` (arbre ChromeOS) | 🟠 |
| Thermique/DVFS (`LVTS`, `cpufreq`) | pilotes ChromeOS | 🟠 |
| **Metal sur Mali-G57** | Panfrost/Panthor (reverse) | ⛔ |

### 10.3 Ordre de construction recommandé

`stage0/shims` → `USB + racine APFS` → `loginwindow` … ⚠️ point dur : **aucun pilote d'affichage n'existe** (le port HDMI 1.4b est déclaré sur ce modèle, mais le 4K60 externe n'est pas supporté sur Kompanio 540) (MediaTek précise que le 4K60 externe **n'est pas** supporté sur Kompanio 540, et ce modèle n'expose pas de DisplayPort alternatif documenté). Donc, contrairement au Pi 5, **on ne peut pas « démarrer headless puis ajouter l'écran »** : l'écran interne est nécessaire **très tôt** pour voir quoi que ce soit, sauf console UART (Servo/CCD). Cela **augmente** la difficulté par rapport à Pectin : le diagnostic passe obligatoirement par un accès console.

---

## 11. Difficultés et obstacles, classés

### 11.1 Bloquants « durs » (peuvent condamner le projet)

| # | Obstacle | Pourquoi c'est dur | Critère d'arrêt observable |
|---|---|---|---|
| B1 | **Metal sur Mali-G57** | aucun backend Metal Mali n'existe ; ISA non documentée ; ~40 k lignes pour un GPU *documenté* chez Pectin | pas de pilote Metal fonctionnel → pas de desktop |
| B2 | **Pas de chemin d'affichage non-Metal sur ARM64** | sur x86, Anathema dessine sans accélération ; sur ARM64, Pectin décrit un WindowServer qui passe par son pilote Metal. Aucune preuve publique d'un mode purement logiciel | si WindowServer exige un device Metal → le desktop dépend de B1 |
| B3 | **GICv3 + quirks MediaTek** | l'arbre ouvert de XNU ne contient qu'un pilote AIC ; Pectin doit porter lui-même la livraison des IRQ (nœuds IOService + routage SPI en EL2) sur un GIC-400. Un GICv3 MediaTek se programme autrement (ICC_*_EL1, redistributeurs) et a des erratas firmware documentés (GICR) | panics/IRQ perdus non résolus après instrumentation |
| B4 | **DMA avec pages de 16 K** | XNU ARM64 = 16 KiB ; les blocs MediaTek (SMI/IOMMU, display, GPU) raisonnent souvent en 4 K | blocage irréductible d'un bloc essentiel (affichage, stockage) |

### 11.2 Obstacles majeurs (coût, pas impossibilité)

| # | Obstacle | Commentaire |
|---|---|---|
| M1 | Pas de TRM MT8189 | le noyau ChromeOS GPL est la seule doc ; certaines séquences ne s'y trouvent pas (firmware, sécurisé) |
| M2 | Volume de pilotes | ordre de grandeur : Pectin = 47 k lignes pour un SoC **documenté et simple** (pas d'IOMMU complexe, pas de DVFS exotique) |
| M3 | Pas de kext dynamique | tout doit être recompilé et réinjecté à chaque build macOS |
| M4 | Versions épinglées | chaque mise à jour macOS casse les patchs ; Anathema désactive les mises à jour, Pectin épingle la build |
| M5 | Entrée (EC + I²C-HID) | sans clavier ni pavé, pas de session utilisable |
| M6 | Wi-Fi | MT7925 non supporté ; contournement = USB Ethernet/Wi-Fi |
| M7 | Diagnostic | pas d'écran externe, pas de console série sans Servo/CCD → l'itération est lente |

### 11.3 Obstacles sérieux mais gérables

* Mode développeur obligatoire (efface les données, baisse la sécurité, réversible).
* Pas de veille (comme sur Pi et Anathema) : machine à éteindre.
* Pas d'Apple Pay/FairPlay/attestation (pas de SEP) : attendu et définitif.
* Pas d'App Store / de mises à jour Apple (comme Anathema/Pectin).
* Performances et thermique d'un 7 W fanless.

---

## 12. Protocole de recherche et de tests **sans modifier le firmware**

> Règle d'or : **aucune écriture sur le firmware (SPI), aucune écriture sur `mmcblk0`, aucun `crossystem` irréversible sans note écrite.** Tout passe par une clé USB et le mode développeur.

### Phase 0 — Inventaire à froid (aucune modification)

Sur ChromeOS, `Ctrl+Alt+T` → `shell` (ou VT2 `Ctrl+Alt+Recharger`) :

```sh
crossystem                       # board_id, devsw_boot, dev_boot_*, wp_status, mainfw_type
lsblk -o NAME,SIZE,ROTA,TRAN,MODEL
cat /proc/device-tree/model ; cat /proc/cpuinfo
ls /proc/device-tree | head -50
cat /sys/firmware/devicetree/base/interrupt-controller*/compatible   # GICv2 ou v3
dmesg | grep -Ei 'gic|msdc|edp|dsi|mt7925|rt5650|thermal'
ectool version 2>/dev/null            # version EC
cp /proc/config.gz /mnt/stateful_partition/... 2>/dev/null
vpd -l                                # lecture seule : serial/MAC (ne pas publier)
```

Objectif : **constituer un dossier de vérité** (version GIC, IRQ du pavé, timing du panneau, chemins EC). À sauvegarder hors de la machine, sans identifiants personnels.

### Phase 1 — Outillage hôte (hors machine)

* reconstruire les outils Pectin (`make`) sur un Mac Apple silicon pour comprendre le pipeline, sans cibler le CM1406 ;
* écrire le **constructeur de FIT** (format vboot + FIT) et le tester avec `futility`/`vboot_reference` ;
* extraire le DT Tarkin de l'arbre ChromeOS, le compiler en DTB, le comparer à celui du FIT officiel.

### Phase 2 — QEMU (`-M virt,gic-version=3`)

But : faire fonctionner **stage0** (EL2, GICv3, timer, DT, UART) et vérifier qu'il atteint son point d'entrée EL1. XNU plantera immédiatement : c'est le résultat attendu.

### Phase 3 — « Hello world » sur la machine (réversible)

Payload minimal qui, dans l'ordre :

1. lit `CurrentEL`, `MIDR_EL1`, `ID_AA64ISAR0/1_EL1`, `ID_AA64PFR0_EL1` (**présence de PAC, FlagM, LSE2** — ce sont les données qui décident de la faisabilité) ;
2. dumpe la carte mémoire (`/memory`, réservé coreboot) et la version de GIC ;
3. écrit son journal à **trois endroits** : UART Servo (si disponible), secteurs de la clé USB, et zone `ramoops` (relue ensuite par `/sys/fs/pstore` depuis ChromeOS) ;
4. redémarre proprement (`PSCI SYSTEM_RESET`).

**Aucune écriture hors de la clé USB.** Sortie : `crossystem dev_boot_usb=0` + désactivation du mode développeur → état d'origine (avec powerwash).

### Phase 4 — XNU en console (le seuil)

Kernelcache patché + shim, **sans aucun pilote** : objectif = voir les premières lignes de XNU sur UART, puis un panic contrôlé. C'est le point où l'on saura si la plateforme MT8189 peut héberger XNU.

**Critère de poursuite** : le noyau atteint `bsd_init` (ou un panic explicite non lié à GIC/timer/PAC).

### Phase 5 — Stockage par USB, puis `launchd`

Pilote xHCI (base : pont USB Apple de Pectin) + racine APFS sur clé USB. Objectif : `launchd`, puis `loginwindow` **sans écran** (accessible uniquement via console/UART).

### Phase 6 — Affichage interne

Pilote eDP minimal (mode unique, timing du DT), double buffer, curseur logiciel. Objectif : voir le logo/halte de démarrage.

### Phase 7 — Entrée

Clavier EC puis pavé I²C-HID.

### Phase 8 — Réseau, audio, thermique

Ethernet USB d'abord (rapide, réutilisable), MT7925 ensuite.

### Phase 9 — eMMC, DVFS, veille

Optionnel / tardif.

### Phase 10 — GPU (recherche fondamentale)

Aucune tâche d'ingénierie planifiable avant qu'un backend Metal→Mali existe.

### 12.1 Journal de bord et traçabilité

* une entrée par essai : build macOS, hash du kernelcache, patchs appliqués, version du payload, `CurrentEL`, ID registers, dernier message avant panic ;
* conserver le log de chaque panic (Pectin a le même besoin : `docs/uart.md`).

---

## 13. Ce qui serait accessible si ça démarrait

> Hypothèse : noyau ARM64 + pilotes CPU/USB/écran/entrée + substitut keystore, **sans** pilote GPU.

| Fonctionnalité | Pronostic | Motif |
|---|---|---|
| Boot jusqu'à `launchd` | 🔬 plausible | Pectin le fait sur A76 |
| `loginwindow` + session | 🔬 plausible **si** écran + entrée | dépend des phases 6–7 |
| Desktop (Finder/Dock) | ❌ sans GPU | WindowServer passe par Metal sur ARM64 (aucune preuve de repli logiciel) |
| Apps AppKit simples | 🔬 dépend du desktop | — |
| Rosetta 2 (apps Intel) | 🧪 possible | Pectin le fait, avec contournement du comportement FP « Apple » (`x86_float.h`, `tools/rosetta/hook.c`) |
| Terminal / SSH | ✅ probable | pas de GPU requis |
| APFS, chiffrement logiciel | ✅ probable | substitut keystore de Pectin |
| Wi-Fi | ❌ au départ | MT7925 non supporté ; USB Ethernet en secours |
| Audio | 🔬 | codec + I²S à écrire |
| Veille / réveil | ❌ | non résolu même sur Pi |
| App Store, mises à jour Apple | ❌ | pas d'attestation/SEP ; versions épinglées |
| Apple Pay, FairPlay, iCloud avancé/Find My | ❌ définitif | pas de Secure Enclave |
| AirDrop/Continuity/Sidecar | ❌ | nécessite le matériel radio Apple |
| Touch ID / Secure Boot Apple | ❌ | pas de SEP |

---

## 14. Estimation réaliste des performances

### 14.1 CPU (estimation 🔬, méthode explicite)

Référence **mesurée** : Pi 5 (4× Cortex-A76 @ 2,4 GHz, LPDDR4X), macOS 27.2.1, `SDRAM_BANKLOW=3` → **Geekbench 7 : 713 / 1 722** (`docs/memory.md`).

Extrapolation vers MT8189 (**2× A78 @ 2,6 GHz + 6× A55 @ 2,0 GHz**) :

| Métrique | Estimation | Raisonnement |
|---|---|---|
| Mono-cœur | **≈ 750–850** | A78 ≈ +7 % d'IPC sur A76, +8 % de fréquence → ≈ +15 % ; à moduler par la mémoire (LPDDR5 plus rapide que LPDDR4X du Pi) |
| Multi-cœur | **≈ 1 600–2 200** | 2 gros cœurs seulement (vs 4 sur Pi) mais 6 petits cœurs qui comptent peu en GB ; bande passante supérieure (25,6 Go/s théoriques) |
| Verdict d'usage | **niveau « petit portable de 2015 »** | suffisant pour Terminal/Finder/texte ; insuffisant pour navigateur moderne confortable |

⚠️ Ces chiffres sont des **ordres de grandeur**, pas des mesures. Ils supposent un portage qui ne sabote pas les performances (pas d'émulation d'instructions à chaque instruction, pas de pilote de stockage synchrone).

### 14.2 Stockage, mémoire, GPU

| Élément | Estimation | Commentaire |
|---|---|---|
| eMMC 5.1 | ~150–300 Mo/s séquentiel | très inférieur au NVMe de Pectin (391–590 Mo/s). Démarrer sur **USB SSD** est préférable |
| Mémoire | 4 ou 8 Go LPDDR5 | macOS 27 sur 4 Go : très contraint ; Pectin n'a validé que 4/8/16 Go, 2 Go non vérifié |
| GPU | 0 (pas de pilote) | Mali-G57 MC2 ≈ 243 GFLOPS FP32 : même avec un pilote, ce serait très en dessous d'un Apple GPU — sans commune mesure avec un Mac |
| Thermique | 7 W fanless | fréquences soutenues vraisemblablement inférieures au boost |
| Autonomie | non estimable | aucun pilote d'alimentation/DVFS au départ |

---

## 15. Effort et planning (honnête)

À supposer une personne compétente (niveau : capable de lire XNU, d'écrire un kext IOKit, et de debugger un SoC sans doc), à temps plein, avec du matériel de debug (Servo/CCD) :

| Jalon | Contenu | Durée réaliste | Probabilité de succès |
|---|---|---|---|
| J0 | Inventaire + payload « hello world » (ID regs, GIC, mémoire, journal USB) | 2–6 semaines | **élevée** |
| J1 | Stage0 EL2 → XNU en console UART | 3–9 mois | moyenne (dépend de B3/B4) |
| J2 | USB + racine APFS + `launchd` | +4–8 mois | moyenne |
| J3 | Écran interne + clavier + pavé (session visible) | +4–10 mois | moyenne-faible (EC, panneau) |
| J4 | Réseau, audio, thermique, eMMC | +4–8 mois | moyenne |
| J5 | Desktop accéléré (Metal/Mali) | **non planifiable** | **très faible** |

Comparaison : Pectin = 3 personnes + la lignée Project Malum (Cam396) + les tests de Jeff Geerling, ~99 k lignes, sur un SoC **documenté**, **sans IOMMU complexe**, **avec un port HDMI** et **un GPU documenté**. Le CM1406 est plus dur sur **tous** ces axes.

**Recommandation pragmatique** : si l'objectif est « utiliser macOS sur cette machine », la réponse est **non**. Si l'objectif est « comprendre et pousser la recherche », la séquence raisonnable est J0 → J1, avec des critères d'arrêt écrits (ID registers, GICv3, DMA 16 K, chemin d'affichage).

---

## 16. Conclusion

1. **Pectin n'est pas un « macOS ARM64 générique »** : c'est macOS-VM patché + 47 k lignes de pilotes Broadcom. Sa **méthode** est reproductible ; son **code de pilotes** ne l'est pas.
2. **Anathema n'apporte rien au démarrage ARM64** : c'est un projet x86_64 (UEFI, noyau Intel, recompilation arm64→x86), et son expérience de traduction de noyau ARM64 a été abandonnée.
3. **Le CM1406 est un candidat structurellement plus difficile qu'un Raspberry Pi 5** : pas de port vidéo externe, pas d'UEFI, EC pour le clavier, GICv3, pas de TRM, et surtout **un GPU Mali sans aucun pilote Metal possible à court terme**.
4. **Le facteur limitant n'est pas le CPU** (A78/A55 sont dans la même classe que l'A76 que Pectin fait tourner), **c'est le GPU et l'absence de chemin d'affichage non accéléré sur macOS ARM64**.
5. **Ce qui est réellement faisable à court terme** : un programme de mesure (phases 0–3) entièrement réversible, qui répond par des faits — et non par des espoirs — aux quatre questions qui décident de tout : *EL2 disponible ? GICv3 exploitable ? pages de 16 K acceptées par les blocs DMA ? WindowServer exige-t-il Metal ?*

C'est la seule position honnête : **le portage n'est pas démontré, il n'est pas interdit, et son coût dépasse largement ce qu'un projet individuel peut absorber — sauf si l'on accepte de s'arrêter avant le desktop.**

---

## 17. Sources

### Projets

* Pectin — dépôt : <https://github.com/Cosmo/pectin>
  * `README.md`, `docs/status.md` (résultats matériels Pi 5 / CM5 / 500+), `docs/runtime.md` (build, DT, licence, distribution), `docs/memory.md` (Geekbench 7, `SDRAM_BANKLOW`), `docs/keystore.md` (IOAESAccelerator, NVStoreEAN, UID0), `docs/apple-usb.md` (pont AppleUSBXHCIPCI sur RP1), `docs/displays.md`, `ACKNOWLEDGMENTS.md` (lignée Project Malum, Mesa, LLVM, TF-A).
  * Code : `config/config.txt` (`kernel=kernel_2712.img`, `kernel_address=0x80000`), `kernel/pack.py` (adresses, layout), `kernel/interfaces/build.py` (injection `pi5_kext` dans `vma2_arm64_e.img`, hook `_IOFindBSDRoot`), `kernel/shim/el2.c` (EL2, GIC-400, HVC SPI routing), `kernel/translation/{el1.py,flagm.h,complex_float.h,unaligned.h,lanes.h,x86_float.h,gic.h}`, `kernel/runtime/darwin_abi.hpp` (`kHostPageSize = 16384`).
* Anathema — dépôt : <https://github.com/summythq/anathema> · site : <https://anathema.summyt.net/>
  * `README.md`, `ARCHITECTURE.md` (chemin de boot UEFI x86_64, noyau Intel, `xkc.bin`), `FAQ.md` (abandon de la traduction du noyau arm64), `PROGRESS.md`, `docs/hardware.md` (cartes Wi-Fi, dont MT7921/MT7922 ; MT7925 évoqué via un test #397), `docs/qemu-patches.md` (modèles de périphériques, dont Wi-Fi émulées), `tools/m27/drivers/handoff/laptop.md` (`AnathemaPS2`, `AnathemaI2CHID`, `AnathemaEC`, testés en QEMU).

### Noyau et plateforme

* XNU (open source) : <https://github.com/apple-oss-distributions/xnu>
  * `osfmk/arm64/proc_reg.h` (`ARM_PGSHIFT 14` sous `__ARM_16K_PG__`), `pexpert/pexpert/arm64/AIC.h` (contrôleur Apple), en-têtes `H13..H16` (pas de pilote GIC générique dans l'arbre).
* Trusted Firmware-A, plateforme MT8189 : <https://tf-a.docs.trustedfirmware.org/en/lts-v2.14.9/plat/mt8189.html> (chaîne BootROM → coreboot → BL31 → depthcharge).
* coreboot 25.09, ajout de `Google Tarkin` : <https://www.phoronix.com/news/Coreboot-25.09-Released>
* Quirks GICv3 des Chromebooks MediaTek (`mediatek,gicr-save-quirk`) : fil `irqchip/gic-v3` sur lore.kernel.org.
* Exemple de GICv3 MediaTek + `sysirq` : `arch/arm64/boot/dts/mediatek/mt8183.dtsi`.

### Matériel

* MediaTek Kompanio 540 / MT8189 (cœurs, GPU, mémoire, eMMC/UFS, eDP, PCIe/USB) : <https://www.notebookcheck.net/MediaTek-Kompanio-540-MT8189-Processor-Benchmarks-and-Specs.1451380.0.html>
* Annonce Kompanio 540 et famille `Skywalker` (dont `Tarkin`) : Chrome Unboxed, octobre-novembre 2025.

### Contexte communautaire CM1406 (rapports non vérifiés)

* Projets de démarrage Linux depuis USB en mode développeur (`Ctrl+U`, `dev_boot_usb=1`, `dev_boot_signed_only=0`, noyau ChromeOS re-signé) : dépôts communautaires `boot-arch-linux-on-CM1406-asus`, `postmarketOS-sur-Google-Tarkin-CM1406-MT8189`, `boot-nixos-on-cm1406`. **Leurs propres README indiquent que le démarrage physique sur Tarkin n'est pas confirmé** ; ils sont cités comme méthode, pas comme preuve.

### Licence

* Contrat de licence macOS, §2.J (restriction au matériel Apple) : <https://www.apple.com/legal/sla/docs/macOS27.pdf#page=5> (référencé par Pectin, `docs/runtime.md`).
