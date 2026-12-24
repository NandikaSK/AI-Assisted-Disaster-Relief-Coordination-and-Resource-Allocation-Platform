"""Decode and re-encode request photos before storing them outside static assets."""

from pathlib import Path
from uuid import uuid4

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError


class InvalidPhoto(ValueError):
    """Photo validation failed before the request was saved."""


def save_photo(upload):
    if not upload or not upload.filename:
        return None
    try:
        with Image.open(upload.stream, formats=["JPEG", "PNG"]) as source:
            if source.width * source.height > 12_000_000 or getattr(source, "n_frames", 1) != 1:
                raise InvalidPhoto("Choose a single photo of up to 12 megapixels.")
            photo = ImageOps.exif_transpose(source).convert("RGB")
            photo.thumbnail((2400, 2400))
            photo.info.clear()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidPhoto("Choose a readable JPEG or PNG photo.") from exc
    path = Path(current_app.config["UPLOAD_FOLDER"]) / f"{uuid4().hex}.jpg"
    try:
        photo.save(path, "JPEG", quality=85)
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path
