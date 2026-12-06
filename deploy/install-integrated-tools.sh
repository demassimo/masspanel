#!/usr/bin/env bash
# Compatibility entry point. Use the same verified installer as first setup.
set -euo pipefail
stage=$(cd "$(dirname "$0")/.." && pwd)
if (( EUID == 0 )); then
  MASSPANEL_STAGE_DIR="$stage" exec "$stage/deploy/install-integrated-tools-root.sh"
else
  exec sudo env MASSPANEL_STAGE_DIR="$stage" bash "$stage/deploy/install-integrated-tools-root.sh"
fi
