#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env.production}"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/docker-compose.prod.yml}"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-180}"
TARGET_VERSION="${1:-}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing production environment file: $ENV_FILE" >&2
  echo "Create it from .env.production.example and replace every example secret." >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required." >&2
  exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose v2 is required." >&2
  exit 1
fi

cd "$ROOT_DIR"

if [[ "${SKIP_GIT_PULL:-false}" != "true" ]] && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Updating deployment configuration from GitHub..."
  git pull --ff-only
fi

if [[ -n "$TARGET_VERSION" ]]; then
  export APP_VERSION="$TARGET_VERSION"
fi

# Docker Compose interpolates dollar-prefixed text inside --env-file values.
# Load values literally, then disable Compose's own dotenv parsing.
# shellcheck source=scripts/lib/load-production-env.sh
source "$ROOT_DIR/scripts/lib/load-production-env.sh"
load_production_env "$ENV_FILE"

compose=(docker compose --env-file /dev/null -f "$COMPOSE_FILE")

"${compose[@]}" config --quiet

version_label="${APP_VERSION:-latest}"
echo "Pulling Weeklyreport images for version: $version_label"

if ! "${compose[@]}" pull api web; then
  echo "Unable to pull deployment images." >&2
  echo "If the GHCR packages are private, run: docker login ghcr.io" >&2
  exit 1
fi

echo "Applying database migrations and restarting services..."
if ! "${compose[@]}" up -d --no-build --remove-orphans --wait --wait-timeout "$WAIT_TIMEOUT"; then
  echo "Deployment did not become healthy. Recent service state and logs follow." >&2
  "${compose[@]}" ps >&2 || true
  "${compose[@]}" logs --tail=120 api web >&2 || true
  exit 1
fi

"${compose[@]}" ps
echo "Weeklyreport update completed successfully."
