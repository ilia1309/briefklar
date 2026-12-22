"""Letters from any country: the same promise as for German letters, without German rules.

A date or amount is shown only if the letter prints it. The new problem is 04/03/2027, which is
4 March in Spain and April 3 in the United States. Other dates in the same letter often settle
it (25/03/2027 can only be day first). If nothing does, the reader is told both meanings.
"""

import re
import time
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from importlib.resources import files

from briefklar.config import APP_NAME, SUPPORTED_LANGUAGES, DeadlineWords
from briefklar.deadlines import add_months, quote_in_text
from briefklar.ingest import LetterInput
from briefklar.llm import LLMBackend
from briefklar.models import (
    CheckedDate,
    DateKind,
    LetterAnalysis,
    Meta,
    RawDate,
    WorldExtraction,
)
from briefklar.safety import is_injection, remove_injections

WORLD_PROMPT_VERSION = "analyze_world.v1"
REPLY_PROMPT_VERSION = "draft_reply_world.v1"

_MONTH_NAMES = {
    "en": "january february march april may june july august september october november december",
    "en-short": "jan feb mar apr may jun jul aug sep oct nov dec",
    "de": "januar februar märz april mai juni juli august september oktober november dezember",
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre "
    "diciembre",
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro "
    "dezembro",
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre "
    "dicembre",
    "nl": "januari februari maart april mei juni juli augustus september oktober november december",
    "pl": "stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października "
    "listopada grudnia",
    "tr": "ocak şubat mart nisan mayıs haziran temmuz ağustos eylül ekim kasım aralık",  # noqa: RUF001
    "sv": "januari februari mars april maj juni juli augusti september oktober november december",
}
MONTHS = {
    name: number
    for names in _MONTH_NAMES.values()
    for number, name in enumerate(names.split(), start=1)
} | {"setiembre": 9, "sept": 9, "fevrier": 2, "aout": 8, "decembre": 12}

_ISO = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_CJK = re.compile(r"(\d{4})\s?[年년]\s?(\d{1,2})\s?[月월]\s?(\d{1,2})\s?[日일]")
_NUMERIC = re.compile(r"(?<![\d./-])(\d{1,2})([./-])\s?(\d{1,2})\2\s?(\d{4}|\d{2})(?![\d/-])")
_DAY_FIRST = re.compile(
    r"(?<!\d)(\d{1,2})(?:st|nd|rd|th|er|º|°|\.)?[\s-]+(?:of\s+|de\s+|d['\u2019])?"
    r"([^\W\d_]{3,12})\.?,?[\s-]+(?:de\s+|del\s+)?(\d{4})(?!\d)",
    re.IGNORECASE,
)
_MONTH_FIRST = re.compile(
    r"\b([^\W\d_]{3,12})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)", re.IGNORECASE
)


class Order(StrEnum):
    DAY_FIRST = "day_first"
    MONTH_FIRST = "month_first"


@dataclass(frozen=True)
class Reading:
    """One printed date. `other` is set if day and month could be swapped."""

    day: date
    other: date | None = None  # `day` is day-first, `other` is month-first


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def readings(text: str) -> list[Reading]:
    """Every date printed in the text, with both meanings where two are possible."""
    text = re.sub(r"\s+", " ", text)
    found: list[Reading] = []

    def add(day: date | None) -> None:
        if day:
            found.append(Reading(day))

    for year, month, day in [*_ISO.findall(text), *_CJK.findall(text)]:
        add(_date(int(year), int(month), int(day)))
    for day, name, year in _DAY_FIRST.findall(text):
        if month := MONTHS.get(name.lower()):
            add(_date(int(year), month, int(day)))
    for name, day, year in _MONTH_FIRST.findall(text):
        if month := MONTHS.get(name.lower()):
            add(_date(int(year), month, int(day)))
    for first, separator, second, year in _NUMERIC.findall(text):
        full_year = int(year) + 2000 if len(year) == 2 else int(year)
        day_first = _date(full_year, int(second), int(first))
        month_first = _date(full_year, int(first), int(second))
        # Dots are used day first everywhere they are common.
        if separator == "." or day_first == month_first:
            add(day_first)
        elif day_first and month_first:
            found.append(Reading(day_first, month_first))
        else:
            add(day_first or month_first)
    return found


