import io

import pytest
from PIL import Image

from briefklar.ingest import MAX_LONG_EDGE_PX, FileKind, IngestError, detect_kind, load_letter
from tests.helpers import make_image, make_text_pdf

LONG_LINE = "Sehr geehrte Damen und Herren, bitte zahlen Sie den offenen Betrag bis zum 15.03.2027."


@pytest.mark.parametrize(
    ("data", "kind"),
    [
        (b"%PDF-1.7 ...", FileKind.PDF),
        (b"\xff\xd8\xff\xe0 ...", FileKind.JPEG),
        (b"\x89PNG\r\n\x1a\n ...", FileKind.PNG),
        (b"\x00\x00\x00\x18ftypheic ...", FileKind.HEIC),
    ],
)
def test_detect_kind_by_magic_bytes(data, kind):
    assert detect_kind(data) is kind


def test_detect_kind_rejects_other_files():
    with pytest.raises(IngestError, match="Unsupported file type"):
        detect_kind(b"PK\x03\x04 a zip file")


def test_photos_are_shrunk_and_converted_to_jpeg():
    letter = load_letter([make_image(4000, 3000, "PNG"), make_image()], max_pages=5)

    assert letter.page_count == 2
    assert letter.text is None
    with Image.open(io.BytesIO(letter.images[0])) as image:
        assert image.format == "JPEG"
        assert max(image.size) == MAX_LONG_EDGE_PX


def test_too_many_photos_are_rejected():
    with pytest.raises(IngestError, match="limit is 2"):
        load_letter([make_image()] * 3, max_pages=2)


def test_pdf_and_photos_cannot_be_mixed():
    with pytest.raises(IngestError, match="not both"):
        load_letter([make_text_pdf([LONG_LINE]), make_image()], max_pages=5)


def test_digital_pdf_keeps_text_layer_and_renders_pages():
    letter = load_letter([make_text_pdf([LONG_LINE, LONG_LINE])], max_pages=5)

    assert letter.page_count == 2
    assert letter.text is not None
    assert "15.03.2027" in letter.text


def test_pdf_with_too_little_text_counts_as_scan():
    letter = load_letter([make_text_pdf(["x"])], max_pages=5)

    assert letter.page_count == 1
    assert letter.text is None


def test_pdf_page_limit():
    with pytest.raises(IngestError, match="3 pages; the limit is 2"):
        load_letter([make_text_pdf([LONG_LINE] * 3)], max_pages=2)


def test_broken_image_gives_friendly_error():
    with pytest.raises(IngestError, match="could not be read"):
        load_letter([b"\xff\xd8\xff garbage"], max_pages=5)
