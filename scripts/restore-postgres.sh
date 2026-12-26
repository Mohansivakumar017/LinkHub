#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
COMPOSE_ENV_FILE="${COMPOSE_ENV_FILE:-}"

if [[ $# -ne 1 ]]; then
  printf 'Usage: CONFIRM_RESTORE=<database-name> %s <backup.sql.gz>\n' "$0" >&2
  exit 2
fi

BACKUP_PATH="$1"
if [[ ! -f "${BACKUP_PATH}" || ! -r "${BACKUP_PATH}" ]]; then
  printf 'Backup file is missing or unreadable: %s\n' "${BACKUP_PATH}" >&2
  exit 2
fi
if ! gzip -t -- "${BACKUP_PATH}"; then
  printf 'Backup is not a valid gzip file: %s\n' "${BACKUP_PATH}" >&2
  exit 2
fi

compose_args=(-f "${COMPOSE_FILE}")
if [[ -n "${COMPOSE_ENV_FILE}" ]]; then
  compose_args=(--env-file "${COMPOSE_ENV_FILE}" "${compose_args[@]}")
fi

target_database="$(
  docker compose "${compose_args[@]}" exec -T db \
    sh -c 'printf "%s" "$POSTGRES_DB"'
)"
if [[ -z "${target_database}" ]]; then
  printf 'Could not determine the target PostgreSQL database.\n' >&2
  exit 1
fi
if [[ "${CONFIRM_RESTORE:-}" != "${target_database}" ]]; then
  printf 'Restore would replace data in database "%s". Set CONFIRM_RESTORE=%s to proceed.\n' \
    "${target_database}" "${target_database}" >&2
  exit 2
fi

gzip -dc -- "${BACKUP_PATH}" \
  | docker compose "${compose_args[@]}" exec -T db \
    sh -c 'psql --no-psqlrc --single-transaction --set=ON_ERROR_STOP=on -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

printf 'Restored PostgreSQL database "%s" from %s\n' \
  "${target_database}" "${BACKUP_PATH}"
