#!/usr/bin/env bash
# Run only inside a disposable OS container. This does not install MassPanel.
set -Eeuo pipefail
[[ -f /.dockerenv || -f /run/.containerenv ]] || { echo 'Run only in a disposable container.' >&2; exit 2; }
cd /src
if command -v apt-get >/dev/null; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends python3 ca-certificates >/dev/null
else
  dnf -y -q install python3.11 ca-certificates >/dev/null
fi
python=python3
command -v python3.11 >/dev/null && python=python3.11
export PYTHONDONTWRITEBYTECODE=1
"$python" -m unittest discover -s qa -p test_installer.py
"$python" installer/masspanel-install.py plan
"$python" qa/verify-platform-packages.py
