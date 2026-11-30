"""Decode and normalize user-supplied profile photos."""

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_AVATAR_UPLOAD = 2 * 1024 * 1024
AVATAR_PIXELS = (256, 256)
MAX_SOURCE_PIXELS = 12_000_000
FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG"}


def normalize_avatar(source: bytes, media_type: str) -> bytes:
    try:
        with Image.open(BytesIO(source), formats=[FORMATS[media_type]]) as picture:
            if (
                picture.width * picture.height > MAX_SOURCE_PIXELS
                or getattr(picture, "n_frames", 1) != 1
            ):
                raise ValueError("Image exceeds profile photo limits.")
            picture.verify()
        with Image.open(BytesIO(source), formats=[FORMATS[media_type]]) as picture:
            oriented = ImageOps.exif_transpose(picture)
            square = ImageOps.fit(oriented.convert("RGB"), AVATAR_PIXELS)
            output = BytesIO()
            square.save(output, format="JPEG", quality=85)
            return output.getvalue()
    except UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, KeyError:
        raise ValueError("Invalid profile photo.") from None
