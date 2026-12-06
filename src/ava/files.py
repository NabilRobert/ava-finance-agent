"""Checking and shrinking attached files (A1, phase 4: file types and size).

Images (JPEG, PNG, WebP, HEIC) and PDFs, up to 10 MB. The type is judged from
the file's content, never its name. Images are shrunk to 1600 px on the
longest side as WebP; re-encoding also drops EXIF data such as the location a
photo was taken. PDFs are kept as sent and never opened or rendered in v1.
"""

import io
from dataclasses import dataclass

import pillow_heif
from PIL import Image, UnidentifiedImageError

from ava.metadata.vocabulary import RefusalReason

# Lets Pillow read HEIC, the iPhone's photo format. The library ships partial types.
pillow_heif.register_heif_opener()  # pyright: ignore[reportUnknownMemberType]

MAX_FILE_BYTES = 10 * 1024 * 1024  # Telegram's bot download limit is 20 MB
MAX_FILES_PER_ENTRY = 5  # receipts on one entry (D32); the web's Ask sends at most this many
MAX_IMAGE_SIDE = 1600  # still sharp enough to read the text in v2
WEBP_QUALITY = 80
PDF_MAGIC = b"%PDF-"
ACCEPTED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP", "HEIF"})
PDF = "application/pdf"
WEBP = "image/webp"


class FileRefusedError(Exception):
    def __init__(self, reason: RefusalReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True)
class CheckedFile:
    media_type: str
    content: bytes


def check_file(raw: bytes) -> CheckedFile:
    """Refuses a file that is too big or of another type; says what it is otherwise."""
    if len(raw) > MAX_FILE_BYTES:
        raise FileRefusedError(RefusalReason.FILE_TOO_LARGE)
    if raw.startswith(PDF_MAGIC):
        return CheckedFile(PDF, raw)
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image_format = image.format
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
        raise FileRefusedError(RefusalReason.UNSUPPORTED_FILE_TYPE) from None
    if image_format not in ACCEPTED_IMAGE_FORMATS:
        raise FileRefusedError(RefusalReason.UNSUPPORTED_FILE_TYPE)
    return CheckedFile(f"image/{image_format.lower()}", raw)


def shrink_image(raw: bytes) -> bytes:
    """At most 1600 px on the longest side, as WebP, without EXIF."""
    with Image.open(io.BytesIO(raw)) as image:
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        output = io.BytesIO()
        image.save(output, format="WEBP", quality=WEBP_QUALITY)
    return output.getvalue()
