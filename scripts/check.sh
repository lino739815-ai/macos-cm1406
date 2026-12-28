#!/usr/bin/env bash
# Everything that must be green before a commit.
#
#   scripts/check.sh
#
# Runs, in order:
#   1. the hardware matrix must be in sync with hardware/compatibility.json
#   2. the unit tests (Python standard library only, no network, no hardware)

set -euo pipefail

cd "$(dirname "$0")/.."

printf '== hardware matrix ==\n'
python3 scripts/gen_matrix.py --check

printf '\n== unit tests ==\n'
python3 -m unittest discover -s tests -p 'test_*.py' -v

printf '\nall checks passed\n'