def date_order(texts: Iterable[str]) -> Order | None:
    """How this letter writes numeric dates, if one of them can only be read one way."""
    orders = set()
    for text in texts:
        for first, separator, second, _ in _NUMERIC.findall(re.sub(r"\s+", " ", text)):
            if separator == ".":
                continue
            if int(first) > 12 >= int(second):
                orders.add(Order.DAY_FIRST)
            elif int(second) > 12 >= int(first):
                orders.add(Order.MONTH_FIRST)
    return orders.pop() if len(orders) == 1 else None


_NUMBER_WORDS = {
    word: number
    for number, words in {
        1: "one a un una uno um uma une een",
        2: "two dos deux dois duas due twee",
        3: "three tres trois três tre drie",
        5: "five cinco cinq cinque vijf",
        6: "six seis sei zes",
        7: "seven siete sept sete sette zeven",
        8: "eight ocho huit oito otto acht",
        10: "ten diez dix dez dieci tien",
        14: "fourteen catorce quatorze quattordici veertien",
        15: "fifteen quince quinze quindici vijftien",
        20: "twenty veinte vingt vinte venti twintig",
        21: "twenty-one veintiún ventuno eenentwintig",
        28: "twenty-eight veintiocho achtentwintig",
        30: "thirty treinta trente trinta trenta dertig",
        60: "sixty sesenta soixante sessenta sessanta zestig",
        90: "ninety noventa novanta negentig",
    }.items()
    for word in words.split()
}
_UNITS = {
    "day": "day days día días dia dias jour jours giorno giorni dag dagen",
    "week": "week weeks semana semanas semaine semaines settimana settimane weken",
    "month": "month months mes meses mois mês mese mesi maand maanden",
}
_UNIT_OF = {word: unit for unit, words in _UNITS.items() for word in words.split()}
_WORKDAY = (
    r"working|business|hábiles|habiles|laborables|úteis|uteis|ouvrés|ouvrables|lavorativi|werkdagen"
)
RELATIVE = re.compile(
    r"\b(?:within|no later than|(?:dentro|en el plazo|en un plazo|no prazo|plazo|prazo) de|"
    r"dans un délai de|dans les|sous|entro|binnen|em até|en)\s+"
    r"(?:the\s+next\s+|los\s+|i\s+)?"
    r"(\d{1,3}|[^\W\d_]+(?:-[^\W\d_]+)?)\s+(?:\(\w+\)\s+)?(?:calendar\s+)?"
    rf"(?:(?:{_WORKDAY})\s+)?({'|'.join(sorted(_UNIT_OF, key=len, reverse=True))})\b"
    rf"(\s+(?:{_WORKDAY})\b)?",
    re.IGNORECASE,
)
_IS_WORKDAY = re.compile(rf"\b(?:{_WORKDAY})\b", re.IGNORECASE)


def relative_deadline(
    rule: str, letter_date: date, words: DeadlineWords
) -> tuple[date, str] | None:
    """Count from the letter date. That is the earliest possible end, so the safe one to show.

    Working days are not counted: public holidays differ from place to place.
    """
    match = RELATIVE.search(re.sub(r"\s+", " ", rule))
    if not match or _IS_WORKDAY.search(match.group(0)):
        return None
    number = match.group(1).lower()
    amount = int(number) if number.isdigit() else _NUMBER_WORDS.get(number)
    if not amount:
        return None
    unit = _UNIT_OF[match.group(2).lower()]
    if unit == "month":
        end = add_months(letter_date, amount)
    else:
        end = letter_date + timedelta(days=amount * (7 if unit == "week" else 1))
    name = {"day": words.day, "week": words.week, "month": words.month}[unit]
    return end, f"{words.letter_date} {letter_date.isoformat()} + {amount} {name} = {end}"


