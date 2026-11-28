"""Image normalisation: fix rotation, strip metadata (incl. GPS), resize, thumbnail. Originals are never modified."""
from __future__ import annotations

import base64
import hashlib
import io
from pathlib import Path

from PIL import Image, ImageOps

try:  # iPhone HEIC uploads
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

from backend.core.config import get_settings

STORED_MAX, THUMB_MAX, MODEL_MAX = 1280, 400, 768
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}


def file_hash(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:16]


def _open_rgb(src) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(src)).convert("RGB")


def ingest(data: bytes, prefix: str) -> tuple[str, str]:
    """Store a cleaned copy + thumbnail. Returns (hash, file name). Saving fresh drops EXIF/GPS."""
    s = get_settings()
    h = file_hash(data)
    name = f"{prefix}_{h}.jpg"
    im = _open_rgb(io.BytesIO(data))
    big = im.copy()
    big.thumbnail((STORED_MAX, STORED_MAX))
    big.save(s.paths.images / name, "JPEG", quality=88)
    small = im.copy()
    small.thumbnail((THUMB_MAX, THUMB_MAX))
    small.save(s.paths.thumbs / name, "JPEG", quality=82)
    return h, name


def path_of(name: str) -> Path:
    return get_settings().paths.images / name


def for_model(name: str) -> str:
    im = _open_rgb(path_of(name))
    im.thumbnail((MODEL_MAX, MODEL_MAX))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def delete_files(name: str | None) -> None:
    if not name:
        return
    s = get_settings()
    for d in (s.paths.images, s.paths.thumbs):
        (Path(d) / name).unlink(missing_ok=True)
