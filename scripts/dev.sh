#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -f .env ]; then
  set -a
  # .env is an owner-managed local config file, not untrusted remote input.
  . ./.env
  set +a
fi
exec .venv/bin/python -m uvicorn fintech_agent.api:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
