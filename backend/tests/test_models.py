from decimal import Decimal

import pytest

from briefklar.models import LetterExtraction, MoneyItem
from tests.helpers import make_extraction


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("55,08", "55.08"),
        ("1.234,56 €", "1234.56"),
        ("8,00 EUR", "8.00"),
        ("49,99 Euro", "49.99"),
        ("55.08", "55.08"),
        (12.5, "12.5"),
    ],
)
def test_amount_accepts_german_and_plain_formats(raw, expected):
    assert MoneyItem(amount=raw, purpose="x").amount == Decimal(expected)


def test_amount_rejects_text():
    with pytest.raises(ValueError):
        MoneyItem(amount="fünfzig", purpose="x")


def test_payment_details_listed_as_money_are_not_amounts():
    data = make_extraction().model_dump(mode="json")
    data["money"] = [
        {"amount": "63,08", "purpose": "total", "source_quote": "beträgt 63,08 Euro."},
        {"amount": "456789123", "purpose": "ref", "source_quote": "Verwendungszweck: 456789123"},
        {"amount": "DE89 3704 0044 0532 0130 00", "purpose": "IBAN", "source_quote": "IBAN DE89"},
    ]
    money = LetterExtraction.model_validate(data).money
    assert [(m.amount, m.iban) for m in money] == [
        (Decimal("63.08"), "DE89 3704 0044 0532 0130 00")
    ]


def test_amount_next_to_a_reference_number_is_kept():
    data = make_extraction().model_dump(mode="json")
    quote = "Bitte zahlen Sie 63,08 Euro, Verwendungszweck: 456789123"
    data["money"] = [{"amount": "63,08", "purpose": "total", "source_quote": quote}]
    assert len(LetterExtraction.model_validate(data).money) == 1


def test_unreadable_amount_is_an_error_so_the_model_is_asked_again():
    data = make_extraction().model_dump(mode="json")
    data["money"] = [{"amount": "siehe oben", "purpose": "fee", "source_quote": "4,90 Euro"}]
    with pytest.raises(ValueError):
        LetterExtraction.model_validate(data)
