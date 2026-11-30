#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p vendor
# Pin Leaflet; use locally hosted JS/CSS and explicit tile-map opt-in.
for f in leaflet.js leaflet.css LICENSE; do
    curl --fail --location --retry 3 "https://unpkg.com/leaflet@1.9.4/dist/$f" -o "vendor/$f.tmp" || { if [[ "$f" == LICENSE ]]; then curl --fail --location https://unpkg.com/leaflet@1.9.4/LICENSE -o "vendor/$f.tmp"; else exit 1; fi; }
    mv "vendor/$f.tmp" "vendor/$f"
done
