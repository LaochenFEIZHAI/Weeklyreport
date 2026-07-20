#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env.production}"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/docker-compose.prod.yml}"

# shellcheck source=scripts/lib/load-production-env.sh
source "$ROOT_DIR/scripts/lib/load-production-env.sh"
load_production_env "$ENV_FILE"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required." >&2
  exit 1
fi

cd "$ROOT_DIR"
exec docker compose --env-file /dev/null -f "$COMPOSE_FILE" "$@"
