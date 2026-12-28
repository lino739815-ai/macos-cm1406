# FEASIBILITY — macOS natif sur MediaTek MT8189 (ASUS CM1406 / `google,tarkin`)

> **Statut du document** : `RESEARCH` — analyse terminée le 2026-12-28.
> **Nature** : rapport de faisabilité. **Aucun démarrage de macOS n'a été réalisé ni observé** sur cette
> plateforme par ce projet ni, à notre connaissance, par quiconque publiquement.

Étiquettes utilisées : `[DÉMONTRÉ]` (source ou essai reproductible) · `[EXPÉRIMENTAL]` (code/essai
partiel) · `[THÉORIQUE]` (raisonnement) · `[INCONNU]` (à mesurer).

---

## 1. Objet

Déterminer si le noyau ARM64 de macOS (XNU) peut s'exécuter **nativement** sur un SoC MediaTek
MT8189 (Kompanio 540, 2× Cortex-A78 + 6× Cortex-A55, ARMv8.2-A), dans le contexte firmware d'un
Chromebook (coreboot → TF-A BL31 → depthcharge, **sans UEFI**), et — si oui — à quel coût.

Le périmètre exclut délibérément : l'émulation x86, une « distribution Linux habillée en macOS »,
et toute modification du firmware ou du stockage interne de la machine.

## 2. Verdict

**Le démarrage natif de XNU sur MT8189 n'est pas démontré et reste incertain ; l'obtention d'un
bureau macOS fonctionnel est, elle, bloquée par l'absence de tout pilote Metal pour GPU Mali.**

Le projet distingue donc trois questions, souvent confondues :

| Question | Réponse | Preuve |
|---|---|---|
| (a) Le noyau ARM64 d'Apple peut-il démarrer sur un CPU ARMv8.2 non-Apple ? | **Oui, sur au moins une plateforme** : Pectin le fait sur Cortex-A76 (BCM2712) | `[DÉMONTRÉ]` Pectin `docs/status.md` (3 cartes, macOS 27.2.1) |
| (b) Peut-il démarrer sur MT8189 avec son firmware d'origine ? | **Non démontré.** Aucune mesure publique. Dépend de 4 inconnues mesurables (§9) | `[INCONNU]` |
| (c) Un bureau macOS accéléré peut-il fonctionner sur Mali-G57 ? | **Non, en l'état** : aucun backend Metal pour Mali n'existe, et le compositeur de macOS ARM64 passe par Metal | `[DÉMONTRÉ]` par absence : voir `docs/GRAPHICS.md` |

Conséquence opérationnelle : **le projet est autorisé à développer jusqu'au jalon « XNU en console
série », et aucun développement ne doit supposer un bureau fonctionnel.**

## 3. Ce que XNU ARM64 exige réellement

Ces exigences sont déduites du code de Pectin (qui les satisfait sur Pi 5) et de l'arbre XNU open
source. Elles constituent la liste de courses d'un portage.

