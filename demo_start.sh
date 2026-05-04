#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [[ ! -x "venv/bin/python" ]]; then
  echo "Python virtualenv not found at venv/bin/python"
  echo "Create it first, then install dependencies."
  exit 1
fi

echo "[1/2] Seeding demo data..."
MPLCONFIGDIR=/tmp venv/bin/python -m backend.scripts.seed_demo_data

echo "[2/2] Starting server..."
echo "Viewer: http://127.0.0.1:5000/industrial-zones-viewer"
FLASK_ENV=development venv/bin/python -m backend.app
