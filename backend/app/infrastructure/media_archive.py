"""Create and safely restore archives of the persistent media directory."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from app.core.config import get_settings


def create_archive(media_dir: Path, output: BinaryIO) -> None:
    """Write regular files and directories below ``media_dir`` to a gzip tar."""
    if not media_dir.is_dir() or media_dir.is_symlink():
        raise ValueError(f"Media directory is missing or unsafe: {media_dir}")

    with tarfile.open(fileobj=output, mode="w|gz") as archive:
        for path in sorted(media_dir.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"Media archive does not support symlinks: {path}")
            if not (path.is_dir() or path.is_file()):
                raise ValueError(f"Media archive does not support special files: {path}")
            archive.add(
                path,
                arcname=path.relative_to(media_dir).as_posix(),
                recursive=False,
            )


def restore_archive(source: BinaryIO, media_dir: Path) -> None:
    """Safely overlay archived regular files onto the persistent media directory."""
    media_dir.mkdir(parents=True, exist_ok=True)
    if media_dir.is_symlink() or not media_dir.is_dir():
        raise ValueError(f"Media directory is unsafe: {media_dir}")

    with tempfile.TemporaryFile() as archive_file:
        shutil.copyfileobj(source, archive_file)
        archive_file.seek(0)
        with tarfile.open(fileobj=archive_file, mode="r:gz") as archive:
            members = archive.getmembers()
            paths: set[PurePosixPath] = set()
            for member in members:
                relative_path = _validated_member_path(member)
                if relative_path in paths:
                    raise ValueError(f"Media archive contains duplicate path: {member.name}")
                paths.add(relative_path)
                _validate_destination(media_dir, relative_path, member.isdir())

            with tempfile.TemporaryDirectory(
                prefix=".media-restore-", dir=media_dir
            ) as staging_dir:
                staging_path = Path(staging_dir)
                archive.extractall(staging_path, members=members, filter="data")

                directory_paths = {
                    PurePosixPath(member.name.rstrip("/"))
                    for member in members
                    if member.isdir()
                }
                directories = sorted(directory_paths, key=lambda path: len(path.parts))
                for relative_path in directories:
                    destination = media_dir.joinpath(*relative_path.parts)
                    destination.mkdir(parents=True, exist_ok=True)

                for member in members:
                    if not member.isfile():
                        continue
                    relative_path = PurePosixPath(member.name)
                    destination = media_dir.joinpath(*relative_path.parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(staging_path.joinpath(*relative_path.parts), destination)


def _validated_member_path(member: tarfile.TarInfo) -> PurePosixPath:
    name = member.name.rstrip("/")
    path = PurePosixPath(name)
    if (
        not name
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or not path.parts
    ):
        raise ValueError(f"Media archive contains an unsafe path: {member.name}")
    if not (member.isfile() or member.isdir()):
        raise ValueError(f"Media archive contains an unsupported entry: {member.name}")
    return path


def _validate_destination(
    media_dir: Path, relative_path: PurePosixPath, is_directory: bool
) -> None:
    destination = media_dir.joinpath(*relative_path.parts)
    components = [media_dir, *destination.parents]
    for component in components:
        if component == media_dir:
            continue
        if component.is_symlink() or (component.exists() and not component.is_dir()):
            raise ValueError(f"Media restore would use an unsafe directory: {component}")

    if destination.is_symlink():
        raise ValueError(f"Media restore would overwrite a symlink: {destination}")
    if destination.exists() and (
        (is_directory and not destination.is_dir())
        or (not is_directory and not destination.is_file())
    ):
        raise ValueError(f"Media restore entry conflicts with existing data: {destination}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("backup", "restore"))
    operation = parser.parse_args().operation
    media_dir = Path(get_settings().media_dir)
    try:
        if operation == "backup":
            create_archive(media_dir, sys.stdout.buffer)
            sys.stdout.buffer.flush()
        else:
            restore_archive(sys.stdin.buffer, media_dir)
    except (OSError, tarfile.TarError, ValueError) as exc:
        print(f"Media archive operation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