| Exigence | Détail | Source |
|---|---|---|
| Pages de 16 KiB | `ARM_PGSHIFT 14` sous `__ARM_16K_PG__` ; Pectin fixe `kHostPageSize = 16384` | `[DÉMONTRÉ]` xnu `osfmk/arm64/proc_reg.h`, Pectin `kernel/runtime/darwin_abi.hpp` |
| Contrat d'entrée type iBoot | `boot_args` versionnés (26B131), mémoire « managée » décrite, framebuffer, `random-seed` | `[DÉMONTRÉ]` Pectin `kernel/image.py`, `kernel/pack.py` |
| Device Tree format Apple | `/device-tree/...`, `arm-io/*`, `/chosen` (`dram-size`, `nvram-*`, `boot-args`) | `[DÉMONTRÉ]` Pectin `platform/device-tree/appledt.py` |
| Trust cache + AMFI | les exécutables doivent être évalués par AMFI ; Pectin conserve l'application des signatures | `[DÉMONTRÉ]` Pectin `docs/runtime.md` |
| Contrôleur d'interruptions | l'arbre ouvert de XNU ne fournit qu'un pilote **AIC** ; Pectin constate que XNU prend les IRQ d'un **GIC-400** sans relais et route les SPI depuis EL2 | `[DÉMONTRÉ]` xnu `pexpert/pexpert/arm64/AIC.h`, Pectin `docs/runtime.md`, `kernel/shim/el2.c` |
| Jeu d'instructions Apple | FlagM (v8.4/8.5), FCMA/FHM, LSE2, PAC, comportement FP « x86 » utilisé par Rosetta | `[DÉMONTRÉ]` Pectin `kernel/translation/*.h` |
| Keystore sans SEP | `IOAESAccelerator` + `AppleNVMeEAN` + UID0 dérivé (pas de Secure Enclave) | `[DÉMONTRÉ]` Pectin `docs/keystore.md` |
| Pas de kext externe | une fois AMFI actif, Pectin n'a **aucun** chargement de kext : les pilotes sont injectés dans le kernelcache | `[DÉMONTRÉ]` Pectin `docs/runtime.md` §Add-on drivers |

Point crucial : **XNU ARM64 n'est pas un noyau « ARM64 générique »**. C'est le noyau d'une
plateforme Apple (ou de sa machine virtuelle), et il attend que le porteur lui fournisse tout
l'environnement ci-dessus. Sur Pi 5, ce porteur est écrit par Pectin (~10 k lignes de `kernel/`).

## 4. MT8189 face à Apple Silicon

| Sujet | Apple Silicon (M1 et suivants) | MT8189 (A78/A55) | Écart pratique |
|---|---|---|---|
| Base ISA | ARMv8.5+ | **ARMv8.2-A** | FlagM/FCMA/FHM/LSE2 absents → émulation ou patch (Pectin le fait sur A76) |
| PAC (arm64e) | oui, natif | **`[INCONNU]`** (option v8.3 sur A78/A55 selon révision) | à lire dans `ID_AA64ISAR1_EL1` ; si absent, patch des sites PAC |
| Contrôleur d'IRQ | AIC (propriétaire) | **GICv3** + `sysirq` | code de routage à écrire ; l'arbre XNU ouvert ne fournit pas de GICv3 |
| Timers | compteur propriétaire + AIC timebase | ARM generic timer (CNTPCT/CNTVCT) | Pectin utilise déjà le generic timer : favorable |
| IOMMU / DMA | DART, contraintes documentées par la pratique | SMI/M4U MediaTek, granularité 4 K | **risque majeur** avec des pages de 16 K |
| Description matérielle | DT Apple | DT ChromeOS (`mt8189-skywalker-tarkin.dts`) | conversion à écrire |
| GPU + pilote Metal | AGX + pilote Apple | Mali-G57 + **aucun** pilote Metal | bloquant (§10) |
| Secure Enclave | oui | **aucun** équivalent | substitutions (comme Pectin) |
| Documentation | partielle, mais écosystème massif | **aucun TRM public** ; noyau ChromeOS GPL seulement | coût de recherche très élevé |

## 5. Chaîne de démarrage du Chromebook face aux exigences de XNU

`[DÉMONTRÉ]` (documentation TF-A, plateforme `mt8189`) : `BootROM → coreboot → TF-A BL31 (EL3) →
depthcharge → noyau`. Il n'y a **pas d'UEFI**.

