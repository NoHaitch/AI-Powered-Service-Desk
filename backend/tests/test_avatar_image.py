from io import BytesIO

import pytest
from PIL import Image

from app.identity.avatar_image import normalize_avatar


def test_normalized_photo_strips_uploaded_metadata() -> None:
    source = BytesIO()
    exif = Image.Exif()
    exif[0x010E] = "Synthetic camera metadata"
    Image.new("RGB", (700, 400), color="navy").save(source, format="JPEG", exif=exif)
    with Image.open(BytesIO(normalize_avatar(source.getvalue(), "image/jpeg"))) as result:
        assert result.size == (256, 256)
        assert result.format == "JPEG"
        assert not result.getexif()
    with pytest.raises(ValueError):
        normalize_avatar(source.getvalue(), "image/png")
