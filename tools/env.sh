#!/usr/bin/env bash
# Source the repo-local .env, if present. Variables already exported by the
# caller win, so CI can override anything without editing a file.
_env_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -f "$_env_root/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$_env_root/.env"
  set +a
fi
unset _env_root
