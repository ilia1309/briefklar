import json
from datetime import date
from pathlib import Path

import pytest

from briefklar.analyze import analyze_letter
from briefklar.ingest import LetterInput
from briefklar.models import DateKind, RawDate
from briefklar.rules import letter_date_from_header, missing_relative_deadlines, reply_request
from tests.helpers import FakeBackend, make_extraction

LETTERS = Path(__file__).parents[2] / "evals" / "letters"
APPEAL = "Der Einspruch ist innerhalb eines Monats nach Bekanntgabe dieses Bescheids einzulegen."


def test_missed_objection_deadline_is_found():
    [found] = missing_relative_deadlines(f"Guten Tag. {APPEAL}", [], "en")
    assert found.label == "Deadline to object"
    assert found.source_quote == APPEAL
    assert found.relative_rule == "innerhalb eines Monats nach Bekanntgabe"


def test_deadline_the_model_reported_is_not_repeated():
    known = RawDate(
        kind=DateKind.DUE_DATE,
        label="x",
        source_quote="innerhalb eines\nMonats nach Bekanntgabe",
    )
    assert missing_relative_deadlines(APPEAL, [known], "en") == []


def test_senders_own_promise_is_not_a_deadline():
    text = "Wir bearbeiten Ihren Antrag innerhalb von drei Wochen."
    assert missing_relative_deadlines(text, [], "en") == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Bonn, 05.05.2027\nBescheid\nSehr geehrte Frau X", date(2027, 5, 5)),
        ("Bonn, den 5. Mai 2027\nSehr geehrte Frau X", date(2027, 5, 5)),
        ("Zeitraum 01.01.2026 bis 31.12.2026\nSehr geehrte Frau X", None),
        ("Bonn, 05.05.2027", None),
    ],
)
def test_letter_date_from_header(text, expected):
    found = letter_date_from_header(text)
    assert (found[0] if found else None) == expected


@pytest.mark.parametrize(
    ("text", "asked"),
    [
        ("Bitte reichen Sie die Unterlagen bis zum 21.05.2027 ein.", True),
        ("Bitte senden Sie uns die Bescheinigung.", True),
        ("Sie haben Gelegenheit, sich bis zum 20.05.2027 schriftlich zu äußern.", True),
        ("Bitte zahlen Sie den Betrag.", False),
        ("Falls Sie umziehen, teilen Sie uns die neue Adresse mit.", False),
        ("Bitte bringen Sie Ihren Pass zum Termin mit.", False),
    ],
)
def test_reply_request(text, asked):
    assert bool(reply_request(text)) is asked


def test_pipeline_fills_estimate_and_reply_the_model_missed():
    text = f"Bonn, 10.03.2027\nSehr geehrte Frau X,\nBitte reichen Sie den Nachweis ein.\n{APPEAL}"
    llm = FakeBackend(make_extraction(dates=[], reply_needed=False, reply=None))

    result = analyze_letter(LetterInput(images=[b"x"], text=text), "en", llm)

    estimate = next(d for d in result.dates if d.is_estimate)
    assert estimate.date == date(2027, 4, 14)
    assert result.reply is not None


@pytest.mark.parametrize("folder", sorted(LETTERS.iterdir()), ids=lambda p: p.name)
def test_rules_agree_with_the_eval_letters(folder):
    expected = json.loads((folder / "expected.json").read_text())
    text = expected["text"]
    assert bool(reply_request(text)) is expected["reply_needed"]
    assert bool(missing_relative_deadlines(text, [], "en")) is expected["relative"]
    letter_dates = [d["date"] for d in expected["dates"] if d["kind"] == "letter_date"]
    header = letter_date_from_header(text)
    assert [str(header[0])] == letter_dates if header else not letter_dates
