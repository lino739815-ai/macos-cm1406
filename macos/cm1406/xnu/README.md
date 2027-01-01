# macos/cm1406/xnu — patch du noyau VMAPPLE pour MT8189

Sur le patron du patcher N1X (`patch_xnu_n1x.py` : HVC→SMC, GICv3, timer,
ram-holes, xHCI single-interrupter…) et du shim EL1 de Pectin, adapté :

| Sujet | N1X | CM1406 (ce dossier) |
|---|---|---|
| HVC → ? | SMC (EL3 absent : EL2→EL1 direct) | SMC → TF-A BL31 EL3 (PSCI natif MT8189) |
| GIC | GICv3/v4.1 ITS LPI | GICv3 (dist 0x0C000000, redist 0x0C400000) — `CM1406Platform` |
| Timer | 1 GHz → 24 MHz (125/3) | `CNTFRQ_EL0` lu au boot (aucune valeur en dur) |
| Pages | 16 KiB | 16 KiB (identique) |
| ISA manquante | FlagM… émulés EL1 | inventaire `ID_AA64ISAR1_EL1` au boot, hooks par symbole ensuite |
| RAM holes | 3 `--ram-hole` | trous firmware entre DRAM base 0x40000000 et fin (voir `docs/ARCHITECTURE.md`) |

```sh
python3 macos/cm1406/xnu/patch_xnu_cm1406.py kernelcache.release.vma2 --report report.json   # dry-run
python3 macos/cm1406/xnu/patch_xnu_cm1406.py kernelcache.release.vma2 --execute --out kernelcache.cm1406 --report report.json
```

Statut : `DEVELOPMENT` [EXPÉRIMENTAL]. Aucun kernelcache n'est distribué ;
l'utilisateur fournit le sien (IPSW VMAPPLE, voir `docs/UPSTREAM_PINS.md`).
