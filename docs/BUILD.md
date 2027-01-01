# BUILD — construire le payload et l'image USB

## Prérequis hôte

- Python ≥ 3.11 (stdlib uniquement pour les outils).
- `ziglang` (pip) pour compiler `stage0` et valider la syntaxe des pilotes :
  `pip install ziglang` — ou un gcc croisé `aarch64-linux-gnu-*` système.

## Tout-en-un

```sh
scripts/build_all.sh
# -> build/stage0.bin, build/payload.bin, build/payload.fit, build/cm1406-usb.img
scripts/check.sh   # tests + matrice + sécurité + build stage0
```

## Étapes détaillées

```sh
# 1. stage0 (Image arm64 à 0x40080000)
make -C boot/stage0
cp boot/stage0/stage0.bin build/stage0.bin

# 2. payload (sonde seule par défaut)
python3 boot/fit/mkpayload.py --stage0 build/stage0.bin --out build/payload.bin

# 2bis. payload avec bundle XNU (kernelcache fourni par l'utilisateur) :
python3 macos/cm1406/xnu/patch_xnu_cm1406.py kernelcache.release.vma2 \
    --execute --out build/kernelcache.cm1406 --report build/xnu-report.json
python3 tools/device-tree/extract_dtb.py recovery-tarkin.bin --out build/dtb
python3 tools/device-tree/adt.py build/dtb/dtb-0-*.dtb build/adt.bin --dram-size 0x200000000
python3 boot/fit/mkpayload.py --stage0 build/stage0.bin \
    --kernelcache build/kernelcache.cm1406 --adt build/adt.bin \
    --boot-args build/boot_args.bin --entry-offset 0x4000 \
    --out build/payload.bin            # --allow-jump seulement après journal stage0 valide

# 3. FIT depthcharge (DTB optionnel pour la sonde)
python3 boot/fit/mk_fit.py --kernel build/payload.bin --out build/payload.fit

# 4. image USB GPT (KERN-A + CM1406DATA)
python3 installer/tools/make_usb.py --fit build/payload.fit --out build/cm1406-usb.img

# 5. (optionnel) signature vboot2
python3 tools/installer/sign_payload.py --fit build/payload.fit --out build/payload.kern \
    --keyblock keys/kernel.keyblock --signkey keys/kernel_data_key.vbprivk
```

## Pilotes macOS

```sh
sh macos/cm1406/soc/build.sh     # objets CM1406Soc (headers stub, sans Xcode)
sh macos/cm1406/user/build.sh    # cm1406-wifid, cm1406-btfw, brightness
```

L'assemblage AuxKC final (injection dans le kernelcache) suit le patron du
projet de référence ; il requiert le kernelcache cible et sera scripté
quand un premier journal de boot EL1 existera.

## Amont

```sh
scripts/fetch_upstreams.sh       # xnu + familles IOKit + DTS Tarkin épinglés
```
