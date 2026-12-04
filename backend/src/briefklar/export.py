"""Export a reply as .docx or .pdf, laid out roughly like DIN 5008 (form B).

Layout: sender line, recipient address field (45 mm from the top), place and date on the right,
bold subject without the word "Betreff" (DIN 5008 style), then the letter text.
"""

import datetime as dt
import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, Pt
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

FONT_SIZE = 11
LEFT_MM, RIGHT_MM = 25, 20
ADDRESS_TOP_MM = 45
TEXT_TOP_MM = 98


class ReplyExport(BaseModel):
    text: str = Field(min_length=1, max_length=10_000)
    sender: str = Field(default="[Ihr Name]\n[Ihre Adresse]", max_length=300)
    recipient: str = Field(default="[Empfänger]\n[Anschrift]", max_length=300)
    place: str = Field(default="[Ort]", max_length=60)
    date: dt.date | None = None  # default: today


def _split_subject(text: str) -> tuple[str | None, list[str]]:
    lines = text.strip().splitlines()
    if lines and lines[0].lower().startswith("betreff:"):
        return lines[0].split(":", 1)[1].strip(), lines[1:]
    return None, lines


def _place_and_date(reply: ReplyExport) -> str:
    return f"{reply.place}, {(reply.date or dt.date.today()):%d.%m.%Y}"


def to_docx(reply: ReplyExport) -> bytes:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin, section.right_margin = Mm(LEFT_MM), Mm(RIGHT_MM)
    section.top_margin = Mm(20)
    style = document.styles["Normal"]
    style.font.name, style.font.size = "Arial", Pt(FONT_SIZE)
    style.paragraph_format.space_after = Pt(0)

    sender = document.add_paragraph(" · ".join(reply.sender.splitlines()))
    sender.runs[0].font.size = Pt(8)
    sender.paragraph_format.space_after = Pt(42)  # roughly down to the address field
    document.add_paragraph(reply.recipient)
    place = document.add_paragraph(_place_and_date(reply))
    place.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    place.paragraph_format.space_before = Pt(36)
    place.paragraph_format.space_after = Pt(24)

    subject, body = _split_subject(reply.text)
    if subject:
        paragraph = document.add_paragraph()
        paragraph.add_run(subject).bold = True
        paragraph.paragraph_format.space_after = Pt(18)
    for line in body:
        document.add_paragraph(line)

    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _wrap(text: str, width: float, font: str) -> list[str]:
    words, lines, current = text.split(" "), [], ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if stringWidth(candidate, font, FONT_SIZE) <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    return [*lines, current]


def to_pdf(reply: ReplyExport) -> bytes:
    out = io.BytesIO()
    pdf = Canvas(out, pagesize=A4)  # standard fonts use WinAnsi: ä ö ü ß € work
    page_width, page_height = A4
    left, width = LEFT_MM * mm, page_width - (LEFT_MM + RIGHT_MM) * mm
    line_height = FONT_SIZE * 1.35

    pdf.setFont("Helvetica", 8)
    pdf.drawString(
        left, page_height - (ADDRESS_TOP_MM - 5) * mm, " · ".join(reply.sender.splitlines())
    )
    pdf.setFont("Helvetica", FONT_SIZE)
    y = page_height - (ADDRESS_TOP_MM + 5) * mm
    for line in reply.recipient.splitlines():
        pdf.drawString(left, y, line)
        y -= line_height
    pdf.drawRightString(page_width - RIGHT_MM * mm, page_height - 90 * mm, _place_and_date(reply))

    y = page_height - TEXT_TOP_MM * mm
    subject, body = _split_subject(reply.text)
    if subject:
        pdf.setFont("Helvetica-Bold", FONT_SIZE)
        for line in _wrap(subject, width, "Helvetica-Bold"):
            pdf.drawString(left, y, line)
            y -= line_height
        y -= line_height
    pdf.setFont("Helvetica", FONT_SIZE)
    for paragraph in body:
        for line in _wrap(paragraph, width, "Helvetica") if paragraph.strip() else [""]:
            if y < 25 * mm:
                pdf.showPage()
                pdf.setFont("Helvetica", FONT_SIZE)
                y = page_height - 25 * mm
            pdf.drawString(left, y, line)
            y -= line_height
    pdf.save()
    return out.getvalue()
