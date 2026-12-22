"""File checks: what is accepted, how images are shrunk, what is refused."""

import io

import pytest
from PIL import Image

from ava.entries.files import (
    MAX_FILE_BYTES,
    MAX_IMAGE_SIDE,
    PDF,
    FileRefusedError,
    check_file,
    shrink_image,
)
from ava.metadata.vocabulary import RefusalReason
from tests.support.ava_client import jpeg


def test_a_pdf_is_kept_as_sent() -> None:
    pdf = b"%PDF-1.7 a bill"
    checked = check_file(pdf)
    assert (checked.media_type, checked.content) == (PDF, pdf)


def test_a_photo_is_shrunk_to_1600_pixels_as_webp() -> None:
    with Image.open(io.BytesIO(shrink_image(jpeg(3000, 2000)))) as image:
        assert image.format == "WEBP"
        assert max(image.size) == MAX_IMAGE_SIDE


def test_shrinking_drops_the_photo_location() -> None:
    exif = Image.Exif()
    exif[0x8825] = {2: (6.0, 10.0, 0.0)}  # GPS latitude
    output = io.BytesIO()
    Image.new("RGB", (100, 100)).save(output, format="JPEG", exif=exif)
    with Image.open(io.BytesIO(shrink_image(output.getvalue()))) as image:
        assert not image.getexif()


def test_a_text_file_named_like_a_photo_is_refused() -> None:
    with pytest.raises(FileRefusedError) as refusal:
        check_file(b"not really a jpeg")
    assert refusal.value.reason == RefusalReason.UNSUPPORTED_FILE_TYPE


def test_a_file_over_10_mb_is_refused() -> None:
    with pytest.raises(FileRefusedError) as refusal:
        check_file(b"%PDF-" + b"0" * MAX_FILE_BYTES)
    assert refusal.value.reason == RefusalReason.FILE_TOO_LARGE


def cut_off_jpeg() -> bytes:
    """A photo whose upload stopped part way: its header is whole, its pixels aren't."""
    output = io.BytesIO()
    Image.effect_noise((800, 800), 64).convert("RGB").save(output, format="JPEG")
    return output.getvalue()[:4000]


def test_a_cut_off_photo_is_refused_when_it_s_shrunk() -> None:
    check_file(cut_off_jpeg())  # the header alone passes
    with pytest.raises(FileRefusedError) as refusal:
        shrink_image(cut_off_jpeg())
    assert refusal.value.reason == RefusalReason.UNSUPPORTED_FILE_TYPE


def test_an_upright_phone_photo_is_kept_upright() -> None:
    sensor = Image.new("RGB", (400, 300), "white")  # the camera's landscape sensor
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: shown turned 90 degrees, a portrait receipt
    output = io.BytesIO()
    sensor.save(output, format="JPEG", exif=exif.tobytes())
    with Image.open(io.BytesIO(shrink_image(output.getvalue()))) as kept:
        assert kept.size == (300, 400)
