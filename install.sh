#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python_bin="${PYTHON:-python3}"
"$python_bin" -c 'import sys; assert sys.version_info[:2] in ((3,11),(3,12)), "Python 3.11 or 3.12 required"'
if [[ ! -d .venv ]]; then "$python_bin" -m venv .venv; fi
.venv/bin/python -m pip install '.[studio]'
.venv/bin/aetherthermo doctor --json
