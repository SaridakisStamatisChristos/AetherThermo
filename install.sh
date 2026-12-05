#!/usr/bin/env bash
set -euo pipefail
if [[ $# -gt 0 ]]; then
  if [[ $# -ne 2 || "$1" != "--wheelhouse" ]]; then echo "Usage: install.sh [--wheelhouse PATH]" >&2; exit 2; fi
  AETHER_WHEELHOUSE="$(cd "$2" && pwd)"; export AETHER_WHEELHOUSE
fi
cd "$(dirname "$0")"
python_bin="${PYTHON:-python3}"
"$python_bin" -c 'import sys; assert sys.version_info[:2] in ((3,11),(3,12)), "Python 3.11 or 3.12 required"'
if [[ -d .venv && ! -f .venv/.aetherthermo ]]; then echo "Refusing unrelated .venv" >&2; exit 2; fi
if [[ ! -d .venv ]]; then "$python_bin" -m venv .venv; touch .venv/.aetherthermo; fi
if [[ -n "${AETHER_WHEELHOUSE:-}" ]]; then
  .venv/bin/python -m pip install --no-index --find-links "$AETHER_WHEELHOUSE" --require-hashes -r "$AETHER_WHEELHOUSE/requirements.lock"
else
  .venv/bin/python -m pip install '.[studio]'
fi
.venv/bin/aetherthermo doctor --json
