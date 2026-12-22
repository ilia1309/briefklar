import pytest

from briefklar.config import SUPPORTED_LANGUAGES, Settings


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MAX_UPLOAD_MB", "3")
    monkeypatch.setenv("MODEL_NAME", "some-model:1b")

    settings = Settings(_env_file=None)

    assert settings.max_upload_mb == 3
    assert settings.model_name == "some-model:1b"


def test_supported_languages() -> None:
    assert " ".join(SUPPORTED_LANGUAGES) == "en de-simple ka ru uk es fr pt tr ar hi zh"
    # The two languages the vision model writes itself; all others are translated.
    assert [k for k, v in SUPPORTED_LANGUAGES.items() if not v.translated] == ["en", "de-simple"]
