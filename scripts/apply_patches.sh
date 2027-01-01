#!/bin/sh
# SPDX-License-Identifier: MIT
# Point d'entrée unique des correctifs (XNU). Voir patches/xnu/apply.sh.
set -eu
exec "$(dirname "$0")/../patches/xnu/apply.sh" "$@"
