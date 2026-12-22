"""Code-side checks so no date reaches the user unless the letter supports it."""

import calendar
import re
from datetime import date, timedelta

from briefklar.config import DeadlineWords
from briefklar.models import CheckedDate, DateKind, RawDate

ENGLISH = DeadlineWords()
GERMAN_MONTHS = {
    "januar": 1,
    "jänner": 1,
    "februar": 2,
    "märz": 3,
    "maerz": 3,
    "april": 4,
    "mai": 5,
    "juni": 6,
    "juli": 7,
    "august": 8,
    "september": 9,
    "oktober": 10,
    "november": 11,
    "dezember": 12,
}
_NUMBER_WORDS = {
    "ein": 1,
    "eine": 1,
    "einem": 1,
    "einen": 1,
    "einer": 1,
    "eines": 1,
    "zwei": 2,
    "drei": 3,
    "vier": 4,
    "fünf": 5,
    "sechs": 6,
    "acht": 8,
    "zehn": 10,
    "zwölf": 12,
    "vierzehn": 14,
}
# Since 2025, German law (§ 122 AO, § 41 VwVfG) assumes a letter is received on the
# 4th day after it was posted ("Bekanntgabefiktion"). Shown as an estimate only.
DELIVERY_FICTION_DAYS = 4

_NUMERIC_DATE = re.compile(r"\b(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4}|\d{2})\b")
_WORD_DATE = re.compile(r"\b(\d{1,2})\.\s?([A-Za-zäÄ]+)\s+(\d{4})\b")
RELATIVE_DEADLINE = re.compile(
    r"(?:innerhalb|binnen)\s+(?:von\s+)?(\d+|[a-zäöüß]+)\s+(monat|monaten|monats|woche|wochen|tag|tagen|tage)\b",
    re.IGNORECASE,
)
# "innerhalb eines Monats nach Bekanntgabe": the reader's period starts when the letter arrives.
# Without such a start it may be the sender's own promise ("wir antworten innerhalb von 3 Tagen").
STARTS_ON_ARRIVAL = re.compile(
    r"\s+(?:nach|ab|seit)\s+(?:\w+\s+){0,2}?"
    r"(?:Bekanntgabe|Zugang|Zustellung|Erhalt|Empfang|Eingang)\b",
    re.IGNORECASE,
)
_WORD = re.compile(r"[a-zäöüß0-9]+")
MIN_QUOTE_COVERAGE = 0.8


def dates_in_text(text: str) -> list[date]:
    """All calendar dates written in German style, e.g. '15.03.2027' or '15. März 2027'."""
    found: list[date] = []
    for day, month, year in _NUMERIC_DATE.findall(text):
        full_year = int(year) + 2000 if len(year) == 2 else int(year)
        found += _safe_date(full_year, int(month), int(day))
    for day, month_name, year in _WORD_DATE.findall(text):
        month = GERMAN_MONTHS.get(month_name.lower())
        if month:
            found += _safe_date(int(year), month, int(day))
    return found


def _safe_date(year: int, month: int, day: int) -> list[date]:
    try:
        return [date(year, month, day)]
    except ValueError:
        return []


def quote_in_text(quote: str, text: str) -> bool:
    """True if (nearly) all words of the quote occur in the text. Tolerates OCR/spacing noise."""
    quote_words = _WORD.findall(quote.lower())
    if not quote_words:
        return False
    text_words = set(_WORD.findall(text.lower()))
    hits = sum(word in text_words for word in quote_words)
    return hits / len(quote_words) >= MIN_QUOTE_COVERAGE


def add_months(start: date, months: int) -> date:
    """Calendar months, clamped to the end of month (31 Jan + 1 month = 28/29 Feb)."""
    month_index = start.month - 1 + months
    year, month = start.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def next_working_day(day: date) -> date:
    """Deadlines ending on a weekend move to Monday (§ 193 BGB). Holidays are not checked."""
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def estimate_relative_deadline(
    rule: str, letter_date: date, words: DeadlineWords = ENGLISH
) -> tuple[date, str] | None:
    """Compute e.g. 'innerhalb eines Monats nach Bekanntgabe'. Returns (date, explanation)."""
    match = RELATIVE_DEADLINE.search(rule)
    if not match:
        return None
    amount_text, unit = match.group(1).lower(), match.group(2).lower()
    amount = int(amount_text) if amount_text.isdigit() else _NUMBER_WORDS.get(amount_text)
    if amount is None:
        return None

    received = letter_date + timedelta(days=DELIVERY_FICTION_DAYS)
    if unit.startswith("monat"):
        end, unit = add_months(received, amount), words.month
    elif unit.startswith("woche"):
        end, unit = received + timedelta(weeks=amount), words.week
    else:
        end, unit = received + timedelta(days=amount), words.day
    deadline = next_working_day(end)

    steps = [
        f"{words.letter_date} {letter_date:%d.%m.%Y}",
        f"+ {DELIVERY_FICTION_DAYS} {words.day} ({words.delivery}) = {received:%d.%m.%Y}",
        f"+ {amount} {unit} = {end:%d.%m.%Y}",
    ]
    if deadline != end:
        steps.append(f"{words.weekend} {deadline:%d.%m.%Y}")
    return deadline, ", ".join(steps)


def _rule_in_quote(quote: str) -> str | None:
    """The model sometimes quotes a relative deadline but leaves the rule out or translates it."""
    quote = re.sub(r"\s+", " ", quote)
    match = RELATIVE_DEADLINE.search(quote)
    return match.group(0) if match and STARTS_ON_ARRIVAL.match(quote, match.end()) else None


def check_dates(
    raw_dates: list[RawDate], letter_text: str | None, words: DeadlineWords = ENGLISH
) -> tuple[list[CheckedDate], int]:
    """Keep only dates backed by the letter. Returns (checked dates, number dropped)."""
    checked: list[CheckedDate] = []
    dropped = 0
    supported = [
        raw for raw in raw_dates if not letter_text or quote_in_text(raw.source_quote, letter_text)
    ]
    dropped += len(raw_dates) - len(supported)

    letter_date = next(
        (r.date for r in supported if r.kind is DateKind.LETTER_DATE and r.date), None
    )
    for raw in supported:
        if raw.date is not None:
            if raw.date not in dates_in_text(raw.source_quote):
                dropped += 1
                continue
            checked.append(_checked(raw, raw.date))
            continue

        estimate = None
        if letter_date:
            # The model may leave the rule out or translate it, so the German quote is the fallback.
            for rule in (raw.relative_rule, _rule_in_quote(raw.source_quote)):
                estimate = estimate or (
                    rule and estimate_relative_deadline(rule, letter_date, words)
                )
        if estimate:
            deadline, calculation = estimate
            checked.append(_checked(raw, deadline, is_estimate=True, calculation=calculation))
        else:
            checked.append(_checked(raw, None))  # e.g. "as soon as possible": no date invented
    return checked, dropped


def _checked(
    raw: RawDate, day: date | None, *, is_estimate: bool = False, calculation: str | None = None
) -> CheckedDate:
    return CheckedDate(
        kind=raw.kind,
        label=raw.label,
        date=day,
        source_quote=raw.source_quote,
        is_estimate=is_estimate,
        calculation=calculation,
    )
