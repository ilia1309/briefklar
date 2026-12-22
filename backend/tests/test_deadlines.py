from datetime import date

import pytest

from briefklar.config import SUPPORTED_LANGUAGES
from briefklar.deadlines import (
    add_months,
    check_dates,
    dates_in_text,
    estimate_relative_deadline,
    next_working_day,
    quote_in_text,
)
from briefklar.models import DateKind, RawDate


def raw(kind: DateKind, quote: str, day: date | None = None, rule: str | None = None) -> RawDate:
    return RawDate(kind=kind, label="x", date=day, source_quote=quote, relative_rule=rule)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bis zum 15.03.2027 zahlen", [date(2027, 3, 15)]),
        ("am 5.3.27 um 10 Uhr", [date(2027, 3, 5)]),
        ("Termin: 7. März 2027", [date(2027, 3, 7)]),
        ("vom 01.02.2027 bis 28.02.2027", [date(2027, 2, 1), date(2027, 2, 28)]),
        ("am 31.02.2027", []),  # impossible date
        ("innerhalb eines Monats", []),
    ],
)
def test_dates_in_text(text, expected):
    assert dates_in_text(text) == expected


def test_quote_in_text_tolerates_spacing_but_not_inventions():
    text = "Bitte zahlen  Sie\nbis zum 15.03.2027 den Betrag."
    assert quote_in_text("Bitte zahlen Sie bis zum 15.03.2027", text)
    assert not quote_in_text("Bitte zahlen Sie bis zum 30.04.2027 an das Finanzamt", text)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2027, 11, 15), 3) == date(2028, 2, 15)


def test_weekend_moves_to_monday():
    assert next_working_day(date(2027, 3, 13)) == date(2027, 3, 15)  # Saturday -> Monday
    assert next_working_day(date(2027, 3, 16)) == date(2027, 3, 16)  # Tuesday stays


def test_relative_deadline_one_month_after_delivery():
    # Letter 01.03.2027 + 4 days delivery = 05.03.2027 + 1 month = 05.04.2027 (Monday)
    deadline, calculation = estimate_relative_deadline(
        "innerhalb eines Monats nach Bekanntgabe", date(2027, 3, 1)
    )
    assert deadline == date(2027, 4, 5)
    assert "+ 4 day(s)" in calculation


def test_relative_deadline_in_days_moves_off_weekend():
    # 01.03.2027 + 4 = 05.03. + 14 days = 19.03.2027 (Friday)
    deadline, _ = estimate_relative_deadline("binnen 14 Tagen", date(2027, 3, 1))
    assert deadline == date(2027, 3, 19)
    # 01.03.2027 + 4 = 05.03. + 2 weeks + ... : 20.03.2027 is a Saturday -> 22.03.
    deadline, calculation = estimate_relative_deadline("innerhalb von 15 Tagen", date(2027, 3, 1))
    assert deadline == date(2027, 3, 22)
    assert "weekend" in calculation


def test_unknown_relative_rule_is_not_guessed():
    assert estimate_relative_deadline("so bald wie möglich", date(2027, 3, 1)) is None


def test_check_dates_drops_date_not_in_its_quote():
    dates, dropped = check_dates(
        [raw(DateKind.DUE_DATE, "zahlbar bis 15.03.2027", date(2027, 3, 16))], letter_text=None
    )
    assert dates == []
    assert dropped == 1


def test_check_dates_drops_quote_not_in_letter():
    letter = "Köln, 01.03.2027. Bitte zahlen Sie bis zum 15.03.2027."
    dates, dropped = check_dates(
        [
            raw(DateKind.DUE_DATE, "Bitte zahlen Sie bis zum 15.03.2027", date(2027, 3, 15)),
            raw(DateKind.APPOINTMENT, "Ihr Termin am 20.03.2027", date(2027, 3, 20)),
        ],
        letter_text=letter,
    )
    assert [d.date for d in dates] == [date(2027, 3, 15)]
    assert dropped == 1


def test_check_dates_estimates_relative_deadline_from_letter_date():
    dates, dropped = check_dates(
        [
            raw(DateKind.LETTER_DATE, "Bonn, 01.03.2027", date(2027, 3, 1)),
            raw(
                DateKind.DUE_DATE,
                "Widerspruch innerhalb eines Monats nach Bekanntgabe",
                rule="innerhalb eines Monats nach Bekanntgabe",
            ),
        ],
        letter_text=None,
    )
    deadline = dates[1]
    assert dropped == 0
    assert deadline.date == date(2027, 4, 5)
    assert deadline.is_estimate
    assert deadline.calculation


def test_check_dates_keeps_undated_items_without_inventing_a_date():
    dates, _ = check_dates([raw(DateKind.DUE_DATE, "so bald wie möglich")], letter_text=None)
    assert dates[0].date is None
    assert not dates[0].is_estimate


@pytest.mark.parametrize("rule", [None, "within one week after receipt"])
def test_relative_deadline_is_calculated_from_the_quote_when_the_rule_is_unusable(rule):
    dates, _ = check_dates(
        [
            raw(DateKind.LETTER_DATE, "Musterstadt, 01.03.2027", date(2027, 3, 1)),
            raw(DateKind.DUE_DATE, "binnen einer\nWoche ab Zugang dieses Schreibens", rule=rule),
            raw(DateKind.OTHER, "Wir antworten Ihnen innerhalb von 3 Tagen."),
        ],
        None,
    )
    assert dates[1].date == date(2027, 3, 12)
    assert dates[1].is_estimate
    assert dates[2].date is None  # the sender's own promise is not the reader's deadline


@pytest.mark.parametrize("lang", SUPPORTED_LANGUAGES)
def test_calculation_is_written_in_the_readers_language(lang):
    words = SUPPORTED_LANGUAGES[lang].deadline_words
    _, text = estimate_relative_deadline("innerhalb eines Monats", date(2027, 3, 10), words)
    assert text.startswith(words.letter_date) and f"+ 1 {words.month} = 14.04.2027" in text
    assert lang == "en" or "letter date" not in text
