#!/usr/bin/env bash

load_production_env() {
  local env_file="$1"
  local line=""
  local key=""
  local value=""
  local quote=""
  local seen_keys=":"
  local line_number=0

  if [[ ! -f "$env_file" ]]; then
    echo "Missing production environment file: $env_file" >&2
    return 1
  fi

  while IFS= read -r line || [[ -n "$line" ]]; do
    line_number=$((line_number + 1))
    line="${line%$'\r'}"

    if [[ "$line" =~ ^[[:space:]]*$ || "$line" =~ ^[[:space:]]*# ]]; then
      continue
    fi

    if [[ "$line" != *=* ]]; then
      echo "Invalid environment entry at $env_file:$line_number (expected KEY=value)." >&2
      return 1
    fi

    key="${line%%=*}"
    value="${line#*=}"
    if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      echo "Invalid environment key at $env_file:$line_number: $key" >&2
      return 1
    fi
    case "$key" in
      ROOT_DIR | ENV_FILE | COMPOSE_FILE | TARGET_VERSION | WAIT_TIMEOUT)
        echo "Reserved environment key at $env_file:$line_number: $key" >&2
        return 1
        ;;
    esac
    case "$seen_keys" in
      *":$key:"*)
        echo "Duplicate environment key at $env_file:$line_number: $key" >&2
        return 1
        ;;
    esac
    seen_keys="${seen_keys}${key}:"

    if (( ${#value} >= 2 )); then
      quote="${value:0:1}"
      if [[ ( "$quote" == "'" || "$quote" == '"' ) && "${value: -1}" == "$quote" ]]; then
        value="${value:1:${#value}-2}"
      fi
    fi

    # Preserve explicit shell overrides, matching Docker Compose precedence.
    if ! printenv "$key" >/dev/null 2>&1; then
      export "$key=$value"
    fi
  done < "$env_file"
}
