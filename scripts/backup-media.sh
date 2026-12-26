#!/usr/bin/env bash
set -euo pipefail
umask 077

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"
BACKUP_DIR="${BACKUP_DIR:-${ROOT_DIR}/backups}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
COMPOSE_ENV_FILE="${COMPOSE_ENV_FILE:-}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_PATH="${BACKUP_DIR}/linkhub-media-${TIMESTAMP}.tar.gz"

mkdir -p "${BACKUP_DIR}"
BACKUP_TMP="$(mktemp "${BACKUP_PATH}.tmp.XXXXXX")"
trap 'rm -f -- "${BACKUP_TMP}"' EXIT
compose_args=(-f "${COMPOSE_FILE}")
if [[ -n "${COMPOSE_ENV_FILE}" ]]; then
  compose_args=(--env-file "${COMPOSE_ENV_FILE}" "${compose_args[@]}")
fi

docker compose "${compose_args[@]}" exec -T api \
  python -m app.infrastructure.media_archive backup > "${BACKUP_TMP}"

test -s "${BACKUP_TMP}"
gzip -t "${BACKUP_TMP}"
mv -- "${BACKUP_TMP}" "${BACKUP_PATH}"
trap - EXIT
printf 'Created media backup: %s\n' "${BACKUP_PATH}"
