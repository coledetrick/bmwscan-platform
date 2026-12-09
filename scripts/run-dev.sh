#!/usr/bin/env bash
set -euo pipefail

if [ ! -x .venv/bin/python ]; then
  echo "Development environment missing. Run: ./scripts/setup-dev.sh" >&2
  exit 1
fi

exec .venv/bin/python -m bmwscan_platform.desktop.app
