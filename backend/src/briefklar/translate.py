"""Languages the vision model writes badly are translated from the English analysis.

Only explanations are translated, never dates, amounts or quotes. Code checks every text, for
example that all numbers survived. What keeps failing is shown in English instead.
"""

import re

from briefklar.config import SUPPORTED_LANGUAGES
from briefklar.llm import LLMBackend
from briefklar.models import LetterAnalysis, ReplyDraft

_NUMBER = re.compile(r"\d+")
_THOUSANDS = re.compile(r"(?<=\d)[.,\s](?=\d{3}(?!\d))")
# "1 month" may be written out in the translation.
_PERIOD = re.compile(r"\b(\d{1,2}) (?:day|week|month|year)s?\b", re.IGNORECASE)
_REPEATED_WORD = re.compile(r"\b(\w{4,}) \1\b", re.IGNORECASE)
_ENGLISH = re.compile(r"\b(?:the|you|your|this|letter|and|with|must|pay)\b", re.IGNORECASE)
_LETTERS = re.compile(r"[^\W\d_]+")
ATTEMPTS = 3
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fourteen": "14",
}  # fmt: skip
_MONTHS = "january february march april may june july august september october november december"
# "April" may become "04" in the translation.
_NUMBER_WORDS |= {month: str(i) for i, month in enumerate(_MONTHS.split(), start=1)}
# Seen in practice: a Spanish tax office became "el Finanzamt".
_GERMAN_TERMS = re.compile(
    r"finanzamt|ausländerbehörde|bürgeramt|krankenkasse|jobcenter|widerspruch|bescheid",
    re.IGNORECASE,
)
# Seen in practice: in Georgian a tax deduction became a debt and a tax office the immigration
# office. These words need a reason in the English text.
_GEORGIAN_NEEDS = {
    "დავალიანებ": re.compile(
        r"\b(?:ow(?:e|es|ed|ing)|debts?|due|unpaid|overdue|outstanding|balance|arrears|payable)\b",
        re.IGNORECASE,
    ),
    "საიმიგრაციო": re.compile(r"immigra|migration|foreign|residence", re.IGNORECASE),
}
MIN_CHECKED_LENGTH = 25  # shorter texts may be a name that stays in Latin letters


def analysis_language(lang: str) -> str:
    """The language the vision model should write in to get an answer in `lang`."""
    return "en" if SUPPORTED_LANGUAGES[lang].translated else lang


def is_faithful(source: str, translation: str, script: str | None) -> bool:
    """Same numbers, right alphabet, no foreign words that the source does not have, no loops."""
    if not translation.strip() or len(translation) > 3 * len(source) + 60:
        return False
    if len(source) >= MIN_CHECKED_LENGTH and not _in_target_language(translation, script):
        return False
    if _REPEATED_WORD.search(translation):
        return False
    if any(w in translation and not need.search(source) for w, need in _GEORGIAN_NEEDS.items()):
        return False
    terms = {term.lower() for term in _GERMAN_TERMS.findall(translation)}
    if not terms <= {term.lower() for term in _GERMAN_TERMS.findall(source)}:
        return False
    if script:
        foreign = set(_LETTERS.findall(re.sub(script, " ", translation.lower())))
        if not foreign <= set(_LETTERS.findall(source.lower())):
            return False
    wanted, got = _numbers(source), _numbers(translation)
    spelled_out = {_NUMBER_WORDS.get(word) for word in re.findall(r"[a-z]+", source.lower())}
    return wanted - set(_PERIOD.findall(source)) <= got <= wanted | spelled_out


def _in_target_language(translation: str, script: str | None) -> bool:
    """Latin alphabets look alike, so there the test is that the text is not English any more."""
    if script:
        return bool(re.search(script, translation))
    return len(_ENGLISH.findall(translation)) < 2


def _numbers(text: str) -> set[str]:
    """1,842.00 and 1 842,00 are the same number, and so are 04, 4 and ٤."""
    return {str(int(n)) for n in _NUMBER.findall(_THOUSANDS.sub("", text))}


def translate_texts(texts: list[str], lang: str, llm: LLMBackend) -> list[str]:
    """Translate English texts. Texts that keep failing the checks stay in English."""
    language = SUPPORTED_LANGUAGES[lang]
    if not language.translated:
        return texts
    results = dict.fromkeys(text for text in texts if text.strip())
    for attempt in range(ATTEMPTS):
        missing = [text for text, translation in results.items() if translation is None]
        if not missing:
            break
        for text, translation in zip(
            missing, llm.translate(missing, language, attempt * 0.3), strict=True
        ):
            if is_faithful(text, translation, language.script):
                results[text] = translation.strip()
    return [results.get(text) or text for text in texts]


def translate_reply(reply: ReplyDraft, lang: str, llm: LLMBackend) -> ReplyDraft:
    """The German letter stays as it is. The explanation is translated line by line."""
    lines = translate_texts(reply.translation.split("\n"), lang, llm)
    return reply.model_copy(update={"translation": "\n".join(lines)})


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
    lines = result.reply.translation.split("\n") if result.reply else []
    texts = [getattr(owner, name) for owner, name in fields]
    translated = translate_texts([*texts, *lines], lang, llm)
    for (owner, name), text in zip(fields, translated, strict=False):
        setattr(owner, name, text)
    if result.reply:
        result.reply.translation = "\n".join(translated[len(fields) :])
    return result
