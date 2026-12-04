import pytest

from briefklar.analyze import analyze_letter, load_prompt
from briefklar.config import PROMPT_VERSION, SUPPORTED_LANGUAGES
from briefklar.ingest import LetterInput
from tests.helpers import SAMPLE_TEXT, FakeBackend, make_extraction

LETTER = LetterInput(images=[b"jpeg"], text=SAMPLE_TEXT)


def test_analysis_combines_llm_output_checks_and_fixed_disclaimer():
    llm = FakeBackend()

    result = analyze_letter(LETTER, "ru", llm)

    assert "Russian" in llm.prompts[0]
    assert result.disclaimer == SUPPORTED_LANGUAGES["ru"].disclaimer
    assert result.meta.prompt_version == PROMPT_VERSION
    assert result.meta.model == "fake"
    assert result.meta.page_count == 1
    assert result.meta.dropped_dates == 0
    assert [str(d.date) for d in result.dates] == ["2027-03-01", "2027-03-15"]
    assert result.placeholders == ["[Beitragsnummer]", "[Ihr Name]"]


def test_reply_is_hidden_when_model_says_none_needed():
    llm = FakeBackend(make_extraction(reply_needed=False))

    result = analyze_letter(LETTER, "en", llm)

    assert result.reply is None
    assert result.placeholders == []


def test_invented_date_is_dropped():
    fake_date = {
        "kind": "appointment",
        "label": "Appointment",
        "date": "2027-04-01",
        "source_quote": "Ihr Termin ist am 01.04.2027",
    }
    llm = FakeBackend(make_extraction(dates=[fake_date]))

    result = analyze_letter(LETTER, "en", llm)

    assert result.dates == []
    assert result.meta.dropped_dates == 1


def test_unknown_language_is_rejected():
    with pytest.raises(ValueError, match="Unsupported language"):
        analyze_letter(LETTER, "fr", FakeBackend())


def test_prompt_has_no_unfilled_placeholders():
    prompt = load_prompt("English")
    assert "{target_language}" not in prompt
    assert "NEVER INVENTED" in prompt
