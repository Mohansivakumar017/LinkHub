#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-${ROOT_DIR}/backend/.env.production}"

if [[ ! -f "${ENV_FILE}" ]]; then
  printf 'Missing production environment file: %s\n' "${ENV_FILE}" >&2
  printf 'Copy backend/.env.production.example and replace every placeholder.\n' >&2
  exit 1
fi

if grep -Eq '^[[:space:]]*[A-Za-z_][A-Za-z0-9_]*=.*REPLACE_WITH_' "${ENV_FILE}"; then
  printf 'Production environment contains template values; replace every REPLACE_WITH_* placeholder.\n' >&2
  exit 1
fi

if grep -Eiq '^[[:space:]]*[A-Za-z_][A-Za-z0-9_]*=.*(example\.(com|net|org)|([[:alnum:]-]+\.)+(test|invalid|localhost|local)|localhost|127\.0\.0\.1)' "${ENV_FILE}"; then
  printf 'Production environment contains a reserved example or local address; configure real service and public hostnames.\n' >&2
  exit 1
fi

cd "${ROOT_DIR}"
docker compose \
  --env-file "${ENV_FILE}" \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  up -d --build
