import json
from types import SimpleNamespace

import httpx
import pytest

from briefklar.ingest import LetterInput
from briefklar.llm import LLMError, OllamaBackend
from tests.helpers import SAMPLE_EXTRACTION

VALID_JSON = json.dumps(SAMPLE_EXTRACTION)
LETTER = LetterInput(images=[b"jpeg"], text="Brieftext")


def chunks(content: str, done_reason: str = "stop") -> list[SimpleNamespace]:
    """What Ollama streams: content pieces, then a final chunk with token counts."""
    half = len(content) // 2
    return [
        SimpleNamespace(message=SimpleNamespace(content=content[:half]), done=False),
        SimpleNamespace(
            message=SimpleNamespace(content=content[half:]),
            done=True,
            done_reason=done_reason,
            prompt_eval_count=100,
            eval_count=40,
        ),
    ]


class FakeClient:
    def __init__(self, *responses: list[SimpleNamespace] | Exception) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return iter(response)


def backend_with(client: FakeClient) -> OllamaBackend:
    backend = OllamaBackend(host="http://unused", model="test-model")
    backend._client = client  # type: ignore[assignment]
    return backend


def test_valid_answer_is_parsed_and_letter_text_is_sent():
    client = FakeClient(chunks(VALID_JSON))

    result = backend_with(client).extract("PROMPT", LETTER)

    assert result.extraction.sender.category == "beitragsservice"
    assert (result.model, result.input_tokens, result.output_tokens) == ("test-model", 100, 40)
    message = client.calls[0]["messages"][0]
    assert "<letter_text>\nBrieftext" in message["content"]
    assert message["images"] == [b"jpeg"]


def test_invalid_json_is_retried_with_errors_and_tokens_add_up():
    client = FakeClient(chunks('{"sender": {}}'), chunks(VALID_JSON))

    result = backend_with(client).extract("PROMPT", LETTER)

    assert result.input_tokens == 200
    retry_messages = client.calls[1]["messages"]
    assert retry_messages[-1]["content"].startswith("Your JSON did not match the schema")


def test_gives_up_after_two_invalid_answers():
    client = FakeClient(chunks("not json"), chunks("still not json"))

    with pytest.raises(LLMError, match="invalid data"):
        backend_with(client).extract("PROMPT", LETTER)


def test_an_endless_answer_is_asked_again_with_a_penalty_for_repeating():
    client = FakeClient(chunks(VALID_JSON[:50], done_reason="length"), chunks(VALID_JSON))

    backend_with(client).extract("PROMPT", LETTER)

    assert ["repeat_penalty" in call["options"] for call in client.calls] == [False, True]


def test_answer_cut_off_at_token_limit_twice_is_an_error():
    cut = chunks(VALID_JSON[:50], done_reason="length")
    client = FakeClient(cut, cut)

    with pytest.raises(LLMError, match="too long"):
        backend_with(client).extract("PROMPT", LETTER)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (ConnectionError(), "not running"),
        (httpx.ReadTimeout("slow"), "stopped responding"),
    ],
)
def test_connection_problems_become_friendly_errors(error, message):
    with pytest.raises(LLMError, match=message):
        backend_with(FakeClient(error)).extract("PROMPT", LETTER)
