#!/bin/bash
# Creates an isolated Python environment in .venv and runs the tests.
set -euo pipefail
cd "$(dirname "$0")"
PY=""
for p in python3.13 python3.12 python3.14; do command -v $p >/dev/null 2>&1 && PY=$p && break; done
if [ -z "$PY" ]; then echo "Python 3.12 or 3.13 not found. Install it from https://www.python.org/downloads/macos/ and run this again."; exit 1; fi
if [ "$(uname -s)" = "Darwin" ] && [ "$($PY -c 'import platform; print(platform.machine())')" != "arm64" ]; then
  echo "This Python is an Intel build running under Rosetta. Install the universal2 build from python.org."; exit 1; fi
$PY -m venv .venv
source .venv/bin/activate
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt
python -m pip freeze > installed_versions.txt
python -m pytest -q
