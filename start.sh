#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

HOST="${MASTERPI_HOST:-0.0.0.0}"
PORT="${MASTERPI_PORT:-8765}"

if [[ -x "$ROOT_DIR/.venv/bin/uvicorn" ]]; then
  exec "$ROOT_DIR/.venv/bin/uvicorn" server.app:app --host "$HOST" --port "$PORT"
else
  exec uvicorn server.app:app --host "$HOST" --port "$PORT"
fi