def check_world_dates(
    raw_dates: list[RawDate], text: str | None, words: DeadlineWords
) -> tuple[list[CheckedDate], int]:
    """Keep only dates the letter prints. Returns (checked dates, number dropped)."""
    supported = [r for r in raw_dates if not text or quote_in_text(r.source_quote, text)]
    order = date_order([text] if text else [r.source_quote for r in supported])
    letter_date: date | None = None
    checked: list[CheckedDate] = []
    dropped = len(raw_dates) - len(supported)
    # The letter date comes first: relative deadlines need it.
    for raw in sorted(supported, key=lambda r: r.kind is not DateKind.LETTER_DATE):
        day, estimate, note = None, False, None
        # Models like to calculate "within 20 days" themselves. The rule counts, not their result.
        calculated = not readings(raw.source_quote) and RELATIVE.search(raw.source_quote)
        if raw.date and not calculated:
            match = next(
                (r for r in readings(raw.source_quote) if raw.date in (r.day, r.other)), None
            )
            if match is None:
                dropped += 1
                continue
            day = raw.date
            if match.other and order:  # the letter itself says how to read it
                day = match.day if order is Order.DAY_FIRST else match.other
            elif match.other:
                second = match.other if day == match.day else match.day
                estimate, note = True, f"{words.also} {second.isoformat()}"
            if raw.kind is DateKind.LETTER_DATE and letter_date is None:
                letter_date = day
        elif letter_date:
            for rule in (raw.relative_rule, raw.source_quote):
                if rule and (result := relative_deadline(rule, letter_date, words)):
                    day, note = result
                    estimate = True
                    break
        checked.append(
            CheckedDate(
                kind=raw.kind,
                label=raw.label,
                date=day,
                source_quote=raw.source_quote,
                is_estimate=estimate,
                calculation=note,
            )
        )
    return checked, dropped


_GROUPED = [
    # 1,234.56  1.234,56  1 234,56  1'234.56 and Indian 1,23,456.00
    re.compile(
        rf"(?<![\d.,])\d{{1,3}}(?:{group}\d{{2,3}})*{group}\d{{3}}(?:{point}\d{{1,2}})?"
        r"(?!\d|[.,]\d)"
    )
    for group, point in ((",", r"\."), (r"\.", ","), (r"[   ]", "[.,]"), ("['\\u2019]", r"\."))
]
_PLAIN = re.compile(r"(?<![\d.,])\d+(?:[.,]\d{1,2})?(?!\d|[.,]\d)")


def amounts_in_text(text: str) -> set[Decimal]:
    """Every number in the text that can be an amount, in the usual formats of the world."""
    found = {Decimal(m.replace(",", ".")) for m in _PLAIN.findall(text)}
    for pattern in _GROUPED:
        for printed in pattern.findall(text):
            whole, point, cents = re.fullmatch(r"(.*?)(?:([.,])(\d{1,2}))?", printed).groups()  # type: ignore[union-attr]
            found.add(Decimal(re.sub(r"\D", "", whole) + (f".{cents}" if point else "")))
    return found


