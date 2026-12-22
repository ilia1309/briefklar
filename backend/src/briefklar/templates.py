"""Reply templates: a short form per letter type; the LLM turns the answers into formal German."""

import re
from importlib.resources import files

from pydantic import BaseModel

from briefklar.config import SUPPORTED_LANGUAGES
from briefklar.llm import LLMBackend
from briefklar.models import ReplyDraft
from briefklar.translate import analysis_language, translate_reply

DRAFT_PROMPT_VERSION = "draft_reply.v1"
MAX_FIELD_CHARS = 1000
_PLACEHOLDER = re.compile(r"\[[^\[\]\n]{1,40}\]")


class TemplateField(BaseModel):
    name: str
    label: str  # English UI label
    required: bool = False
    multiline: bool = False


class Template(BaseModel):
    id: str
    title: str
    description: str
    instruction: str  # German instruction for the model
    fields: list[TemplateField]


class DraftResult(BaseModel):
    reply: ReplyDraft
    placeholders: list[str]


RECIPIENT = TemplateField(
    name="recipient", label="Who is the letter to? (authority/company)", required=True
)
REFERENCE = TemplateField(name="reference", label="Reference number (Aktenzeichen, customer no.)")

TEMPLATES: dict[str, Template] = {
    t.id: t
    for t in [
        Template(
            id="widerspruch",
            title="Objection (Widerspruch / Einspruch)",
            description="Object to a decision (Bescheid), e.g. a fee, tax assessment or refusal.",
            instruction=(
                "Schreibe einen fristwahrenden Widerspruch gegen den genannten Bescheid. Wenn "
                "eine Begründung angegeben ist, nimm sie sachlich auf; sonst kündige an, dass die"
                " Begründung nachgereicht wird. Bitte um eine schriftliche Eingangsbestätigung. "
                "Bei einem Steuerbescheid heißt der Rechtsbehelf 'Einspruch' statt 'Widerspruch'."
            ),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(
                    name="decision", label="Which decision? (title and date)", required=True
                ),
                TemplateField(
                    name="reason", label="Why do you object? (any language)", multiline=True
                ),
            ],
        ),
        Template(
            id="fristverlaengerung",
            title="Deadline extension (Fristverlängerung)",
            description="Ask for more time to reply, pay or send documents.",
            instruction=(
                "Bitte höflich um eine Verlängerung der genannten Frist bis zum gewünschten Datum"
                " und nenne kurz den Grund."
            ),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(name="deadline", label="Current deadline", required=True),
                TemplateField(name="new_deadline", label="New deadline you ask for", required=True),
                TemplateField(name="reason", label="Reason (any language)", multiline=True),
            ],
        ),
        Template(
            id="ratenzahlung",
            title="Payment plan (Ratenzahlung)",
            description="Ask to pay an amount in monthly instalments.",
            instruction=(
                "Bitte um Ratenzahlung für den genannten Betrag mit der angegebenen monatlichen "
                "Rate. Erkläre kurz die finanzielle Situation und bitte um schriftliche "
                "Bestätigung."
            ),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(name="amount", label="Total amount (EUR)", required=True),
                TemplateField(
                    name="monthly", label="Monthly amount you can pay (EUR)", required=True
                ),
                TemplateField(name="reason", label="Your situation (any language)", multiline=True),
            ],
        ),
        Template(
            id="rundfunk_befreiung",
            title="Licence fee exemption (Rundfunkbeitrag)",
            description="Cover letter for an exemption request, e.g. because you receive BAföG.",
            instruction=(
                "Schreibe an den ARD ZDF Deutschlandradio Beitragsservice: Antrag auf Befreiung "
                "von der Rundfunkbeitragspflicht aus dem genannten Grund ab dem genannten Datum. "
                "Erwähne, dass der Nachweis (z. B. BAföG-Bescheid) beiliegt."
            ),
            fields=[
                TemplateField(name="contribution_number", label="Beitragsnummer (if you have one)"),
                TemplateField(name="basis", label="Reason (e.g. BAföG)", required=True),
                TemplateField(name="since", label="Since when?", required=True),
            ],
        ),
        Template(
            id="kuendigung",
            title="Cancellation (Kündigung)",
            description="Cancel a contract: gym, phone, internet, insurance.",
            instruction=(
                "Kündige den genannten Vertrag fristgerecht zum genannten Termin, sonst zum "
                "nächstmöglichen Zeitpunkt. Bitte um schriftliche Bestätigung der Kündigung mit "
                "Datum."
            ),
            fields=[
                RECIPIENT,
                TemplateField(name="contract", label="Which contract?", required=True),
                REFERENCE,
                TemplateField(name="end_date", label="End date (empty = as soon as possible)"),
            ],
        ),
        Template(
            id="terminanfrage",
            title="Appointment request (Terminanfrage)",
            description="Ask an office for an appointment.",
            instruction=(
                "Bitte höflich um einen Termin für das genannte Anliegen und nenne die "
                "angegebenen Zeiten, zu denen die Person verfügbar ist."
            ),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(name="purpose", label="What is it about?", required=True),
                TemplateField(name="availability", label="When are you available?"),
            ],
        ),
        Template(
            id="adressaenderung",
            title="Change of address (Adressänderung)",
            description="Tell an office or company your new address.",
            instruction=(
                "Teile die neue Anschrift ab dem genannten Datum mit und bitte darum, sie für "
                "alle weiteren Schreiben zu verwenden."
            ),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(name="old_address", label="Old address", required=True),
                TemplateField(name="new_address", label="New address", required=True),
                TemplateField(name="move_date", label="Moving date", required=True),
            ],
        ),
        Template(
            id="generic",
            title="Other formal letter",
            description="Describe what you want to say, get a formal German letter.",
            instruction=("Formuliere das Anliegen der Person als sachlichen, höflichen Brief."),
            fields=[
                RECIPIENT,
                REFERENCE,
                TemplateField(
                    name="request",
                    label="What do you want to say? (any language)",
                    required=True,
                    multiline=True,
                ),
            ],
        ),
    ]
}