| Besoin de XNU | Disponible sur CM1406 | Verdict |
|---|---|---|
| Chargeur capable de charger une image ARM64 arbitraire | depthcharge, en **mode développeur** (`dev_boot_usb=1`, `dev_boot_signed_only=0`) | `[THÉORIQUE]` à valider (format FIT/vboot) |
| Niveau d'exception EL2 pour le shim | `[INCONNU]` — probable, car ChromeOS a besoin d'EL2 pour KVM (ARCVM/Crostini) | à mesurer (`CurrentEL`) |
| Device Tree fourni par le payload | **oui** : les DT de Chromebooks ne sont pas cuits dans le firmware | `[DÉMONTRÉ]` fil Linux `irqchip/gic-v3` MediaTek |
| Console de diagnostic | UART via Servo/CCD, sinon `ramoops`/`pstore` | `[DÉMONTRÉ]` pratique standard |
| Sortie vidéo de secours | **port HDMI 1.4b déclaré** sur ce modèle ; MediaTek indique que le 4K60 externe n'est **pas** supporté sur Kompanio 540 ; pendant la phase de mesure, seul le framebuffer laissé par le firmware serait utilisable (aucun pilote macOS) | `[DÉMONTRÉ]` fiche SoC + `[INCONNU]` pour le SKU |
| UEFI | **non** (aucun firmware UEFI public pour Chromebook ARM) | ⇒ tout travail basé sur UEFI est exclu |

**Conséquence** : le porteur XNU devra être un **payload depthcharge**, pas un chargeur UEFI. C'est
la seule voie compatible avec la contrainte « ne pas modifier le firmware ».

## 6. Pectin : ce qui se transpose, ce qui ne se transpose pas

Analyse détaillée composant par composant : `docs/PROJECT_COMPARISON.md`.

* **Réutilisable / adaptable** : `kernel/` (~10,5 k lignes) — shim EL1 d'émulation d'instructions
  (≈2 460 lignes), patchs par symbole, génération du DT Apple, `boot_args`, keystore logiciel,
  injection de pilotes dans le kernelcache, pont USB vers le pilote `AppleUSBXHCIPCI`.
* **Incompatible** : `drivers/` (~47,4 k lignes : BCM2712, RP1, CYW43455, V3D, HDMI Pi, NVMe Pi),
  `graphics/` (V3D/Metal, ~41 k lignes), `config/config.txt`, firmware VideoCore, modèle mémoire.
* **Non vérifié** : la transposition du pont USB suppose que le contrôleur USB de MT8189 soit
  xHCI standard — `[INCONNU]` tant que le DT n'est pas lu.

## 7. Anathema : hors sujet pour la cible, utile comme méthode

* Cible **x86_64** : chargeur UEFI `BOOTX64.EFI`, noyau **Intel** + kexts KDK, ACPI, recompilation
  arm64→x86 pour le userspace. `[DÉMONTRÉ]` `ARCHITECTURE.md`, `FAQ.md`.
* Aucune voie « Anathema ARM64 » ; l'expérience de traduction d'un noyau arm64 a été **abandonnée**.
* Apports réels : **méthode QEMU** avec modèles de périphériques, outillage APFS, idées de
  substituts (AMFI/sandbox/trust cache), organisation du chargeur et des tests Rust.

## 8. Composants manquants (état au 2026-12-28)

Aucun de ces composants n'existe aujourd'hui pour macOS sur MT8189 :

