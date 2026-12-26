#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
COMPOSE_ENV_FILE="${COMPOSE_ENV_FILE:-}"

if [[ $# -ne 1 ]]; then
  printf 'Usage: CONFIRM_MEDIA_RESTORE=<volume-name> %s <backup.tar.gz>\n' "$0" >&2
  exit 2
fi

BACKUP_PATH="$1"
if [[ ! -f "${BACKUP_PATH}" || ! -r "${BACKUP_PATH}" ]]; then
  printf 'Media backup file is missing or unreadable: %s\n' "${BACKUP_PATH}" >&2
  exit 2
fi
if ! gzip -t -- "${BACKUP_PATH}"; then
  printf 'Media backup is not a valid gzip file: %s\n' "${BACKUP_PATH}" >&2
  exit 2
fi

compose_args=(-f "${COMPOSE_FILE}")
if [[ -n "${COMPOSE_ENV_FILE}" ]]; then
  compose_args=(--env-file "${COMPOSE_ENV_FILE}" "${compose_args[@]}")
fi

api_container="$(docker compose "${compose_args[@]}" ps -q api)"
if [[ -z "${api_container}" ]]; then
  printf 'The API container must be running to identify its media volume.\n' >&2
  exit 1
fi
media_volume="$(
  docker inspect --format \
    '{{range .Mounts}}{{if eq .Destination "/app/media"}}{{.Name}}{{end}}{{end}}' \
    "${api_container}"
)"
if [[ -z "${media_volume}" ]]; then
  printf 'Could not determine the named Docker volume mounted at /app/media.\n' >&2
  exit 1
fi
if [[ "${CONFIRM_MEDIA_RESTORE:-}" != "${media_volume}" ]]; then
  printf 'Restore will overlay media in volume "%s". Set CONFIRM_MEDIA_RESTORE=%s to proceed.\n' \
    "${media_volume}" "${media_volume}" >&2
  exit 2
fi

gzip -dc -- "${BACKUP_PATH}" \
  | docker compose "${compose_args[@]}" exec -T api \
    python -m app.infrastructure.media_archive restore

printf 'Restored media files into volume "%s" from %s\n' \
  "${media_volume}" "${BACKUP_PATH}"
