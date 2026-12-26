import os
import subprocess
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PRODUCTION_UP_SCRIPT = REPOSITORY_ROOT / "scripts" / "production-up.sh"


def _environment_file(tmp_path: Path, contents: str) -> Path:
    env_file = tmp_path / "production.env"
    env_file.write_text(contents)
    return env_file


def test_production_up_rejects_template_secrets_before_running_compose(
    tmp_path: Path,
) -> None:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    docker = binary_dir / "docker"
    docker.write_text("#!/bin/sh\nprintf 'docker called\\n' >> \"$DOCKER_CALL_LOG\"\n")
    docker.chmod(0o755)
    call_log = tmp_path / "docker-calls"
    env_file = _environment_file(
        tmp_path,
        "POSTGRES_DSN=postgresql://linkhub:REPLACE_WITH_SECRET@db/linkhub\n",
    )
    env = os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "DOCKER_CALL_LOG": str(call_log),
    }

    result = subprocess.run(
        [str(PRODUCTION_UP_SCRIPT), str(env_file)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "replace every REPLACE_WITH_* placeholder" in result.stderr
    assert not call_log.exists()


def test_production_up_starts_compose_with_non_template_values(
    tmp_path: Path,
) -> None:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    call_log = tmp_path / "docker-calls"
    docker = binary_dir / "docker"
    docker.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$DOCKER_CALL_LOG\"\n")
    docker.chmod(0o755)
    env_file = _environment_file(tmp_path, "JWT_SECRET_KEY=generated-value\n")
    env = os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "DOCKER_CALL_LOG": str(call_log),
    }

    result = subprocess.run(
        [str(PRODUCTION_UP_SCRIPT), str(env_file)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert call_log.read_text().startswith("compose")


@pytest.mark.parametrize("reserved_host", ["links.example.com", "links.acme.test"])
def test_production_up_rejects_reserved_domains(
    tmp_path: Path, reserved_host: str
) -> None:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    docker = binary_dir / "docker"
    docker.write_text("#!/bin/sh\nprintf 'docker called\\n' >> \"$DOCKER_CALL_LOG\"\n")
    docker.chmod(0o755)
    call_log = tmp_path / "docker-calls"
    env_file = _environment_file(
        tmp_path,
        f"PUBLIC_BASE_URL=https://{reserved_host}\n",
    )
    env = os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "DOCKER_CALL_LOG": str(call_log),
    }

    result = subprocess.run(
        [str(PRODUCTION_UP_SCRIPT), str(env_file)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "reserved example or local address" in result.stderr
    assert not call_log.exists()
