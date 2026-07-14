#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
PORT="${PORT:-8010}"
TEMP_DIR="${TMPDIR:-/tmp}"
DB_PATH="${E2E_DATABASE_PATH:-${TEMP_DIR%/}/weeklyreport-e2e-${PORT}-$$.sqlite3}"

PYTHON_BIN="${BACKEND_PYTHON:-$BACKEND_DIR/.venv/bin/python}"
ALEMBIC_BIN="${BACKEND_ALEMBIC:-$BACKEND_DIR/.venv/bin/alembic}"
UVICORN_BIN="${BACKEND_UVICORN:-$BACKEND_DIR/.venv/bin/uvicorn}"

rm -f "$DB_PATH"

export DATABASE_URL="${DATABASE_URL:-sqlite+pysqlite:///$DB_PATH}"
export REDIS_URL="${REDIS_URL:-}"
export FRONTEND_ORIGIN="${FRONTEND_ORIGIN:-http://127.0.0.1:5174}"
export JWT_SECRET="${JWT_SECRET:-weeklyreport-e2e-secret-change-me}"
export ADMIN_USERNAME="${ADMIN_USERNAME:-admin}"
export ADMIN_PASSWORD="${ADMIN_PASSWORD:-change-me}"
export LLM_BASE_URL="${LLM_BASE_URL:-}"
export LLM_API_KEY="${LLM_API_KEY:-}"

cd "$BACKEND_DIR"
"$ALEMBIC_BIN" upgrade head
"$PYTHON_BIN" -m app.scripts.seed
exec "$UVICORN_BIN" app.main:app --host 127.0.0.1 --port "$PORT"
