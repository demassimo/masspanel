#!/usr/bin/env bash
set -Eeuo pipefail
stage=${MASSPANEL_INSTALL_STAGE:?}
exec python3 "$stage/installer/run-environment.py"
