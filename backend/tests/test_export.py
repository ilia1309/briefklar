import datetime as dt
import io

from docx import Document
from pypdf import PdfReader

from briefklar.export import ReplyExport, to_docx, to_pdf

REPLY = ReplyExport(
    text="Betreff: Widerspruch gegen den Bescheid vom 01.02.2027\n\nSehr geehrte Damen und Herren,"
    "\n\nhiermit lege ich Widerspruch ein. " + "Weitere Begründung folgt. " * 30 + "\n\n"
    "Mit freundlichen Grüßen\n[Ihr Name]",
    sender="Max Mustermann\nMusterweg 1\n12345 Musterstadt",
    recipient="Finanzamt Musterstadt\nPostfach 1\n12345 Musterstadt",
    place="Musterstadt",
    date=dt.date(2027, 2, 10),
)


def test_docx_layout():
    paragraphs = [p for p in Document(io.BytesIO(to_docx(REPLY))).paragraphs]
    texts = [p.text for p in paragraphs]

    assert texts[0] == "Max Mustermann · Musterweg 1 · 12345 Musterstadt"
    assert "Musterstadt, 10.02.2027" in texts
    subject = next(p for p in paragraphs if p.text.startswith("Widerspruch gegen"))
    assert subject.runs[0].bold
    assert not any(t.startswith("Betreff") for t in texts)  # DIN 5008: no "Betreff:" label
    assert "Mit freundlichen Grüßen" in texts


def test_pdf_has_umlauts_and_wraps_long_lines():
    text = PdfReader(io.BytesIO(to_pdf(REPLY))).pages[0].extract_text()

    assert "Mit freundlichen Grüßen" in text
    assert "Musterstadt, 10.02.2027" in text
    assert "Betreff" not in text
    assert " ".join(text.split()).count("Weitere Begründung folgt.") == 30  # nothing cut off
    assert max(len(line) for line in text.splitlines()) < 100  # wrapped


def test_defaults_use_placeholders_and_today():
    text = PdfReader(io.BytesIO(to_pdf(ReplyExport(text="Hallo")))).pages[0].extract_text()

    assert "[Ihr Name]" in text
    assert f"[Ort], {dt.date.today():%d.%m.%Y}" in text
