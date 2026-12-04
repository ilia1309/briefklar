from decimal import Decimal

import pytest

from briefklar.models import MoneyItem


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("55,08", "55.08"),
        ("1.234,56 €", "1234.56"),
        ("8,00 EUR", "8.00"),
        ("55.08", "55.08"),
        (12.5, "12.5"),
    ],
)
def test_amount_accepts_german_and_plain_formats(raw, expected):
    assert MoneyItem(amount=raw, purpose="x").amount == Decimal(expected)


def test_amount_rejects_text():
    with pytest.raises(ValueError):
        MoneyItem(amount="fünfzig", purpose="x")