def analyze_world(
    letter: LetterInput, lang: str, llm: LLMBackend, deadline_words: DeadlineWords | None = None
) -> LetterAnalysis:
    """Explain a letter from any country in a language the vision model writes itself."""
    language = SUPPORTED_LANGUAGES[lang]
    text, injected = remove_injections(letter.text) if letter.text else (None, 0)
    model_input = replace(letter, text=text, images=[] if injected else letter.images)
    started = time.perf_counter()
    result = llm.extract(
        _prompt(WORLD_PROMPT_VERSION, target_language=language.prompt_name),
        model_input,
        WorldExtraction,
    )
    extraction = result.extraction
    assert isinstance(extraction, WorldExtraction)

    # On photos the model may leave the field empty and mention the trap somewhere else.
    said = [extraction.ai_instructions, extraction.summary, extraction.urgency.reason]
    said += [a.text for a in extraction.action_items] + [d.source_quote for d in extraction.dates]
    said += [m.source_quote for m in extraction.money]
    # Only the sentences with the trap: the rest of a summary has the real dates and amounts.
    ai_text = "\n".join(
        sentence for part in said if part for sentence in _sentences(part) if is_injection(sentence)
    )
    ai_dates = {day for r in readings(ai_text) for day in (r.day, r.other)}
    raw_dates = [
        d
        for d in extraction.dates
        if not is_injection(d.source_quote) and (d.date is None or d.date not in ai_dates)
    ]
    dates, unsupported = check_world_dates(
        raw_dates, text, deadline_words or language.deadline_words
    )

    # On a photo the only check is that the model says the amount twice. Its quote is sometimes
    # cut short ("Amount due"), so the summary, the tasks and the date quotes count as well.
    written = [extraction.summary, *(a.text for a in extraction.action_items)]
    written += [d.source_quote for d in extraction.dates]
    elsewhere = amounts_in_text("\n".join(s for s in written if not is_injection(s)))
    printed, ai_amounts = amounts_in_text(text) if text else None, amounts_in_text(ai_text)
    money = [
        m
        for m in extraction.money
        if m.amount > 0
        and not is_injection(m.source_quote)
        and m.amount not in ai_amounts
        and (
            m.amount in amounts_in_text(m.source_quote) | elsewhere
            if printed is None
            else m.amount in printed
        )
    ]

    reply = None
    asks = extraction.reply_reason.strip() if extraction.reply_needed else ""
    # Models often list "send a copy of ..." as a task and still say that no reply is needed.
    asks = asks or "; ".join(a.text for a in extraction.action_items if _asks_for_papers(a.text))
    if asks:
        reply = llm.draft_reply(
            _prompt(
                REPLY_PROMPT_VERSION,
                letter_language=extraction.letter_language or "the language of the letter",
                country=extraction.country or "the sender's country",
                sender=extraction.sender.name,
                letter_type=extraction.sender.letter_type,
                asks=asks,
                reference=extraction.sender.reference_number or "none",
                target_language=language.prompt_name,
            )
        )
    placeholders = (
        sorted(set(re.findall(r"\[[^\[\]\n]{1,60}\]", reply.german_text))) if reply else []
    )
    return LetterAnalysis(
        meta=Meta(
            app=APP_NAME,
            prompt_version=WORLD_PROMPT_VERSION,
            model=result.model,
            target_language=lang,
            page_count=letter.page_count,
            latency_s=round(time.perf_counter() - started, 1),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            dropped_dates=len(extraction.dates) - len(raw_dates) + unsupported,
            dropped_amounts=len(extraction.money) - len(money),
            injection_warning=injected > 0 or bool(ai_text),
            letter_language=extraction.letter_language,
            country=extraction.country,
        ),
        sender=extraction.sender,
        summary=_without_trap(extraction.summary),
        action_items=[a for a in extraction.action_items if not is_injection(a.text)],
        dates=dates,
        urgency=extraction.urgency.model_copy(
            update={"reason": _without_trap(extraction.urgency.reason)}
        ),
        money=money,
        reply=reply,
        placeholders=placeholders,
        glossary=extraction.glossary,
        disclaimer=language.world_disclaimer,
    )


def _sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", text)


def _without_trap(text: str) -> str:
    """Drop the sentences that repeat text written for AI tools. The page shows its own warning."""
    if not is_injection(text):
        return text
    return " ".join(sentence for sentence in _sentences(text) if not is_injection(sentence))


_PAPERS = re.compile(
    r"^(?:please )?(?:send|submit|provide|return|mail)\b.*"
    r"\b(?:cop(?:y|ies)|documents?|proof|forms?|statement|receipts?|certificates?|bill)\b",
    re.IGNORECASE,
)


# Simple German is written by the vision model itself, not translated from English.
_PAPERS_GERMAN = re.compile(
    r"^(?:bitte )?(?:senden|schicken|reichen|geben) sie\b.*"
    r"(?:kopien?|dokumente?|unterlagen|nachweise?|belege?|formular|erklärung|bescheinigung)",
    re.IGNORECASE,
)


def _asks_for_papers(task: str) -> bool:
    return bool(_PAPERS.search(task) or _PAPERS_GERMAN.search(task))


def _prompt(version: str, **values: str) -> str:
    template = files("briefklar.prompts").joinpath(f"{version}.md").read_text("utf-8")
    # One pass, so text from the letter that contains "{asks}" is not filled in again.
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), template)
