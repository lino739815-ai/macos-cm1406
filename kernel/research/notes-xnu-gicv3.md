# Note — de GIC-400 (Pectin) à GICv3 (MediaTek), côté XNU

**Statut : `RESEARCH`.** Note d'ingénierie ; aucun code exécuté, aucune mesure sur Tarkin.

## 1. Ce que fait Pectin, factuellement

* `kernel/translation/gic.h` code un **GIC-400 (GICv2)** : registres GICD/GICC en MMIO,
  `Targets`/`Priority` par ligne, `Acknowledge`/`Complete` via `GICC` ;
* `kernel/shim/el2.c` : `GICD_BASE 0x107fff9000`, `GICC_BASE 0x107fffa000` (BCM2712) ;
  les SPI sont routées à la demande par un HVC dédié (`PECTIN_HVC_SPI_ROUTE`), et
  `docs/runtime.md` précise que les IRQ arrivent **directement à EL1** ;
* les pilotes enregistrent leurs interruptions par
  `kpi_IOService_registerInterrupt(nub, vector, owner, handler, arg)` sur des nœuds
  IOService que le kext crée lui-même.

Conclusion : **Pectin ne s'appuie pas sur un pilote GIC fourni par XNU** ; il fournit
lui-même le service d'interruption et la configuration du contrôleur.

## 2. Ce que contient l'arbre open source de XNU

* `pexpert/pexpert/arm64/AIC.h` : accès MMIO à l'**Apple Interrupt Controller** ;
* des en-têtes de puces `H13..H16` ;
* **pas de pilote GIC générique** dans cet arbre.

Cela ne prouve pas ce que contient le kernelcache `vma2` (fermé), mais cela fixe la forme
du contrat : un porteur non-Apple doit **fournir** le service d'interruption.

## 3. Différences GICv2 → GICv3 qui comptent ici

| Sujet | GIC-400 (v2) | GICv3 |
|---|---|---|
| Acquittement | `GICC_IAR` / `GICC_EOIR` (MMIO) | `ICC_IAR1_EL1` / `ICC_EOIR1_EL1` (registres système) |
| Redistributeurs | absents | un `GICR` par cœur, à initialiser (wake, `SGI_base`) |
| Affinité des SPI | masque 8 bits (`ITARGETSR`) | `GICD_IROUTER` 64 bits (affinité MPIDR) |
| Interruptions privées | banque CPU | PPI par redistributeur |
| Priorités | 8 bits, `GICC_BPR` | idem via `ICC_BPR1_EL1`, `ICC_PMR_EL1` |
| Groupes | `GICD_IGROUPR` | groupes 0/1 sécurisé/non sécurisé + `ICC_IGRPEN1_EL1` |
| Errata MediaTek | — | quirk `mediatek,gicr-save-quirk` : le firmware ne sauve/restaure pas certains GICR ⇒ pas de pseudo-NMI |

Conséquence : le code de `gic.h` **n'est pas transposable**. La structure (initialiser,
router une SPI vers un cœur, acquitter, EOI) l'est.

## 4. Questions à trancher (mesurables, sans matériel Apple)

1. Le kernelcache `vma2` livré dans une VM Apple utilise-t-il un contrôleur *virtuel*
   GICv3 ? `[INCONNU]` — le noyau est fermé, l'information n'est pas publique.
2. Si oui, un GICv3 réel (MediaTek) est-il « assez proche » ? Cela dépend des
   implémentations : ITS/MSI, LPIs, pseudo-NMI (à éviter sur MediaTek à cause du quirk).
3. Quelle est la bonne stratégie : (a) reproduire l'approche Pectin (service fourni par le
   kext injecté), ou (b) patcher le noyau pour qu'il utilise les registres système GICv3 ?
   `[THÉORIQUE]` (a) a l'avantage de ne pas dépendre de symboles internes inconnus.

## 5. Banc d'essai disponible

`qemu-system-aarch64 -M virt,gic-version=3` fournit un GICv3 conforme, sans ITS si non
demandé. C'est le seul endroit où le code de routage peut être exercé avant la machine
(voir `docs/FEASIBILITY.md` §Q7 / `docs/BOOT_PROCESS.md` §6, phase P2).

## 6. Ce que cette note ne dit pas

Elle **ne dit pas** que XNU peut fonctionner avec un GICv3 MediaTek. Elle décrit les
différences à couvrir et le seul protocole honnête pour le savoir : mesurer, puis coder.
