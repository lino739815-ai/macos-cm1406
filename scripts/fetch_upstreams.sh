#!/bin/sh
# SPDX-License-Identifier: MIT
# Récupère les sources amont épinglées dans upstreams.env (xnu & familles IOKit,
# DTS Tarkin). Aucune exécution de code distant : clone + checkout d'un tag.
set -eu
cd "$(dirname "$0")/.."
. scripts/upstreams.env
DEST=${DEST:-build/upstreams}
mkdir -p "$DEST"
fetch() {
  url=$1; tag=$2; dir=$3
  if [ -d "$DEST/$dir/.git" ]; then
    echo "déjà présent: $dir"
  else
    echo "clone $url @ $tag"
    git clone --depth 1 --branch "$tag" "$url" "$DEST/$dir"
  fi
}
fetch "$XNU_URL" "$XNU_TAG" xnu
fetch "$IOPCIFAMILY_URL" "$IOPCIFAMILY_TAG" IOPCIFamily
fetch "$IOSTORAGEFAMILY_URL" "$IOSTORAGEFAMILY_TAG" IOStorageFamily
fetch "$IOHIDFAMILY_URL" "$IOHIDFAMILY_TAG" IOHIDFamily
fetch "$IOGRAPHICS_URL" "$IOGRAPHICS_TAG" IOGraphics
fetch "$IONETWORKINGFAMILY_URL" "$IONETWORKINGFAMILY_TAG" IONetworkingFamily
if [ ! -d "$DEST/chromeos-dts/.git" ]; then
  echo "clone DTS Tarkin @ $TARKIN_DTS_COMMIT"
  git clone "$TARKIN_DTS_REPO" "$DEST/chromeos-dts"
  git -C "$DEST/chromeos-dts" checkout "$TARKIN_DTS_COMMIT"
fi
echo "amont récupérés dans $DEST"
