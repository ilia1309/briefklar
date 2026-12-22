import pytest

from briefklar.templates import TEMPLATES, TemplateInputError, prepare_draft, write_draft
from tests.helpers import FakeBackend

VALID = {"recipient": "Finanzamt Musterstadt", "decision": "Steuerbescheid 2025 vom 01.02.2027"}


def test_every_template_has_a_required_field_and_unique_names():
    for template in TEMPLATES.values():
        names = [f.name for f in template.fields]
        assert len(names) == len(set(names)), template.id
        assert any(f.required for f in template.fields), template.id


def test_prompt_contains_instruction_answers_and_language():
    prompt = prepare_draft("widerspruch", VALID, "ru")

    assert "Widerspruch" in prompt
    assert '<field name="recipient"' in prompt and "Finanzamt Musterstadt" in prompt
    assert '<field name="reason" label="Why do you object? (any language)">(leer)</field>' in prompt
    assert "English" in prompt
    assert "{" not in prompt  # every placeholder filled


@pytest.mark.parametrize(
    ("template_id", "values", "lang", "message"),
    [
        ("nope", VALID, "en", "Unknown template"),
        ("widerspruch", VALID, "fr", "Unsupported language"),
        ("widerspruch", {"recipient": "X"}, "en", "Please fill in"),
        ("widerspruch", {**VALID, "salary": "1"}, "en", "Unknown fields: salary"),
        ("widerspruch", {**VALID, "reason": "x" * 1001}, "en", "too long"),
    ],
)
def test_invalid_input(template_id, values, lang, message):
    with pytest.raises(TemplateInputError, match=message):
        prepare_draft(template_id, values, lang)


def test_write_draft_lists_placeholders():
    fake = FakeBackend()
    result = write_draft("prompt", "en", fake)

    assert result.reply.german_text.startswith("Betreff:")
    assert result.placeholders == ["[Ihr Name]"]
    assert fake.prompts == ["prompt"]