class TemplateInputError(ValueError):
    """Invalid template request. The message is safe to show."""


def build_prompt(template: Template, values: dict[str, str], lang: str) -> str:
    language = SUPPORTED_LANGUAGES.get(lang)
    if language is None:
        raise TemplateInputError(f"Unsupported language '{lang}'.")
    known = {f.name for f in template.fields}
    if unknown := set(values) - known:
        raise TemplateInputError(f"Unknown fields: {', '.join(sorted(unknown))}")
    for field in template.fields:
        value = values.get(field.name, "").strip()
        if field.required and not value:
            raise TemplateInputError(f"Please fill in: {field.label}")
        if len(value) > MAX_FIELD_CHARS:
            raise TemplateInputError(
                f"'{field.label}' is too long (max {MAX_FIELD_CHARS} characters)."
            )

    answers = "\n".join(
        f'<field name="{f.name}" label="{f.label}">{values.get(f.name, "").strip() or "(leer)"}'
        "</field>"
        for f in template.fields
    )
    base = files("briefklar.prompts").joinpath(f"{DRAFT_PROMPT_VERSION}.md").read_text("utf-8")
    return (
        base.replace("{instruction}", template.instruction)
        .replace("{answers}", answers)
        .replace("{target_language}", language.prompt_name)
    )


def prepare_draft(template_id: str, values: dict[str, str], lang: str) -> str:
    """Validate the form and build the prompt (cheap; run before queueing for the model)."""
    template = TEMPLATES.get(template_id)
    if template is None:
        raise TemplateInputError(f"Unknown template '{template_id}'.")
    if lang not in SUPPORTED_LANGUAGES:
        raise TemplateInputError(f"Unsupported language '{lang}'.")
    return build_prompt(template, values, analysis_language(lang))


def write_draft(prompt: str, lang: str, llm: LLMBackend) -> DraftResult:
    reply = translate_reply(llm.draft_reply(prompt), lang, llm)
    return DraftResult(
        reply=reply, placeholders=sorted(set(_PLACEHOLDER.findall(reply.german_text)))
    )
