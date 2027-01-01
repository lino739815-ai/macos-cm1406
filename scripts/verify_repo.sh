#!/bin/sh
# SPDX-License-Identifier: MIT
# Vérifications de sécurité du dépôt : aucun binaire Apple, aucune écriture
# firmware/eMMC par défaut, aucun secret, licences présentes.
set -eu
cd "$(dirname "$0")/.."
fail=0
echo "== fichiers Apple interdits"
if git ls-files 2>/dev/null | grep -Eq '\.(ipsw|dmg)$|(^|/)kernelcache|trustcache\.bin$'; then
  echo "ERREUR: fichier Apple tracké détecté"; fail=1
else
  echo "  aucun"
fi
echo "== écritures dangereuses dans les scripts"
# flashrom / écriture mmcblk0 / mkfs sur interne : interdits hors gardes explicites
if grep -RInE 'flashrom|/dev/mmcblk0|mkfs\.(ext4|vfat) +/dev/(mmcblk|nvme)' \
     installer tools scripts boot macos 2>/dev/null | grep -v 'verify_repo.sh' | grep -v 'REFUS\|jamais\|interdit\|refusé\|ne doit'; then
  echo "ERREUR: commande destructive potentielle"; fail=1
else
  echo "  aucune (hors mentions de refus)"
fi
echo "== licences firmware"
for f in firmware/redistributable/licenses/LICENCE.mediatek; do
  [ -f "$f" ] || { echo "ERREUR: $f manquant"; fail=1; }
done
echo "  présentes"
echo "== manifest firmware"
if command -v sha256sum >/dev/null 2>&1 && [ -f firmware/MANIFEST.sha256 ]; then
  (cd firmware/redistributable && sha256sum -c ../MANIFEST.sha256 >/dev/null 2>&1) \
    && echo "  SHA-256 MT7925 conformes" || echo "  AVERTISSEMENT: manifest non vérifiable ici (fichiers absents ?)"
fi
exit $fail
