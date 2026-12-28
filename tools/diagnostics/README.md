# tools/diagnostics — quoi mesurer, et comment lire le résultat

**Statut : `RESEARCH`** pour la procédure ; **`DEVELOPMENT`** pour le parseur
`journal.py` (testé sur entrées synthétiques via `tests/test_journal.py`, jamais
validé sur une capture réelle : aucun essai sur machine n'a encore eu lieu).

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
id_aa64isar0=0x...       # bits 55:52 = TS (FlagM)
id_aa64isar1=0x...       # bits 7:4 = APA, 11:8 = API (PAC)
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
| `id_aa64isar1` | `APA` [7:4] ≠ 0 **ou** `API` [11:8] ≠ 0 | PAC (authentification d'adresse) présent ; sinon patch des sites PAC |
| `id_aa64isar0` | `TS` [55:52] = `0b0001`/`0b0010` | FlagM présent ; `0b0000` ⇒ émulation (déjà écrite par Pectin) |
| `id_aa64mmfr0` | bits 23:20 (`TGran16`) : `0b0000` = non supporté, `0b0001` = supporté, `0b0010` = supporté (adresses 52 bits), autres valeurs réservées | condition **nécessaire** pour XNU |
| `irq_controller` | contient `gic-v3` | code GICv3 à écrire |
| `ramoops` | région trouvée | sinon prévoir UART pour les essais suivants |

### Automatiser la lecture (`journal.py`)

`journal.py` (ce dossier) parse un journal capturé et produit, en JSON, les
champs typés, un verdict par verrou (`V1`–`V4` : `FAVORABLE` / `PARTIAL` /
`BLOCKED` / `UNKNOWN`) et la présence PAC/FlagM :

```sh
python3 tools/diagnostics/journal.py captured.mmac1          # détail complet
python3 tools/diagnostics/journal.py --check captured.mmac1   # échoue si champ requis absent ou verrou BLOCKED
python3 tools/diagnostics/journal.py --emit                   # journal synthétique (tests uniquement, pas une mesure)
```

Le parseur accepte aussi bien l'émission réelle de stage0 (une paire par
ligne) que la variante d'en-tête de `docs/ARCHITECTURE.md` §4
(`MMAC1 build=… at=… board=…`), et les captures pstore/ramoops, qui commencent
par une ligne `MMAC1` seule (le magic écrit par `ramoops_emit`, avant le
`MMAC1 stage0` du tampon de journal). `[EXPÉRIMENTAL]` : vérifié sur entrées
synthétiques seulement.

## 3. Récupérer le journal

1. **UART** : connecteur de debug (Servo/CCD), 115200 8N1 — le plus fiable.
2. **pstore** : redémarrer sous ChromeOS, puis
   `ls /sys/fs/pstore/` et `cat /sys/fs/pstore/*` (le payload écrit à la **fin** de la
   région `ramoops` ; la capture commence donc par `MMAC1` seul, suivi du journal
   commençant lui-même par `MMAC1 stage0` — `journal.py` gère les deux).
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
