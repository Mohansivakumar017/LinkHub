import io
import tarfile
from pathlib import Path

import pytest

from app.infrastructure.media_archive import create_archive, restore_archive


def test_media_archive_round_trip_overlays_files_without_deleting_unrelated_data(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source"
    (source / "avatars").mkdir(parents=True)
    (source / "avatars" / "user.png").write_bytes(b"original-avatar")
    archive = io.BytesIO()
    create_archive(source, archive)

    destination = tmp_path / "destination"
    (destination / "avatars").mkdir(parents=True)
    (destination / "avatars" / "user.png").write_bytes(b"changed-avatar")
    (destination / "avatars" / "unrelated.png").write_bytes(b"keep")
    archive.seek(0)
    restore_archive(archive, destination)

    assert (destination / "avatars" / "user.png").read_bytes() == b"original-avatar"
    assert (destination / "avatars" / "unrelated.png").read_bytes() == b"keep"


@pytest.mark.parametrize(
    ("name", "entry_type", "linkname"),
    [
        ("../outside.txt", tarfile.REGTYPE, ""),
        ("avatars/escape", tarfile.SYMTYPE, "../../outside.txt"),
    ],
)
def test_media_restore_rejects_unsafe_entries_before_writing(
    tmp_path: Path,
    name: str,
    entry_type: bytes,
    linkname: str,
) -> None:
    destination = tmp_path / "media"
    destination.mkdir()
    existing = destination / "existing.txt"
    existing.write_text("unchanged")
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        entry = tarfile.TarInfo(name)
        entry.type = entry_type
        entry.linkname = linkname
        if entry_type == tarfile.REGTYPE:
            entry.size = 7
            archive.addfile(entry, io.BytesIO(b"payload"))
        else:
            archive.addfile(entry)
    payload.seek(0)

    with pytest.raises(ValueError, match="unsafe path|unsupported entry"):
        restore_archive(payload, destination)

    assert existing.read_text() == "unchanged"
    assert not (tmp_path / "outside.txt").exists()


def test_media_restore_rejects_existing_symlinked_destination(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "media"
    outside = tmp_path / "outside"
    destination.mkdir()
    outside.mkdir()
    (destination / "avatars").symlink_to(outside, target_is_directory=True)
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        entry = tarfile.TarInfo("avatars/escape.png")
        entry.size = 7
        archive.addfile(entry, io.BytesIO(b"payload"))
    payload.seek(0)

    with pytest.raises(ValueError, match="unsafe directory"):
        restore_archive(payload, destination)

    assert not (outside / "escape.png").exists()
