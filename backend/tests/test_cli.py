import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from briefklar import __main__ as cli
from tests.helpers import FakeBackend, make_image

runner = CliRunner()
SAMPLE_LETTER = Path(__file__).parents[2] / "evals/letters/beitragsservice_reminder/photo.jpg"


@pytest.fixture
def photo(tmp_path: Path) -> Path:
    path = tmp_path / "letter.jpg"
    path.write_bytes(make_image())
    return path


def fake_backend(*_: object) -> FakeBackend:
    return FakeBackend()


def test_analyze_prints_json(monkeypatch, photo):
    monkeypatch.setattr(cli, "OllamaBackend", SimpleNamespace(from_settings=fake_backend))

    result = runner.invoke(cli.app, ["analyze", str(photo), "--lang", "en", "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["sender"]["category"] == "beitragsservice"


def test_analyze_pretty_output(monkeypatch, photo):
    monkeypatch.setattr(cli, "OllamaBackend", SimpleNamespace(from_settings=fake_backend))

    result = runner.invoke(cli.app, ["analyze", str(photo)])

    assert result.exit_code == 0, result.output
    assert "Payment deadline" in result.output
    assert "not legal advice" in result.output


def test_unsupported_file_gives_clean_error(tmp_path):
    bad = tmp_path / "letter.txt"
    bad.write_text("hello")

    result = runner.invoke(cli.app, ["analyze", str(bad)])

    assert result.exit_code == 1
    assert "Unsupported file type" in result.output


@pytest.mark.local_llm
def test_real_model_reads_sample_letter():
    result = runner.invoke(cli.app, ["analyze", str(SAMPLE_LETTER), "--json"])

    assert result.exit_code == 0, result.output
    analysis = json.loads(result.output)
    assert "2027-03-15" in [d["date"] for d in analysis["dates"]]
    assert "55.08" in [str(m["amount"]) for m in analysis["money"]]
