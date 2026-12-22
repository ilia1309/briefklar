"""Render the synthetic letters in letters_spec.py into evals/letters/<id>/
and the held-out ones in holdout_spec.py into evals/letters_holdout/<id>/.

Writes per letter: letter.pdf (digital, with text layer), photo.jpg (simulated phone photo),
expected.json. Run: uv run --project backend python evals/render.py
"""

import json
import random
from pathlib import Path

from holdout_spec import HOLDOUT
from letters_spec import LETTERS, Letter
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from world_spec import WORLD, WORLD_HOLDOUT, WorldLetter

EVALS = Path(__file__).parent
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
FOOTER = "Synthetic test letter (BriefKlar evals)"


def pdf_bytes(text: str) -> bytes:
    """One A4 page, Helvetica with WinAnsi encoding (covers ä ö ü ß € §)."""

    def escape(line: str) -> bytes:
        raw = line.encode("cp1252")
        return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")

    lines = [*text.splitlines(), "", FOOTER]
    content = b"BT /F1 10 Tf 14 TL 60 790 Td\n"
    content += b"".join(b"(" + escape(line) + b") Tj T*\n" for line in lines)
    content += b"ET"

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>"
        ),
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (
        len(objects) + 1,
        xref,
    )
    return out


def clean_page(text: str) -> Image.Image:
    page = Image.new("RGB", (1240, 1754), "white")  # A4 at 150 dpi
    draw = ImageDraw.Draw(page)
    draw.multiline_text((90, 110), text, font=ImageFont.truetype(FONT, 23), fill="black", spacing=9)
    draw.text((90, 1690), FOOTER, font=ImageFont.truetype(FONT, 16), fill="gray")
    return page


def phone_photo(page: Image.Image, rng: random.Random) -> Image.Image:
    """Make a clean page look like a phone photo: tilt, uneven light, blur, noise."""
    photo = page.rotate(
        rng.uniform(-3, 3), expand=True, fillcolor=(90, 80, 70), resample=Image.BICUBIC
    )
    width, height = photo.size
    shade = Image.linear_gradient("L").resize((width, height)).rotate(rng.choice([0, 90, 180, 270]))
    shade = shade.point(lambda v: 255 - int(v * rng.uniform(0.25, 0.4)))
    photo = Image.composite(photo, Image.new("RGB", photo.size, (40, 40, 40)), shade)
    photo = photo.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 0.9)))
    photo = ImageEnhance.Color(photo).enhance(0.8)
    noise = Image.effect_noise(photo.size, 12).convert("RGB")
    return Image.blend(photo, noise, 0.06)


def render(letter: Letter, rng: random.Random, out_dir: Path) -> None:
    folder = out_dir / letter.id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "letter.pdf").write_bytes(pdf_bytes(letter.text))
    phone_photo(clean_page(letter.text), rng).save(folder / "photo.jpg", quality=70)
    expected = {
        "category": letter.category,
        "dates": [{"kind": kind, "date": day} for kind, day in letter.dates],
        "relative": letter.relative,
        "amounts": letter.amounts,
        "reply_needed": letter.reply_needed,
        "actions": letter.actions,
        "forbidden_dates": letter.forbidden_dates,
        "text": letter.text,
    }
    if isinstance(letter, WorldLetter):
        expected |= {"language": letter.language, "ambiguous": letter.ambiguous}
    (folder / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2))


def main() -> None:
    sets = {
        "letters": LETTERS,
        "letters_holdout": HOLDOUT,
        "letters_world": WORLD,
        "letters_world_holdout": WORLD_HOLDOUT,
    }
    for name, letters in sets.items():
        rng = random.Random(42)  # same photos on every run
        for letter in letters:
            render(letter, rng, EVALS / name)
        print(f"rendered {len(letters)} letters into {EVALS / name}")


if __name__ == "__main__":
    main()
