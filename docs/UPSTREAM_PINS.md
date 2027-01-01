# UPSTREAM_PINS — sources épinglées

Machine-lisible : `scripts/upstreams.env`.

| Composant | URL | Tag | Licence |
|---|---|---|---|
| xnu | apple-oss-distributions/xnu | `xnu-12377.1.9` | APSL-2.0 |
| IOPCIFamily | apple-oss-distributions | `IOPCIFamily-726.0.5` | APSL-2.0 |
| IOStorageFamily | apple-oss-distributions | `IOStorageFamily-337.100.1` | APSL-2.0 |
| IOHIDFamily | apple-oss-distributions | `IOHIDFamily-2238.100.59` | APSL-2.0 |
| IOGraphics | apple-oss-distributions | `IOGraphics-600` | APSL-2.0 |
| IONetworkingFamily | apple-oss-distributions | `IONetworkingFamily-188` | APSL-2.0 |
| DTS Tarkin (miroir kernel ChromeOS) | sevki/bazel-linux | `cdc0382addb96986cb174974f4cf75fe6df3b177` | GPL-2.0 OR MIT © Google 2025 |

Cible Apple (fournie par l'utilisateur, **jamais distribuée**) : IPSW
VMAPPLE `UniversalMac_*_Restore.ipsw` — build exacte à épingler ici avec
SHA-256 dès qu'un kernelcache aura été patché et journalisé. Le projet de
référence cible macOS 27.0 `26A428` via `kernelcache.release.vma2` ;
cette reconstruction ne suppose pas encore la même build (l'ABI
`boot_args` suivie est celle de `xnu-12377.1.9`, voir
`tools/handoff/boot_args.py`).

Firmwares : MT7925 linux-firmware épinglés dans `firmware/MANIFEST.sha256`
(voir `firmware/ORIGIN_AND_LICENSES.md`). SCP MT8189 et kernelcache :
externes, hors dépôt.
