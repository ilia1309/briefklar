"""The analysis pipeline: letter input -> LLM -> code-side checks -> LetterAnalysis."""

import re
import time
from dataclasses import replace
from enum import StrEnum
from importlib.resources import files

from briefklar.config import APP_NAME, PROMPT_VERSION, SUPPORTED_LANGUAGES, DeadlineWords
from briefklar.deadlines import check_dates, dates_in_text
from briefklar.ingest import LetterInput
from briefklar.llm import LLMBackend
from briefklar.models import (
    DateKind,
    LetterAnalysis,
    LetterExtraction,
    Meta,
    MoneyItem,
    RawDate,
)
from briefklar.rules import letter_date_from_header, missing_relative_deadlines, reply_request
from briefklar.safety import amount_in_text, is_injection, remove_injections
from briefklar.templates import MAX_FIELD_CHARS, prepare_draft
from briefklar.translate import analysis_language, translate_analysis
from briefklar.world import analyze_world

_STATEMENT = re.compile(r"statement|comment|explain|explanation|äußer|Stellung", re.IGNORECASE)
_PAYMENT = re.compile(r"\b(re)?pay|transfer|überweis|(be|ein|ge)?zahl", re.IGNORECASE)
_ANSWER = re.compile(
    r"document|proof|certificate|form\b|submit|provide|appointment|sign\b|"
    r"unterlage|nachweis|bescheinigung|formular|ausfüll|einreich|termin\b",
    re.IGNORECASE,
)
_DOCUMENT = re.compile(
    r"bescheinigung|\wnachweis|formular|auszüge?|vertrag|zeugnis|abrechnung|ausweis", re.IGNORECASE
)
_PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,40}\]")


def load_prompt(target_language: str) -> str:
    template = files("briefklar.prompts").joinpath(f"{PROMPT_VERSION}.md").read_text("utf-8")
    return template.replace("{target_language}", target_language)


class Origin(StrEnum):
    """Where the letter comes from. German letters get German rules (posting time, objections)."""

    GERMANY = "de"
    WORLD = "world"


def analyze_letter(
    letter: LetterInput,
    lang: str,
    llm: LLMBackend,
    deadline_words: DeadlineWords | None = None,
    origin: Origin = Origin.GERMANY,
) -> LetterAnalysis:
    """Explain a letter in `lang`. Some languages are translated from the English analysis."""
    if lang in SUPPORTED_LANGUAGES and (source := analysis_language(lang)) != lang:
        started = time.perf_counter()
        words = SUPPORTED_LANGUAGES[lang].deadline_words
        result = translate_analysis(analyze_letter(letter, source, llm, words, origin), lang, llm)
        target = SUPPORTED_LANGUAGES[lang]
        result.disclaimer = (
            target.disclaimer if origin is Origin.GERMANY else target.world_disclaimer
        )
        result.meta.target_language = lang
        result.meta.latency_s = round(time.perf_counter() - started, 1)
        return result

    language = SUPPORTED_LANGUAGES.get(lang)
    if language is None:
        raise ValueError(
            f"Unsupported language '{lang}'. Choose from: {', '.join(SUPPORTED_LANGUAGES)}"
        )

    if origin is Origin.WORLD:
        return analyze_world(letter, lang, llm, deadline_words)

    # Text addressed to AI systems is removed before the model sees the text layer and before
    # any check, so it can never back a date or an amount.
    text, injected = remove_injections(letter.text) if letter.text else (None, 0)

    # The page images would still show the removed text, so send the clean text alone.
    model_input = replace(letter, text=text, images=[] if injected else letter.images)
    started = time.perf_counter()
    result = llm.extract(load_prompt(language.prompt_name), model_input)
    extraction = result.extraction
    # Photos have no text layer: the model copies AI-addressed text, and nothing in it counts.
    # Models also report harmless text here (a footer, "none"), so the known patterns decide.
    reported = extraction.ai_instructions or ""
    ai_text = reported if is_injection(reported) else ""
    ai_dates = dates_in_text(ai_text)
    raw_dates = [
        d
        for d in extraction.dates
        if not is_injection(d.source_quote) and (d.date is None or d.date not in ai_dates)
    ]
    dropped = len(extraction.dates) - len(raw_dates)
    if text:
        raw_dates += missing_relative_deadlines(text, raw_dates, lang)
        raw_dates = _with_letter_date(raw_dates, text)
    dates, unsupported = check_dates(raw_dates, text, deadline_words or language.deadline_words)
    dropped += unsupported
    money = [m for m in extraction.money if _money_supported(m, text, ai_text)]
    reply = None
    asked = reply_request(text) if text else None
    if asked or (extraction.reply_needed and not _only_payment(extraction)):
        reply = llm.draft_reply(_reply_prompt(extraction, lang, asked))
    placeholders = sorted(set(_PLACEHOLDER.findall(reply.german_text))) if reply else []

    latency_s = time.perf_counter() - started  # includes the extra reply call, if any

    return LetterAnalysis(
        meta=Meta(
            app=APP_NAME,
            prompt_version=PROMPT_VERSION,
            model=result.model,
            target_language=lang,
            page_count=letter.page_count,
            latency_s=round(latency_s, 1),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            dropped_dates=dropped,
            dropped_amounts=len(extraction.money) - len(money),
            injection_warning=injected > 0 or bool(ai_text),
        ),
        sender=extraction.sender,
        summary=extraction.summary,
        action_items=extraction.action_items,
        dates=dates,
        urgency=extraction.urgency,
        money=money,
        reply=reply,
        placeholders=placeholders,
        glossary=extraction.glossary,
        disclaimer=language.disclaimer,
    )


