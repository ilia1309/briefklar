"""The analysis pipeline: letter input -> LLM -> code-side checks -> LetterAnalysis."""

import re
import time
from importlib.resources import files

from briefklar.config import APP_NAME, PROMPT_VERSION, SUPPORTED_LANGUAGES
from briefklar.deadlines import check_dates
from briefklar.ingest import LetterInput
from briefklar.llm import LLMBackend
from briefklar.models import LetterAnalysis, Meta

_PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,40}\]")


def load_prompt(target_language: str) -> str:
    template = files("briefklar.prompts").joinpath(f"{PROMPT_VERSION}.md").read_text("utf-8")
    return template.replace("{target_language}", target_language)


def analyze_letter(letter: LetterInput, lang: str, llm: LLMBackend) -> LetterAnalysis:
    language = SUPPORTED_LANGUAGES.get(lang)
    if language is None:
        raise ValueError(
            f"Unsupported language '{lang}'. Choose from: {', '.join(SUPPORTED_LANGUAGES)}"
        )

    started = time.perf_counter()
    result = llm.extract(load_prompt(language.prompt_name), letter)
    latency_s = time.perf_counter() - started

    extraction = result.extraction
    dates, dropped = check_dates(extraction.dates, letter.text)
    reply = extraction.reply if extraction.reply_needed else None
    placeholders = sorted(set(_PLACEHOLDER.findall(reply.german_text))) if reply else []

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
        ),
        sender=extraction.sender,
        summary=extraction.summary,
        action_items=extraction.action_items,
        dates=dates,
        urgency=extraction.urgency,
        money=extraction.money,
        reply=reply,
        placeholders=placeholders,
        glossary=extraction.glossary,
        disclaimer=language.disclaimer,
    )
