@echo off
rem SPDX-License-Identifier: MIT
rem Construit l'image USB CM1406 depuis Windows (Python 3 requis).
rem Produit build\cm1406-usb.img — à écrire sur une clé USB externe.
setlocal
cd /d "%~dp0..\.."
python -m pip install --quiet ziglang 2>nul
if not exist build mkdir build
python boot\stage0\mkimage_header.py --help >nul 2>&1
python -c "import sys; print(sys.version)"
python scripts\build_all.py 2>nul || (
  echo Construction manuelle :
  echo   1. make -C boot\stage0  (Linux/macOS) ou compiler stage0 avec zig cc
  echo   2. python boot\fit\mkpayload.py --stage0 build\stage0.bin --out build\payload.bin
  echo   3. python boot\fit\mk_fit.py --kernel build\payload.bin --out build\payload.fit
  echo   4. python installer\tools\make_usb.py --fit build\payload.fit --out build\cm1406-usb.img
)
echo Écrivez build\cm1406-usb.img sur une clé USB externe (balenaEtcher/Rufus).
endlocal
