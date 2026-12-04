"""Render one SYNTHETIC letter as a PNG for the Phase 1 smoke test.

All names, numbers and the IBAN (the standard example IBAN) are fake.
Run: uv run --project backend python evals/make_sample_letter.py
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
OUT = Path(__file__).parent / "letters" / "beitragsservice_reminder" / "letter.png"

LETTER = """\
ARD ZDF Deutschlandradio Beitragsservice · 50656 Köln

Frau
Nino Beridze
Musterstraße 12
53111 Bonn
                                                                     Köln, 01.03.2027
Beitragsnummer: 987 654 321

Zahlungserinnerung

Sehr geehrte Frau Beridze,

für den Zeitraum 01.10.2026 bis 31.12.2026 ist der Rundfunkbeitrag in Höhe von
55,08 Euro noch nicht bei uns eingegangen.

Bitte überweisen Sie den offenen Betrag bis zum 15.03.2027 auf das unten genannte
Konto. Geben Sie als Verwendungszweck Ihre Beitragsnummer an.

Geht die Zahlung nicht fristgerecht ein, müssen wir die rückständigen Beiträge durch
einen Festsetzungsbescheid festsetzen. Dabei wird ein Säumniszuschlag von 8,00 Euro
fällig.

Wenn Sie BAföG erhalten, können Sie eine Befreiung von der Beitragspflicht beantragen.

Mit freundlichen Grüßen
Ihr Beitragsservice

Bankverbindung: IBAN DE89 3704 0044 0532 0130 00 · Verwendungszweck: 987654321
"""


def main() -> None:
    image = Image.new("RGB", (1240, 1754), "white")  # A4 at 150 dpi
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 24)
    draw.multiline_text((90, 110), LETTER, font=font, fill="black", spacing=10)
    small = ImageFont.truetype(FONT, 16)
    draw.text((90, 1690), "Synthetic test letter (BriefKlar evals)", font=small, fill="gray")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
