#!/usr/bin/env bash
# TRADER INTELLIGENCE backend - Linux/macOS launcher
set -euo pipefail
cd "$(dirname "$0")/backend"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
[ -f ../.env ] || { echo "Missing .env - copy .env.example to .env"; exit 1; }
set -a; . ../.env; set +a
exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
