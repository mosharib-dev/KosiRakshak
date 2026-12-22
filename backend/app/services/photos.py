"""Incident photo intake.

- Type is decided from the file's own bytes (Pillow), never from the client's filename or MIME header.
- The image is re-encoded, which drops EXIF metadata. Phone photos often carry GPS coordinates of the
  reporter's location, and those must not be published or stored by accident.
- Stored under a random name inside the upload directory. The client filename is never used.
"""
from __future__ import annotations

import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.core.config import settings

ALLOWED_FORMATS = {
    "JPEG": ("image/jpeg", ".jpg", {"quality": 88}),
    "PNG": ("image/png", ".png", {"optimize": True}),
    "WEBP": ("image/webp", ".webp", {"quality": 85}),
}
MAX_PIXELS = 25_000_000  # guards against decompression bombs


class PhotoError(ValueError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass
class StoredPhoto:
    file_path: str  # relative to the upload directory
    content_type: str
    size_bytes: int


def upload_root() -> Path:
    return Path(settings.upload_dir).resolve()


def sanitize(raw: bytes) -> tuple[bytes, str, str]:
    """Return (clean_bytes, content_type, extension) or raise PhotoError."""
    if not raw:
        raise PhotoError(422, "An uploaded photo is empty")
    if len(raw) > settings.photo_max_mb * 1024 * 1024:
        raise PhotoError(413, f"Each photo must be at most {settings.photo_max_mb} MB")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = probe.format
            width, height = probe.size
            probe.verify()  # detects truncated/corrupt files
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise PhotoError(422, "The file is not a valid JPEG, PNG or WebP image")
    if fmt not in ALLOWED_FORMATS:
        raise PhotoError(422, "Only JPEG, PNG or WebP photos are accepted")
    if width * height > MAX_PIXELS:
        raise PhotoError(422, "Photo dimensions are too large")

    content_type, ext, save_kwargs = ALLOWED_FORMATS[fmt]
    with Image.open(io.BytesIO(raw)) as img:
        img.load()
        if fmt == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        out = io.BytesIO()
        # A fresh save from pixel data only: no info/exif dictionary is passed, so metadata is dropped.
        img.save(out, format=fmt, **save_kwargs)
    return out.getvalue(), content_type, ext


def store(raw: bytes, incident_id: uuid.UUID) -> StoredPhoto:
    clean, content_type, ext = sanitize(raw)
    return store_clean(clean, content_type, ext, incident_id)


def store_clean(clean: bytes, content_type: str, ext: str, incident_id: uuid.UUID) -> StoredPhoto:
    """Write already-sanitised bytes under a random name."""
    rel_dir = Path("incidents") / str(incident_id)
    name = uuid.uuid4().hex + ext
    root = upload_root()
    target_dir = root / rel_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / name).write_bytes(clean)
    return StoredPhoto(file_path=str(rel_dir / name), content_type=content_type, size_bytes=len(clean))


def resolve(rel_path: str) -> Path:
    """Resolve a stored relative path, refusing anything that escapes the upload directory."""
    root = upload_root()
    target = (root / rel_path).resolve()
    if root not in target.parents:
        raise PhotoError(404, "Photo not found")
    return target


def remove_files(paths: list[str]) -> None:
    for rel in paths:
        try:
            resolve(rel).unlink(missing_ok=True)
        except (OSError, PhotoError):
            pass
