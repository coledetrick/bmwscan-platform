#!/usr/bin/env bash
set -euo pipefail

if ! command -v python3 >/dev/null; then
  echo "Python 3 is required. Install it, then run this script again." >&2
  exit 1
fi

if ! python3 -m pip --version >/dev/null 2>&1; then
  echo "pip is not installed. On Ubuntu/WSL run: sudo apt install python3-pip python3-venv" >&2
  exit 1
fi

python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[desktop,dev]"
echo "Ready. Start the app with: ./scripts/run-dev.sh"
