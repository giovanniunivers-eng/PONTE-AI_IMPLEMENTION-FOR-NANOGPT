#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
echo "Using PYTHONPATH=$PYTHONPATH"
python -m femppim.cli validate
pytest -q "$ROOT/tests"
python -m femppim.cli inspect-env
