"""Rules that read the letter text directly and fill gaps the model leaves.

Small local models often skip the deadline in the Rechtsbehelfsbelehrung or miss that a letter
wants something back in writing. German official letters use fixed phrases for both, so plain
patterns find them reliably. Only letters with a text layer (PDF) can be checked this way.
"""

import re
from datetime import date

from briefklar.deadlines import GERMAN_MONTHS, RELATIVE_DEADLINE, dates_in_text
from briefklar.models import DateKind, RawDate

# "innerhalb eines Monats nach Bekanntgabe": the reader's period starts when the letter arrives.
# Without such a start it may be the sender's own promise ("wir antworten innerhalb von 3 Tagen").
_STARTS_ON_ARRIVAL = re.compile(
    r"\s+(?:nach|ab|seit)\s+(?:\w+\s+){0,2}?"
    r"(?:Bekanntgabe|Zugang|Zustellung|Erhalt|Empfang|Eingang)\b",
    re.IGNORECASE,
)
_APPEAL = re.compile(r"widerspr|einspruch|einwendung|\bklage\b|anfecht|angefochten", re.IGNORECASE)
_SALUTATION = re.compile(r"Sehr geehrte|Guten Tag|Hallo ", re.IGNORECASE)

_REPLY_REQUESTS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\breichen Sie\b.{0,120}?\bein\b",
        r"\b(?:senden|schicken) Sie (?:uns|(?:\w+\s+){1,6}?(?:an uns|zurück))\b",
        r"\blegen Sie\b.{0,160}?\bvor\b",
        r"\bfüllen Sie\b.{0,120}?\baus\b",
        r"\bteilen Sie uns\b.{0,160}?\bmit\b",
        r"\bGelegenheit\b.{0,80}?\b(?:zu äußern|zur Stellungnahme|Stellung zu nehmen)",
        r"\bnehmen Sie\b.{0,80}?\bStellung\b",
    )
]
# "Falls ..., teilen Sie uns dies mit": only some readers have to write.
_CONDITIONAL = re.compile(r"\b(?:falls|wenn|sofern|sollten Sie)\b", re.IGNORECASE)

_LABELS = {
    "en": ("Deadline to object", "Deadline"),
    "de-simple": ("Frist für den Widerspruch", "Frist"),
    "ka": ("გასაჩივრების ვადა", "ვადა"),
    "ru": ("Срок для возражения", "Срок"),
    "uk": ("Строк для заперечення", "Строк"),
}


def _sentences(text: str) -> list[str]:
    """Sentences on one line each. Does not split after numbers ('15. März', '§ 28.')."""
    flat = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[^\d\s][.!?:])\s+(?=[A-ZÄÖÜ])", flat) if s.strip()]


def missing_relative_deadlines(text: str, known: list[RawDate], lang: str) -> list[RawDate]:
    """Relative deadlines printed in the letter that the model did not report."""
    seen = {
        match.group(0).lower()
        for raw in known
        if raw.date is None
        for match in RELATIVE_DEADLINE.finditer(
            re.sub(r"\s+", " ", f"{raw.relative_rule or ''} {raw.source_quote}")
        )
    }
    found: list[RawDate] = []
    for sentence in _sentences(text):
        for match in RELATIVE_DEADLINE.finditer(sentence):
            rule = match.group(0)
            start = _STARTS_ON_ARRIVAL.match(sentence, match.end())
            if not start or rule.lower() in seen:
                continue
            seen.add(rule.lower())
            appeal, plain = _LABELS.get(lang, _LABELS["en"])
            found.append(
                RawDate(
                    kind=DateKind.DUE_DATE,
                    label=appeal if _APPEAL.search(sentence) else plain,
                    source_quote=sentence,
                    relative_rule=rule + start.group(0),
                )
            )
    return found


def letter_date_from_header(text: str) -> tuple[date, str] | None:
    """The letter date: the first single date that ends a line above the salutation."""
    salutation = _SALUTATION.search(text)
    if not salutation:
        return None
    month = "|".join(GERMAN_MONTHS)
    ends_with_date = re.compile(
        rf"\d{{1,2}}\.\s?(?:\d{{1,2}}\.\s?\d{{2,4}}|(?:{month})\s+\d{{4}})$", re.IGNORECASE
    )
    lines = [line.strip() for line in text[: salutation.start()].splitlines()]
    dated = [line for line in lines if len(line) <= 60 and ends_with_date.search(line)]
    # Subject lines such as "Zeitraum 01.01.2026 bis 31.12.2026" hold two dates: skip them.
    single = [line for line in dated if len(dates_in_text(line)) == 1]
    return (dates_in_text(single[0])[0], single[0]) if single else None


def reply_request(text: str) -> str | None:
    """The sentence that asks for something in writing, or None."""
    for sentence in _sentences(text):
        if _CONDITIONAL.search(sentence):
            continue
        if any(pattern.search(sentence) for pattern in _REPLY_REQUESTS):
            return sentence
    return None
