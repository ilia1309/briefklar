"""Test helpers: a fake LLM and tiny generated files (no real letters)."""

import io
from collections.abc import Callable
from dataclasses import dataclass, field

from PIL import Image

from briefklar.ingest import LetterInput
from briefklar.llm import LLMResult
from briefklar.models import LetterExtraction, ReplyDraft

SAMPLE_EXTRACTION = {
    "sender": {
        "name": "ARD ZDF Deutschlandradio Beitragsservice",
        "category": "beitragsservice",
        "letter_type": "payment reminder",
        "reference_number": "123 456 789",
    },
    "summary": "You have not paid the broadcasting fee. Please pay 55.08 EUR.",
    "action_items": [{"text": "Pay 55.08 EUR by 15 March 2027."}],
    "dates": [
        {
            "kind": "letter_date",
            "label": "Letter date",
            "date": "2027-03-01",
            "source_quote": "Köln, 01.03.2027",
        },
        {
            "kind": "due_date",
            "label": "Payment deadline",
            "date": "2027-03-15",
            "source_quote": "Bitte zahlen Sie bis zum 15.03.2027.",
        },
    ],
    "urgency": {"level": "high", "reason": "A late fee may follow."},
    "money": [{"amount": "55.08", "currency": "EUR", "purpose": "Broadcasting fee"}],
    "reply_needed": True,
    "reply": {
        "german_text": "Betreff: [Beitragsnummer]\n\nSehr geehrte Damen und Herren,\n...\n"
        "Mit freundlichen Grüßen\n[Ihr Name]",
        "translation": "Subject: ...",
    },
    "glossary": [{"term": "Beitragsservice", "explanation": "Office that collects the fee."}],
}
SAMPLE_TEXT = (
    "Köln, 01.03.2027\nZahlungserinnerung\nBitte zahlen Sie bis zum 15.03.2027.\n"
    "Offener Betrag: 55,08 Euro"
)


def make_extraction(**overrides: object) -> LetterExtraction:
    return LetterExtraction.model_validate({**SAMPLE_EXTRACTION, **overrides})


@dataclass
class FakeBackend:
    """Returns a fixed extraction and records the prompts it received."""

    extraction: LetterExtraction = field(default_factory=make_extraction)
    prompts: list[str] = field(default_factory=list)
    letters: list[LetterInput] = field(default_factory=list)
    translated: list[list[str]] = field(default_factory=list)
    translation: Callable[[str], str] = lambda text: f"ქართულად: {text}"

    def extract(self, prompt: str, letter: LetterInput) -> LLMResult:
        self.prompts.append(prompt)
        self.letters.append(letter)
        return LLMResult(self.extraction, model="fake", input_tokens=100, output_tokens=50)

    def translate(self, texts: list[str], language: str, temperature: float = 0) -> list[str]:
        self.translated.append(texts)
        return [self.translation(text) for text in texts]

    def draft_reply(self, prompt: str) -> ReplyDraft:
        self.prompts.append(prompt)
        return ReplyDraft(
            german_text="Betreff: Widerspruch\n\nSehr geehrte Damen und Herren,\n\n"
            "hiermit lege ich Widerspruch ein.\n\nMit freundlichen Grüßen\n[Ihr Name]",
            translation="Subject: Objection\n\nI hereby object.\n\n[Your name]",
        )


def make_image(width: int = 3000, height: int = 2000, fmt: str = "JPEG") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(out, format=fmt)
    return out.getvalue()


def make_text_pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF with a real text layer (Helvetica, one line per page)."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>")
    font_id = 3 + 2 * len(pages)
    for i, text in enumerate(pages):
        content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
        )
        objects.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out
