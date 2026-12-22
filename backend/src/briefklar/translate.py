"""Languages the vision model writes badly are translated from the English analysis.

Only explanations are translated, never dates, amounts or quotes. Code checks every text, for
example that all numbers survived. What keeps failing is shown in English instead.
"""

import re

from briefklar.config import SUPPORTED_LANGUAGES
from briefklar.llm import LLMBackend
from briefklar.models import LetterAnalysis, ReplyDraft

_NUMBER = re.compile(r"\d+")
_LETTERS = re.compile(r"[^\W\d_]+")
ATTEMPTS = 3
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fourteen": "14",
}  # fmt: skip
MIN_CHECKED_LENGTH = 25  # shorter texts may be a name that stays in Latin letters


def analysis_language(lang: str) -> str:
    """The language the vision model should write in to get an answer in `lang`."""
    return "en" if SUPPORTED_LANGUAGES[lang].script else lang


def is_faithful(source: str, translation: str, script: str) -> bool:
    """Same numbers, right alphabet, no foreign words that the source does not have, no loops."""
    if not translation.strip() or len(translation) > 3 * len(source) + 60:
        return False
    if len(source) >= MIN_CHECKED_LENGTH and not re.search(script, translation):
        return False
    foreign = {w.lower() for w in _LETTERS.findall(re.sub(script, " ", translation.lower()))}
    if not foreign <= {w.lower() for w in _LETTERS.findall(source)}:
        return False
    wanted, got = set(_NUMBER.findall(source)), set(_NUMBER.findall(translation))
    spelled_out = {_NUMBER_WORDS.get(word) for word in re.findall(r"[a-z]+", source.lower())}
    return wanted <= got and got <= wanted | spelled_out


def translate_texts(texts: list[str], lang: str, llm: LLMBackend) -> list[str]:
    """Translate English texts. Texts that keep failing the checks stay in English."""
    language = SUPPORTED_LANGUAGES[lang]
    if not language.script:
        return texts
    results = dict.fromkeys(text for text in texts if text.strip())
    for attempt in range(ATTEMPTS):
        missing = [text for text, translation in results.items() if translation is None]
        if not missing:
            break
        for text, translation in zip(
            missing, llm.translate(missing, language.prompt_name, attempt * 0.3), strict=True
        ):
            if is_faithful(text, translation, language.script):
                results[text] = translation.strip()
    return [results.get(text) or text for text in texts]


def translate_reply(reply: ReplyDraft, lang: str, llm: LLMBackend) -> ReplyDraft:
    """The German letter stays as it is. The explanation is translated paragraph by paragraph."""
    paragraphs = translate_texts(reply.translation.split("\n\n"), lang, llm)
    return reply.model_copy(update={"translation": "\n\n".join(paragraphs)})


def translate_analysis(result: LetterAnalysis, lang: str, llm: LLMBackend) -> LetterAnalysis:
    """Replace all explanations by their translation. Facts and quotes stay untouched."""
    result = result.model_copy(deep=True)
    fields: list[tuple[object, str]] = [
        (result.sender, "letter_type"),
        (result, "summary"),
        *((item, "text") for item in result.action_items),
        *((day, "label") for day in result.dates),
        (result.urgency, "reason"),
        *((item, "purpose") for item in result.money),
        *((term, "explanation") for term in result.glossary),
    ]
    paragraphs = result.reply.translation.split("\n\n") if result.reply else []
    texts = [getattr(owner, name) for owner, name in fields]
    translated = translate_texts([*texts, *paragraphs], lang, llm)
    for (owner, name), text in zip(fields, translated, strict=False):
        setattr(owner, name, text)
    if result.reply:
        result.reply.translation = "\n\n".join(translated[len(fields) :])
    return result
