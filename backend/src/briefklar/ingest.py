"""Turn uploaded files (photos, PDFs) into model-ready input: JPEG pages + optional text."""

import io
from dataclasses import dataclass, field
from enum import StrEnum

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from pypdf import PdfReader

register_heif_opener()  # lets Pillow open HEIC photos from iPhones

MAX_LONG_EDGE_PX = 1500
JPEG_QUALITY = 85
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}
# A digital PDF page usually has hundreds of characters; less means a scan.
_MIN_TEXT_CHARS_PER_PAGE = 50


class FileKind(StrEnum):
    JPEG = "jpeg"
    PNG = "png"
    HEIC = "heic"
    PDF = "pdf"


class IngestError(ValueError):
    """The input can't be used. The message is safe to show to the user."""


@dataclass(frozen=True)
class LetterInput:
    """One letter, ready for the LLM."""

    images: list[bytes] = field(default_factory=list)  # JPEG bytes, one per page/photo
    text: str | None = None  # text layer of digital PDFs, None for photos/scans

    @property
    def page_count(self) -> int:
        return len(self.images)


def detect_kind(data: bytes) -> FileKind:
    """Detect the file type from its first bytes (never trust the file extension)."""
    if data.startswith(b"%PDF-"):
        return FileKind.PDF
    if data.startswith(b"\xff\xd8\xff"):
        return FileKind.JPEG
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return FileKind.PNG
    if data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        return FileKind.HEIC
    raise IngestError("Unsupported file type. Please upload a JPG, PNG, HEIC or PDF.")


def normalize_image(image: Image.Image) -> bytes:
    """Fix rotation, shrink to MAX_LONG_EDGE_PX, return JPEG bytes."""
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")
    image.thumbnail((MAX_LONG_EDGE_PX, MAX_LONG_EDGE_PX))
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return out.getvalue()


def _load_image(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as image:
            return normalize_image(image)
    except (OSError, Image.DecompressionBombError) as exc:
        raise IngestError("The image could not be read. Please try another photo.") from exc


def _load_pdf(data: bytes, max_pages: int) -> LetterInput:
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise IngestError("The PDF could not be read. Is it password protected?") from exc

    if len(pdf) > max_pages:
        raise IngestError(f"The PDF has {len(pdf)} pages; the limit is {max_pages}.")

    images = []
    for page in pdf:
        width, height = page.get_size()
        scale = MAX_LONG_EDGE_PX / max(width, height)
        images.append(normalize_image(page.render(scale=scale).to_pil()))

    texts = [page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages]
    text = "\n\n".join(t.strip() for t in texts)
    has_text_layer = len(text) >= _MIN_TEXT_CHARS_PER_PAGE * len(images)
    return LetterInput(images=images, text=text if has_text_layer else None)


def load_letter(files: list[bytes], max_pages: int) -> LetterInput:
    """Load one letter from either one PDF or one or more photos (one photo per page)."""
    if not files:
        raise IngestError("No file was uploaded.")

    kinds = [detect_kind(data) for data in files]
    if FileKind.PDF in kinds:
        if len(files) > 1:
            raise IngestError("Please upload either one PDF or photos, not both.")
        return _load_pdf(files[0], max_pages)

    if len(files) > max_pages:
        raise IngestError(f"You uploaded {len(files)} photos; the limit is {max_pages}.")
    return LetterInput(images=[_load_image(data) for data in files])
