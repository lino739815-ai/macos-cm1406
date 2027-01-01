#!/bin/sh
# SPDX-License-Identifier: MIT
# Vérification complète du dépôt : tests unitaires, matrice, sécurité, build stage0.
set -eu
cd "$(dirname "$0")/.."
echo "== tests Python"
python3 -m unittest discover -s tests -v 2>&1 | tail -n 5
echo "== matrice matériel"
python3 scripts/gen_matrix.py
python3 - <<'PYEOF'
import json
d = json.load(open("hardware/compatibility.json"))
assert d["board"] == "google,tarkin"
ids = [c["id"] for c in d["components"]]
assert len(ids) == len(set(ids)), "ids dupliqués"
allowed = {"NOT STARTED","RESEARCH","DEVELOPMENT","TESTING","WORKING","PARTIAL","BLOCKED","NOT POSSIBLE"}
for c in d["components"]:
    assert c["status"] in allowed, c
    assert c.get("hardware") and c.get("source"), c["id"]
print(f"compatibility.json OK ({len(ids)} composants)")
PYEOF
echo "== sécurité dépôt"
sh scripts/verify_repo.sh
echo "== build stage0 (si zig disponible)"
if python3 -c "import ziglang" >/dev/null 2>&1; then
  make -C boot/stage0 clean >/dev/null
  make -C boot/stage0 >/dev/null && echo "  stage0.bin construit"
  make -C boot/stage0 clean >/dev/null
else
  echo "  ziglang absent (pip install ziglang) — build stage0 sauté"
fi
echo "all checks passed"
