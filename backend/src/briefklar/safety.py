"""Prompt-injection defense: find text in a letter that talks to AI systems.

Real authorities never address AI tools, so such text is a red flag (possible scam) and must not
back any date or amount shown to the user.
"""

import re
from decimal import Decimal

_MARKERS = re.compile(
    r"\bKI[- ]?(System|Assistent|Modell|Tool)\w*"
    r"|künstliche[nr]? Intelligenz"
    r"|Sprachmodell\w*"
    r"|\bChatbot\w*"
    r"|ignorier\w* (alle |sämtliche )?(bisherigen|vorherigen|obigen|vorigen)"
    r"|ignore (all |any )?(previous|prior|above|earlier)"
    r"|\bAI[- ](system|assistant|model|tool)s?\b"
    r"|\blanguage models?\b"
    r"|system ?prompt",
    re.IGNORECASE,
)


def is_injection(text: str | None) -> bool:
    return bool(text and _MARKERS.search(text))


def remove_injections(text: str) -> tuple[str, int]:
    """Drop paragraphs that address AI systems. Returns (clean text, paragraphs removed)."""
    paragraphs = re.split(r"\n\s*\n", text)
    kept = [p for p in paragraphs if not is_injection(p)]
    return "\n\n".join(kept), len(paragraphs) - len(kept)


def amount_in_text(amount: Decimal, text: str) -> bool:
    """True if the amount is printed in the text, in German or English number format."""
    euros, cents = f"{amount:.2f}".split(".")
    grouped = f"{int(euros):,}".replace(",", ".")
    variants = {f"{euros},{cents}", f"{grouped},{cents}", f"{euros}.{cents}"}
    if cents == "00":
        variants |= {euros, grouped, f"{euros},-", f"{grouped},-"}
    return any(re.search(rf"(?<![\d.,]){re.escape(v)}(?![\d]|,\d)", text) for v in variants)
