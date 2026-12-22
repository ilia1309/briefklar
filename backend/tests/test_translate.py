import pytest

from briefklar.analyze import analyze_letter
from briefklar.config import SUPPORTED_LANGUAGES
from briefklar.ingest import LetterInput
from briefklar.llm import OllamaBackend
from briefklar.translate import analysis_language, is_faithful, translate_texts
from tests.helpers import FakeBackend
from tests.test_llm import FakeClient, chunks

GEORGIAN = SUPPORTED_LANGUAGES["ka"].script
RUSSIAN = SUPPORTED_LANGUAGES["ru"].script
SOURCE = "Please pay 55.08 EUR within two weeks, by 15 March 2027."
PHOTO = LetterInput(images=[b"jpeg"], text=None)


@pytest.mark.parametrize(
    ("translation", "ok"),
    [
        ("გადაიხადეთ 55,08 ევრო ორ კვირაში, 2027 წლის 15 მარტამდე.", True),
        ("გადაიხადეთ 55,08 ევრო 2 კვირაში, 2027 წლის 15 მარტამდე.", True),  # "two" as a digit
        ("გადაიხადეთ 55,80 ევრო ორ კვირაში, 2027 წლის 15 მარტამდე.", False),  # wrong amount
        ("გადაიხადეთ 55,08 ევრო ორ კვირაში.", False),  # the date is gone
        ("გადაიხადეთ 55,08 ევრო 2027 წლის 15 მარტამდე, თორემ 100 ევრო.", False),  # invented
        ("Bitte zahlen Sie 55,08 Euro bis 15. März 2027.", False),  # wrong alphabet
        ("გადაიხადეთ 55,08 ევრო 15 2027 " * 20, False),  # endless repetition
        ("გადაიხადეთ 55,08 ევრო დაგვიანების遅 გარეშე 15 მარტი 2027", False),  # stray character
        ("გადაიხადეთ 55,08 EUR ორ კვირაში, 2027 წლის 15 მარტამდე.", True),  # EUR is in the source
        ("", False),
    ],
)
def test_is_faithful(translation, ok):
    assert is_faithful(SOURCE, translation, GEORGIAN) is ok


def test_month_names_and_thousands_separators_may_change():
    source = "You owe 1,842.00 Euro. Pay it by April 14, 2027."
    assert is_faithful(source, "Вы должны 1 842,00 евро. Оплатите до 14.04.2027.", RUSSIAN)
    assert not is_faithful(source, "Вы должны 1 842,00 евро. Оплатите до 14.05.2027.", RUSSIAN)


def test_a_period_may_be_spelled_out():
    assert is_faithful("The deadline is in 1 month.", "ვადა ერთ თვეში იწურება.", GEORGIAN)
    assert not is_faithful("The fee is 8 Euro.", "საფასური რვა ევროა და ფული.", GEORGIAN)


def test_repeated_word_is_rejected():
    assert not is_faithful("Send the proof.", "გაგზავნეთ დამადასტურებელი დამადასტურებელი", GEORGIAN)


def test_only_weak_languages_are_translated():
    assert [analysis_language(x) for x in ("en", "de-simple", "ka", "ru", "uk")] == [
        "en", "de-simple", "en", "en", "en",
    ]  # fmt: skip


def test_analysis_is_translated_but_facts_and_german_text_stay():
    llm = FakeBackend()
    english = analyze_letter(PHOTO, "en", FakeBackend())

    result = analyze_letter(PHOTO, "ka", llm)

    assert "in English" in llm.prompts[0]
    assert result.summary == f"ქართულად: {english.summary}"
    assert result.dates[1].label.startswith("ქართულად")
    assert [d.date for d in result.dates] == [d.date for d in english.dates]
    assert [d.source_quote for d in result.dates] == [d.source_quote for d in english.dates]
    assert result.reply.german_text == english.reply.german_text
    assert result.reply.translation.startswith("ქართულად")
    assert result.glossary[0].term == english.glossary[0].term
    assert result.meta.target_language == "ka"
    assert "იურიდიული" in result.disclaimer


def test_unfaithful_translation_is_retried_then_shown_in_english():
    llm = FakeBackend(translation=lambda _: "სრულიად სხვა ტექსტი 999")
    assert translate_texts([SOURCE], "ka", llm) == [SOURCE]
    assert len(llm.translated) == 3


def test_backend_splits_the_list_when_the_count_is_wrong():
    client = FakeClient(
        chunks('{"translations": ["only one"]}'),
        chunks('{"translations": ["ა"]}'),
        chunks('{"translations": ["ბ"]}'),
    )
    backend = OllamaBackend("http://unused", "vision", "translator")
    backend._client = client  # type: ignore[assignment]
    assert backend.translate(["a", "b"], SUPPORTED_LANGUAGES["ka"]) == ["ა", "ბ"]
    assert {call["model"] for call in client.calls} == {"translator"}


def test_a_german_office_must_not_appear_from_nowhere():
    source = "The tax office wants a copy of your rental contract."
    spanish = "{} quiere una copia de su contrato de alquiler."
    assert is_faithful(source, spanish.format("La oficina de impuestos"), None)
    assert not is_faithful(source, spanish.format("El Finanzamt"), None)
    assert is_faithful(
        source.replace("tax office", "Finanzamt"), spanish.format("El Finanzamt"), None
    )


def test_a_deduction_must_not_become_a_debt():
    source = "You asked for a tax deduction of 1,240.00 euros for rent."
    georgian = "თქვენ მოითხოვეთ საგადასახადო {} 1,240.00 ევროს ოდენობით."
    assert is_faithful(source, georgian.format("გამოქვითვა"), GEORGIAN)
    assert not is_faithful(source, georgian.format("დავალიანება"), GEORGIAN)
    owed = "You owe a tax of 1,240.00 euros."
    assert is_faithful(owed, "თქვენი დავალიანება არის 1,240.00 ევრო.", GEORGIAN)


def test_a_tax_office_must_not_become_the_immigration_office():
    georgian = "პატივცემულო საიმიგრაციო სამსახურის წარმომადგენლებო"
    assert not is_faithful("Dear Sir or Madam of the Tax Agency", georgian, GEORGIAN)
    assert is_faithful("Dear Sir or Madam of the Immigration Office", georgian, GEORGIAN)
