# tools/diagnostics — quoi mesurer, et comment lire le résultat

**Statut : `RESEARCH`.** Ce dossier est une procédure, pas un programme.

## 1. Objectif

Répondre, avec des faits, aux quatre verrous de `docs/FEASIBILITY.md` §9.2 :

| Verrou | Question | Où lire la réponse |
|---|---|---|
| V1 | le payload tourne-t-il à EL2 ? | `current_el` dans le journal de stage0 |
| V2 | quel GIC, et est-il exploitable ? | `irq_controller` (journal) + nœud DT |
| V3 | les blocs DMA acceptent-ils des pages de 16 Kio ? | `id_aa64mmfr0` (CPU) **puis** test de transfert |
| V4 | un bureau macOS existe-t-il sans Metal ? | hors machine : comportement de WindowServer ARM64 |

## 2. Lire le journal de stage0 (`MMAC1`)

```
MMAC1 stage0
current_el=2
dtb=0x...
midr=0x410fd4..          # famille du cœur (A78/A55)
id_aa64isar0=0x...       # bits 55:52 = FlagM
id_aa64isar1=0x...       # bits 11:8  = PAC
id_aa64pfr0=0x...        # EL0/EL1 64 bits
id_aa64mmfr0=0x...       # bits 23:20 = granule 16 K
irq_controller=arm,gic-v3
memory_base=0x... memory_size=0x...
uart=16550
ramoops=not-found
END
```

### Décodage utile

| Champ | Test | Interprétation |
|---|---|---|
| `current_el` | `== 2` | shim EL2 possible ; sinon patchs EL1 |
| `id_aa64isar1` | bits 11:8 (`PAC`) ≠ 0 | PAC présent ; sinon patch des sites PAC |
| `id_aa64isar0` | bits 55:52 (`FlagM`) ≠ 0 | sinon émulation (déjà écrite par Pectin) |
| `id_aa64mmfr0` | bits 23:20 (`TGran16`) : `1` = supporté, `0b1111` = non supporté | condition **nécessaire** pour XNU |
| `irq_controller` | contient `gic-v3` | code GICv3 à écrire |
| `ramoops` | région trouvée | sinon prévoir UART pour les essais suivants |

## 3. Récupérer le journal

1. **UART** : connecteur de debug (Servo/CCD), 115200 8N1 — le plus fiable.
2. **pstore** : redémarrer sous ChromeOS, puis
   `ls /sys/fs/pstore/` et `cat /sys/fs/pstore/*` (le payload écrit à la **fin** de la
   région `ramoops`, après l'en-tête `MMAC1`).
3. **Framebuffer** : non implémenté (`NOT STARTED`).

## 4. Tenir un journal de bord

Pour chaque essai, écrire une entrée :

```
date | hash stage0 | drapeaux crossystem | canal | sortie brute | conclusion
```

Sans cela, aucun résultat ne pourra jamais passer au statut `WORKING`.

## 5. Sécurité

Chaque essai se termine par le retour arrière :

```sh
crossystem dev_boot_usb=0 dev_boot_signed_only=1
```

puis, si nécessaire, sortie du mode développeur (powerwash). Aucune commande de ce dossier
ne touche au firmware ni à l'eMMC.