def _money_supported(item: MoneyItem, text: str | None, ai_text: str) -> bool:
    if item.amount <= 0:  # models fill "0" / "none" when the letter has no amount
        return False
    if is_injection(item.source_quote) or amount_in_text(item.amount, ai_text):
        return False
    return text is None or amount_in_text(item.amount, text)  # photos: no text to check against


def _with_letter_date(raw_dates: list[RawDate], text: str) -> list[RawDate]:
    """Add the letter date from the header if the model missed it: relative deadlines need it."""
    if any(d.kind is DateKind.LETTER_DATE and d.date for d in raw_dates):
        return raw_dates
    header = letter_date_from_header(text)
    if header is None:
        return raw_dates
    day, line = header
    same_day = [d for d in raw_dates if d.date == day]
    if same_day:  # reported, but with the wrong kind
        fixed = same_day[0].model_copy(update={"kind": DateKind.LETTER_DATE})
        return [fixed if d is same_day[0] else d for d in raw_dates]
    found = RawDate(kind=DateKind.LETTER_DATE, label="Datum", date=day, source_quote=line)
    return [found, *raw_dates]


def _only_payment(extraction: LetterExtraction) -> bool:
    """A draft for a plain demand for money tends to admit the debt or promise to pay it."""
    asks = " ".join([extraction.reply_reason or "", *(a.text for a in extraction.action_items)])
    return bool(_PAYMENT.search(asks)) and not (_ANSWER.search(asks) or _STATEMENT.search(asks))


def _reply_prompt(extraction: LetterExtraction, lang: str, asked: str | None) -> str:
    asks = extraction.reply_reason or asked or "; ".join(a.text for a in extraction.action_items)
    sender = extraction.sender
    request = (
        f"Ich habe einen Brief von {sender.name} bekommen ({sender.letter_type}) und "
        "antworte mit einem Brief. "
        f"Ich bin die Privatperson, {sender.name} ist der Empfänger. Verlangt wird von mir: {asks} "
        "Verlangte Unterlagen lege ich bei. Nenne keine Fristen."
    )
    # The English summary blurs German names of documents, so pass on the letter's own words.
    documents = [g.term for g in extraction.glossary if _DOCUMENT.search(g.term)]
    if asked:
        request += f" So steht es im Brief: {asked}"
    elif documents:
        request += f" So heißen Unterlagen im Brief: {', '.join(documents)}."
    if _STATEMENT.search(asks):
        request += (
            " Meine Stellungnahme schreibe ich selbst: Setze dafür nur [Ihre Begründung] als "
            "eigenen Absatz ein."
        )
    values = {
        "recipient": extraction.sender.name,
        "reference": extraction.sender.reference_number or "",
        "request": request[:MAX_FIELD_CHARS],
    }
    return prepare_draft("generic", values, lang)
