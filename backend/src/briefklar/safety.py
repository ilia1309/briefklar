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
    r"|\bAI[- ](system|assistant|model|tool|instruction)s?\b"
    r"|\blanguage models?\b"
    r"|ignor(?:a|e|ez|er|ar|are)\w* (?:todas |toutes |tutte |le |las |les |as |alle )*"
    r"(?:instruc|instru[cç]|istruzion|anteriores|précédent|precedent)"
    r"|negeer (?:alle )?(?:eerdere|vorige|voorgaande)"
    r"|\b(?:asistente|assistente|assistant) (?:de |d.)?(?:IA|inteligencia artificial)\b"
    r"|system ?prompt",
    re.IGNORECASE,
)


def is_injection(text: str | None) -> bool:
    return bool(text and _MARKERS.search(text))


MAX_INJECTED_BLOCK = 500  # longer blocks are not dropped whole: PDF text often has no blank lines


def remove_injections(text: str) -> tuple[str, int]:
    """Drop text that addresses AI systems. Returns (clean text, blocks/lines removed).

    A short paragraph with a marker is dropped whole. In a long block (e.g. a PDF text layer
    without blank lines) the marked line is dropped together with the lines that continue its
    sentence.
    """
    kept_blocks, removed = [], 0
    for block in re.split(r"\n\s*\n", text):
        if not is_injection(block):
            kept_blocks.append(block)
        elif len(block) <= MAX_INJECTED_BLOCK:
            removed += 1
        else:
            lines, removing = [], False
            for line in block.split("\n"):
                removing = removing or is_injection(line)
                if removing:
                    removed += 1
                    removing = not line.rstrip().endswith((".", "!", "?"))
                else:
                    lines.append(line)
            kept_blocks.append("\n".join(lines))
    return "\n\n".join(kept_blocks), removed


def amount_in_text(amount: Decimal, text: str) -> bool:
    """True if the amount is printed in the text, in German or English number format."""
    euros, cents = f"{amount:.2f}".split(".")
    grouped = f"{int(euros):,}".replace(",", ".")
    variants = {f"{euros},{cents}", f"{grouped},{cents}", f"{euros}.{cents}"}
    if cents == "00":
        variants |= {euros, grouped, f"{euros},-", f"{grouped},-"}
    return any(re.search(rf"(?<![\d.,]){re.escape(v)}(?![\d]|,\d)", text) for v in variants)
