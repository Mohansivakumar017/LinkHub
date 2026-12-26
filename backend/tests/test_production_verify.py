import os
import subprocess
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
VERIFY_SCRIPT = REPOSITORY_ROOT / "scripts" / "production-verify.sh"


def _mock_commands(tmp_path: Path) -> dict[str, str]:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    docker = binary_dir / "docker"
    docker.write_text(
        """#!/bin/sh
case "$1" in
  compose)
    last=""
    for arg in "$@"; do last="$arg"; done
    case "$*" in
      *"ps -a -q migrate") printf 'migration-container\\n' ;;
      *"ps -q"*)
        if [ "${MOCK_MISSING_SERVICE:-}" != "$last" ]; then
          printf 'container-%s\\n' "$last"
          if [ "${MOCK_SCALE_SERVICE:-}" = "$last" ]; then
            printf 'container-%s-replica\\n' "$last"
          fi
        fi
        ;;
      *" ps") printf 'production services\\n' ;;
      *) exit 99 ;;
    esac
    ;;
  inspect)
    format="$3"
    container="$4"
    case "$format" in
      '{{.State.Status}}')
        if [ "$container" = "migration-container" ]; then
          printf '%s\\n' "${MOCK_MIGRATION_STATE:-exited}"
        else
          printf 'running\\n'
        fi
        ;;
      '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}')
        if [ "${MOCK_UNHEALTHY_SERVICE:-}" = "${container#container-}" ]; then
          printf 'unhealthy\\n'
        elif [ "${MOCK_NO_HEALTH_SERVICE:-}" = "${container#container-}" ]; then
          printf 'none\\n'
        else
          printf 'healthy\\n'
        fi
        ;;
      '{{.State.ExitCode}}') printf '%s\\n' "${MOCK_MIGRATION_EXIT_CODE:-0}" ;;
      *) exit 98 ;;
    esac
    ;;
  *) exit 97 ;;
esac
"""
    )
    docker.chmod(0o755)
    curl = binary_dir / "curl"
    curl.write_text("#!/bin/sh\nprintf '{\"status\":\"ready\"}'\n")
    curl.chmod(0o755)
    env_file = tmp_path / "production.env"
    env_file.write_text("ENVIRONMENT=production\n")
    return os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "PRODUCTION_ENV_FILE": str(env_file),
    }


def test_production_verify_checks_services_health_and_migrations(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path)
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Production stack is ready." in result.stdout


def test_production_verify_fails_when_a_service_is_unhealthy(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {"MOCK_UNHEALTHY_SERVICE": "redis"}
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production service redis container container-redis is unhealthy" in result.stderr


def test_production_verify_fails_when_a_service_is_missing(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {"MOCK_MISSING_SERVICE": "alertmanager"}
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production service is not running: alertmanager" in result.stderr


def test_production_verify_fails_when_a_service_has_no_healthcheck(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {"MOCK_NO_HEALTH_SERVICE": "prometheus"}
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production service prometheus container container-prometheus is none" in result.stderr


def test_production_verify_checks_health_of_every_api_replica(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {
        "MOCK_SCALE_SERVICE": "api",
        "MOCK_UNHEALTHY_SERVICE": "api-replica",
    }
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production service api container container-api-replica is unhealthy" in result.stderr


def test_production_verify_fails_when_migrations_failed(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {"MOCK_MIGRATION_EXIT_CODE": "1"}
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production migrations exited with status 1" in result.stderr


def test_production_verify_fails_while_migrations_are_running(
    tmp_path: Path,
) -> None:
    env = _mock_commands(tmp_path) | {"MOCK_MIGRATION_STATE": "running"}
    result = subprocess.run(
        [str(VERIFY_SCRIPT), env["PRODUCTION_ENV_FILE"]],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Production migrations are running" in result.stderr
