"""Staged uploads: where an uploaded file waits between the API and the worker.

The stored file name is derived from the job ID. The user's file name is display data and
never touches the file system. Files are created exclusively (never overwritten),
readable only by the service user, and removed when the job finishes. The upload
directory must be private to the service user. Note: Starlette has already spooled the
multipart body to a temporary file before ``stage`` copies it here.
"""

import hashlib
import os
import uuid
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

import anyio
from fastapi import UploadFile

from pulse.errors import PulseError
from pulse.modules.ingestion.sources import SNIFF_BYTES

CHUNK = 1 << 20


class UploadTooLargeError(PulseError):
    status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    title = "Upload too large"
    code = "upload-too-large"


@dataclass(frozen=True)
class StagedUpload:
    path: Path
    size: int
    sha256: str
    head: bytes


def staged_path(upload_dir: Path, job_id: uuid.UUID) -> Path:
    return upload_dir / f"{job_id}.upload"


def _private_directory(directory: Path) -> None:
    """Create the upload directory, or refuse one that others could read or write."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        msg = f"upload directory {directory} must be owned by this user with mode 0700"
        raise PermissionError(msg)


async def stage(upload: UploadFile, destination: Path, max_bytes: int) -> StagedUpload:
    _private_directory(destination.parent)
    digest = hashlib.sha256()
    head = b""
    size = 0
    # Exclusive creation, owner-only permissions; writes run off the event loop.
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        async with anyio.wrap_file(os.fdopen(descriptor, "wb")) as out:
            while chunk := await upload.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLargeError(f"The upload exceeds the limit of {max_bytes} bytes.")
                if len(head) < SNIFF_BYTES:
                    head += chunk[: SNIFF_BYTES - len(head)]
                digest.update(chunk)
                await out.write(chunk)
    except BaseException:
        await anyio.Path(destination).unlink(missing_ok=True)
        raise
    return StagedUpload(destination, size, digest.hexdigest(), head)


def remove(path: Path) -> None:
    path.unlink(missing_ok=True)


def display_name(filename: str | None) -> str:
    """A safe display name: the base name only, control characters removed, bounded."""
    base = (filename or "upload").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(char for char in base if char.isprintable()).strip()
    return (cleaned or "upload")[:255]
