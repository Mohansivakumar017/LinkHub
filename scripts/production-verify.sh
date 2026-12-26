#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${1:-${ROOT_DIR}/backend/.env.production}"

if [[ ! -f "${ENV_FILE}" ]]; then
  printf 'Missing production environment file: %s\n' "${ENV_FILE}" >&2
  exit 1
fi

cd "${ROOT_DIR}"
compose_args=(--env-file "${ENV_FILE}" -f docker-compose.yml -f docker-compose.production.yml)
docker compose "${compose_args[@]}" ps

for service in db redis api worker beat frontend prometheus alertmanager grafana; do
  container_ids_output="$(docker compose "${compose_args[@]}" ps -q "${service}")"
  if [[ -z "${container_ids_output}" ]]; then
    printf 'Production service is not running: %s\n' "${service}" >&2
    exit 1
  fi
  mapfile -t container_ids <<<"${container_ids_output}"

  for container_id in "${container_ids[@]}"; do
    state="$(docker inspect --format '{{.State.Status}}' "${container_id}")"
    if [[ "${state}" != "running" ]]; then
      printf 'Production service %s container %s is %s, expected running.\n' "${service}" "${container_id}" "${state}" >&2
      exit 1
    fi

    health="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "${container_id}")"
    if [[ "${health}" != "healthy" ]]; then
      printf 'Production service %s container %s is %s, expected healthy.\n' "${service}" "${container_id}" "${health}" >&2
      exit 1
    fi
  done
done

migration_id="$(docker compose "${compose_args[@]}" ps -a -q migrate)"
if [[ -z "${migration_id}" ]]; then
  printf 'Production migration container was not found.\n' >&2
  exit 1
fi
migration_state="$(docker inspect --format '{{.State.Status}}' "${migration_id}")"
if [[ "${migration_state}" != "exited" ]]; then
  printf 'Production migrations are %s, expected exited successfully.\n' "${migration_state}" >&2
  exit 1
fi
migration_exit_code="$(docker inspect --format '{{.State.ExitCode}}' "${migration_id}")"
if [[ "${migration_exit_code}" != "0" ]]; then
  printf 'Production migrations exited with status %s.\n' "${migration_exit_code}" >&2
  exit 1
fi

curl --fail --silent --show-error http://127.0.0.1:8080/api/v1/ready
printf '\nProduction stack is ready.\n'
