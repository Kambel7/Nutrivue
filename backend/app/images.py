"""Image validation and compression (Pillow)."""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
AI_MAX_SIDE = 1024       # sent to the vision model
STORED_MAX_SIDE = 640    # kept in the journal
MIN_SIDE = 64

# Refuse "decompression bombs" (small files that expand to huge images) before
# decoding them: a 1024 px analysis never needs more than this.
MAX_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class InvalidImage(Exception):
    """The uploaded file is not a usable photo."""


def _load(data: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise InvalidImage("Image trop grande (maximum 40 mégapixels).")
            probe.verify()
        image = Image.open(io.BytesIO(data))
        if image.format not in ALLOWED_FORMATS:
            raise InvalidImage("Format non pris en charge. Utilisez une photo JPEG, PNG ou WebP.")
        image.load()
    except InvalidImage:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidImage("Ce fichier n'est pas une image valide.") from exc
    image = ImageOps.exif_transpose(image)  # respect the phone's orientation
    if min(image.size) < MIN_SIDE:
        raise InvalidImage("Image trop petite pour être analysée.")
    return image.convert("RGB")


def _jpeg(image: Image.Image, max_side: int, quality: int) -> bytes:
    copy = image.copy()
    copy.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def prepare(data: bytes) -> tuple[bytes, bytes]:
    """Validate an upload and return (jpeg for the AI, smaller jpeg to store)."""
    image = _load(data)
    return _jpeg(image, AI_MAX_SIDE, 85), _jpeg(image, STORED_MAX_SIDE, 72)