| Domaine | Manquant | Base de départ disponible |
|---|---|---|
| Boot | payload depthcharge → XNU (stage0), packaging FIT/vboot | Pectin `kernel/shim/el2.c`, `kernel/image.py` |
| IRQ | contrôleur GICv3 MediaTek pour XNU | spec GICv3 + `irq-mtk-sysirq.c` (ChromeOS) |
| Stockage | pilote eMMC `msdc` (ou USB d'abord) | `drivers/mmc/host/mtk-sd.c` ; pont USB Pectin |
| Affichage | pilote eDP + panneau 1920×1200 | `mtk_drm`, `mtk_dsi`, `mtk_dp` (ChromeOS) ; patron `drivers/display/` |
| Entrée | clavier via EC, pavé I²C-HID | `cros_ec`, `cros_ec_keyb`, `i2c-hid` |
| Réseau | Wi-Fi MT7925 + couche `io80211` | `mt7925` (Linux) ; `AnxWiFi80211` couvre MT7921/MT7922, **pas** MT7925 |
| Audio | codec + I²S + routage | `mt8189_rt5650` (arbre ChromeOS, à confirmer) |
| Énergie | DVFS/SCPSYS/LVTS | pilotes ChromeOS |
| GPU | **pilote Metal Mali** | aucun backend public |

## 9. Incompatibilités et inconnues qui décident du projet

### 9.1 Incompatibilités structurelles `[DÉMONTRÉ]`

1. **Pas de Secure Enclave** → Apple Pay, FairPlay, attestation matérielle, Find My, clés SEP :
   `NOT POSSIBLE`, définitif. Substituts logiciels uniquement (comme Pectin).
2. **Pas d'UEFI** sur la plateforme → aucun chargeur UEFI (donc aucun code Anathema) n'est
   utilisable.
3. **Pas de pilote Metal pour Mali** → pas d'accélération, et très probablement pas de compositeur.
4. **Pas de TRM MediaTek** → toute programmation de bloc passe par lecture du noyau ChromeOS.
5. **Aucun pilote d'affichage n'existe** (interne eDP comme HDMI) : au démarrage, seul le
   framebuffer laissé par le firmware est envisageable, et le diagnostic passe de toute façon
   par UART/`pstore`. Il n'y a donc pas de « démarrage headless puis ajout de l'écran » comme
   sur Pi 5 (qui disposait d'HDMI piloté par Pectin).

### 9.2 Inconnues mesurables (les quatre verrous)

| # | Verrou | Mesure qui tranche | Si échec |
|---|---|---|---|
| V1 | Niveau d'exception au handoff | `CurrentEL` lu par stage0 | sans EL2 : pas de shim EL2 → patchs EL1 uniquement (beaucoup plus dur) |
| V2 | GICv3 exploitable par XNU | version GIC + test de livraison d'IRQ sous stage0 | pas d'IRQ ⇒ pas de noyau |
| V3 | DMA compatible pages 16 KiB | capacités SMI/M4U + test de transfert | blocs inutilisables (affichage, stockage) |
| V4 | Chemin d'affichage sans Metal | comportement de WindowServer sur ARM64 sans device Metal | pas de bureau, quel que soit le reste |

## 10. Graphiques : le point de non-retour

`[DÉMONTRÉ]` par l'analyse de Pectin : faire dessiner le bureau par un GPU non-Apple a coûté
**~41 k lignes** (dont ~19 k pour le pilote Metal et ~24 k pour la chaîne de compilation de
shaders), sur un GPU **documenté** (VideoCore VII) et déjà outillé par Mesa.

Pour Mali-G57 (Valhall) : ISA non documentée (reverse engineering Panfrost/Panthor), aucun backend
Metal public, aucune chaîne AIR→ISA Mali. Une estimation honnête n'est pas « quelques mois » mais
« plusieurs années de recherche, avec une probabilité de succès faible ». Voir `docs/GRAPHICS.md`.

**Aucun développement de ce dépôt ne suppose un jour l'existence de ce pilote.**

## 11. Possibilités de recherche (ce qui reste ouvert et utile)

1. **Mesurer** la plateforme (stage0 : EL2, ID registers, carte mémoire, GIC) — 100 % réversible.
2. **Porter la couche d'émulation d'instructions** de Pectin (indépendante du SoC) et vérifier
   qu'elle suffit au kernelcache visé.
3. **Écrire le routage d'IRQ GICv3** attendu par XNU (nœuds IOService + routage SPI) : travail de
   conception vérifiable hors machine, testable sous QEMU `-M virt,gic-version=3`.
4. **Étudier le DMA MediaTek avec des pages de 16 KiB** : c'est la question la plus intéressante
   et la moins documentée.
5. **Documenter** la chaîne depthcharge/FIT pour un noyau non-Linux (utile à tout l'écosystème
   Chromebook ARM, indépendamment de macOS).

## 12. Risques

| Risque | Gravité | Mitigation |
|---|---|---|
| Brick de la machine | faible si les règles sont respectées | mode développeur + USB uniquement ; jamais d'écriture SPI/eMMC ; clé de récupération prête |
| Perte de données (passage en mode développeur) | **certaine** à l'activation | sauvegarde préalable ; documentée dans `docs/BOOT_PROCESS.md` |
| Illusion de progrès (faux « ça boote ») | élevée | statuts stricts, journaux exigés, `scripts/check.sh` |
| Effort illimité sans résultat | élevée | critères d'arrêt V1–V4 inscrits dans `docs/ROADMAP.md` |
| Violation de licence | certaine si usage réel | macOS reste interdit hors matériel Apple : recherche uniquement |
| Copie de code GPL dans un dépôt MIT | moyenne | règle AGENTS.md §1.5 : citer, ne pas copier |

## 13. Conclusion argumentée

1. **La faisabilité « CPU » est plausible** : MT8189 est de la même classe ISA que le Cortex-A76
   sur lequel Pectin fait déjà tourner XNU, et les manques (FlagM, FCMA, LSE2) sont précisément
   ceux que Pectin émule déjà.
2. **La faisabilité « plateforme » est inconnue** : GICv3, DMA 16 KiB, EL2 au handoff, acceptation
   du payload par depthcharge. Aucune de ces quatre questions n'a de réponse publique ; toutes
   sont mesurables en quelques semaines, sans risque.
3. **La faisabilité « produit » est nulle à horizon raisonnable** : sans pilote Metal Mali, il n'y
   a pas de bureau macOS ; et même avec, les performances seraient celles d'un GPU mobile de
   243 GFLOPS, sur un SoC fanless de 7 W.
4. **L'honnêteté impose donc** : construire l'instrumentation (phase 1), mesurer, puis décider.
   Tant que V1–V4 ne sont pas levés, **aucune planification au-delà de « XNU en console » n'a de
   valeur**, et le projet ne doit pas laisser croire le contraire.

## 14. Ce que le projet ne fera pas

* Il ne produira pas d'image « macOS pour CM1406 » tant que V1–V4 ne sont pas levés.
* Il ne touchera ni au firmware, ni au stockage interne.
* Il n'affirmera jamais `WORKING` sans journal reproductible.
* Il ne distribuera aucun fichier Apple.

## 15. Références

* Pectin — <https://github.com/Cosmo/pectin> : `docs/status.md`, `docs/runtime.md`,
  `docs/keystore.md`, `docs/apple-usb.md`, `docs/memory.md`, `kernel/interfaces/build.py`,
  `kernel/pack.py`, `kernel/shim/el2.c`, `kernel/translation/*`.
* Anathema — <https://github.com/summythq/anathema> : `ARCHITECTURE.md`, `FAQ.md`,
  `docs/hardware.md`, `docs/qemu-patches.md`.
* XNU — <https://github.com/apple-oss-distributions/xnu> : `osfmk/arm64/proc_reg.h`,
  `pexpert/pexpert/arm64/AIC.h`.
* TF-A, plateforme MT8189 — <https://tf-a.docs.trustedfirmware.org/en/lts-v2.14.9/plat/mt8189.html>.
* coreboot 25.09 (ajout `Google Tarkin`) — <https://www.phoronix.com/news/Coreboot-25.09-Released>.
* Fiche MT8189 / Kompanio 540 — <https://www.notebookcheck.net/MediaTek-Kompanio-540-MT8189-Processor-Benchmarks-and-Specs.1451380.0.html>.
* Licence macOS §2.J — <https://www.apple.com/legal/sla/docs/macOS27.pdf#page=5>.
* Analyse détaillée antérieure conservée dans ce dépôt : `docs/etude-portage-macos-cm1406.md`.
