import gzip
import io
import os
import subprocess
import tarfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BACKUP_SCRIPT = REPOSITORY_ROOT / "scripts" / "backup-postgres.sh"
RESTORE_SCRIPT = REPOSITORY_ROOT / "scripts" / "restore-postgres.sh"
RESTORE_MEDIA_SCRIPT = REPOSITORY_ROOT / "scripts" / "restore-media.sh"


def _mock_docker(tmp_path: Path) -> dict[str, str]:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    docker = binary_dir / "docker"
    docker.write_text(
        """#!/bin/sh
printf '%s\\n' "$*" >> "$DOCKER_CALL_LOG"
case "$*" in
  *pg_dump*)
    if [ "${MOCK_FAIL:-0}" = "1" ]; then exit 7; fi
    printf 'CREATE TABLE restored (id integer);\\n'
    ;;
  *psql*) cat > "$RESTORE_CAPTURE" ;;
  *POSTGRES_DB*) printf '%s' "$MOCK_DB" ;;
  *) exit 99 ;;
esac
"""
    )
    docker.chmod(0o755)
    return os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "MOCK_DB": "linkhub-test",
        "DOCKER_CALL_LOG": str(tmp_path / "docker-calls.log"),
        "RESTORE_CAPTURE": str(tmp_path / "restored.sql"),
    }


def test_backup_pipeline_is_validated_and_leaves_no_partial_file(
    tmp_path: Path,
) -> None:
    env = _mock_docker(tmp_path)
    backup_dir = tmp_path / "backups"
    result = subprocess.run(
        [str(BACKUP_SCRIPT)],
        cwd=tmp_path,
        env=env | {"BACKUP_DIR": str(backup_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    backup_path = next(backup_dir.glob("*.sql.gz"))
    with gzip.open(backup_path, "rt") as backup:
        assert backup.read() == "CREATE TABLE restored (id integer);\n"

    failed_dir = tmp_path / "failed-backups"
    failed = subprocess.run(
        [str(BACKUP_SCRIPT)],
        cwd=tmp_path,
        env=env | {"BACKUP_DIR": str(failed_dir), "MOCK_FAIL": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert failed.returncode != 0
    assert not list(failed_dir.glob("*.sql.gz"))
    assert not list(failed_dir.glob("*.tmp.*"))


def test_restore_requires_exact_database_confirmation_and_valid_gzip(
    tmp_path: Path,
) -> None:
    env = _mock_docker(tmp_path)
    backup_path = tmp_path / "backup.sql.gz"
    with gzip.open(backup_path, "wt") as backup:
        backup.write("CREATE TABLE restored (id integer);\n")

    unconfirmed = subprocess.run(
        [str(RESTORE_SCRIPT), str(backup_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert unconfirmed.returncode == 2
    assert "CONFIRM_RESTORE=linkhub-test" in unconfirmed.stderr
    assert not Path(env["RESTORE_CAPTURE"]).exists()

    restored = subprocess.run(
        [str(RESTORE_SCRIPT), str(backup_path)],
        cwd=tmp_path,
        env=env | {"CONFIRM_RESTORE": "linkhub-test"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert restored.returncode == 0, restored.stderr
    assert Path(env["RESTORE_CAPTURE"]).read_text() == (
        "CREATE TABLE restored (id integer);\n"
    )

    calls_before_corrupt_backup = Path(env["DOCKER_CALL_LOG"]).read_text()
    corrupt_path = tmp_path / "corrupt.sql.gz"
    corrupt_path.write_text("not gzip")
    corrupt = subprocess.run(
        [str(RESTORE_SCRIPT), str(corrupt_path)],
        cwd=tmp_path,
        env=env | {"CONFIRM_RESTORE": "linkhub-test"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert corrupt.returncode == 2
    assert "not a valid gzip file" in corrupt.stderr
    assert Path(env["DOCKER_CALL_LOG"]).read_text() == calls_before_corrupt_backup


def test_media_restore_passes_the_compressed_archive_to_the_container(
    tmp_path: Path,
) -> None:
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir()
    docker = binary_dir / "docker"
    docker.write_text(
        """#!/bin/sh
case "$*" in
  *"ps -q api"*) printf 'api-container' ;;
  *"inspect --format"*) printf 'linkhub_media_data' ;;
  *"media_archive restore"*) cat > "$MEDIA_RESTORE_CAPTURE" ;;
  *) exit 99 ;;
esac
"""
    )
    docker.chmod(0o755)
    env = os.environ | {
        "PATH": f"{binary_dir}:{os.environ['PATH']}",
        "CONFIRM_MEDIA_RESTORE": "linkhub_media_data",
        "MEDIA_RESTORE_CAPTURE": str(tmp_path / "restored.tar.gz"),
    }

    backup_path = tmp_path / "backup.tar.gz"
    archive = io.BytesIO()
    payload = b"original-avatar"
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        entry = tarfile.TarInfo("avatars/user.png")
        entry.size = len(payload)
        tar.addfile(entry, io.BytesIO(payload))
    backup_path.write_bytes(archive.getvalue())

    result = subprocess.run(
        [str(RESTORE_MEDIA_SCRIPT), str(backup_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert Path(env["MEDIA_RESTORE_CAPTURE"]).read_bytes() == archive.getvalue()
