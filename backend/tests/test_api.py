import pytest
from fastapi.testclient import TestClient

from briefklar.api.main import Mode, app, get_llm_factory, limiter
from briefklar.config import APP_NAME, Settings, get_settings
from tests.helpers import FakeBackend, make_image, make_text_pdf

LONG_LINE = "Sehr geehrte Damen und Herren, bitte zahlen Sie den offenen Betrag bis zum 15.03.2027."


@pytest.fixture
def fake() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def client(fake):
    modes: list[Mode] = []

    def factory():
        def build(mode: Mode) -> FakeBackend:
            modes.append(mode)
            return fake

        return build

    app.dependency_overrides[get_llm_factory] = factory
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, max_upload_mb=1)
    limiter.reset()
    with TestClient(app) as test_client:
        test_client.modes = modes
        yield test_client
    app.dependency_overrides.clear()


def post(client, files, **form):
    return client.post("/analyze", files=[("files", f) for f in files], data=form)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "app": APP_NAME}


def test_languages_for_the_picker(client):
    codes = [lang["code"] for lang in client.get("/languages").json()]
    assert codes == ["en", "de-simple", "ka", "ru", "uk", "es", "fr", "pt", "tr", "ar", "hi", "zh"]


def test_analyze_photo(client, fake):
    response = post(client, [("letter.jpg", make_image(), "image/jpeg")], lang="uk")

    assert response.status_code == 200
    body = response.json()
    assert body["sender"]["category"] == "beitragsservice"
    assert body["meta"]["target_language"] == "uk"
    assert "English" in fake.prompts[0]
    assert response.headers["X-Request-ID"]


def test_fast_mode_is_passed_to_backend_factory(client):
    post(client, [("l.pdf", make_text_pdf([LONG_LINE]), "application/pdf")], mode="fast")
    assert client.modes == [Mode.FAST]


@pytest.mark.parametrize(
    ("files", "form", "status", "code"),
    [
        ([("a.txt", b"hello", "text/plain")], {}, 400, "invalid_file"),
        ([("a.jpg", make_image(), "image/jpeg")], {"lang": "xx"}, 422, "unsupported_language"),
        ([("a.jpg", make_image(), "image/jpeg")], {"mode": "turbo"}, 422, "invalid_request"),
        (
            [("big.jpg", b"\xff\xd8\xff" + b"0" * 1_100_000, "image/jpeg")],
            {},
            413,
            "file_too_large",
        ),
    ],
)
def test_bad_requests_get_clear_errors(client, files, form, status, code):
    response = post(client, files, **form)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]


def test_missing_file_field(client):
    response = client.post("/analyze", data={"lang": "en"})
    assert response.status_code == 422
    assert "files" in response.json()["error"]["message"]


def test_model_failure_becomes_502(client, fake, monkeypatch):
    from briefklar.llm import LLMError

    def broken(*_):
        raise LLMError("Ollama is not running.")

    monkeypatch.setattr(fake, "extract", broken)
    response = post(client, [("a.jpg", make_image(), "image/jpeg")])

    assert response.status_code == 502
    assert response.json()["error"] == {"code": "model_error", "message": "Ollama is not running."}


def test_rate_limit(client):
    photo = [("a.jpg", make_image(200, 200), "image/jpeg")]
    statuses = [post(client, photo).status_code for _ in range(21)]

    assert statuses[:20] == [200] * 20
    assert statuses[20] == 429


def test_templates_list(client):
    ids = [t["id"] for t in client.get("/templates").json()]
    assert "widerspruch" in ids and "generic" in ids


def test_draft_from_template(client, fake):
    response = client.post(
        "/templates/kuendigung/draft",
        json={"values": {"recipient": "FitX", "contract": "Gym"}, "lang": "ka"},
    )

    assert response.status_code == 200
    assert response.json()["placeholders"] == ["[Ihr Name]"]
    assert "English" in fake.prompts[0]
    assert response.json()["reply"]["translation"].startswith("ქართულად")


@pytest.mark.parametrize(
    ("path", "body", "status", "code"),
    [
        ("/templates/nope/draft", {"values": {}}, 404, "unknown_template"),
        ("/templates/kuendigung/draft", {"values": {"recipient": "FitX"}}, 422, "invalid_request"),
    ],
)
def test_draft_errors(client, path, body, status, code):
    response = client.post(path, json=body)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize(
    ("fmt", "magic", "mime"),
    [("pdf", b"%PDF", "application/pdf"), ("docx", b"PK", "wordprocessingml")],
)
def test_export(client, fmt, magic, mime):
    response = client.post(f"/reply/export?format={fmt}", json={"text": "Betreff: Test\n\nHallo"})

    assert response.status_code == 200
    assert response.content.startswith(magic)
    assert mime in response.headers["content-type"]
    assert f"antwort.{fmt}" in response.headers["content-disposition"]


def test_export_rejects_empty_text(client):
    assert client.post("/reply/export", json={"text": ""}).status_code == 422
