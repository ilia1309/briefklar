"""LLM access behind a small interface, so models/providers can be swapped and faked in tests."""

from dataclasses import dataclass
from typing import Protocol

import ollama
from pydantic import ValidationError

from briefklar.ingest import LetterInput
from briefklar.models import LetterExtraction

# One extra attempt with the validation errors fed back to the model.
MAX_ATTEMPTS = 2


class LLMError(RuntimeError):
    """The model could not produce a usable answer. The message is safe to show."""


@dataclass(frozen=True)
class LLMResult:
    extraction: LetterExtraction
    model: str
    input_tokens: int
    output_tokens: int


class LLMBackend(Protocol):
    """Anything that can turn a prompt + letter into a LetterExtraction."""

    def extract(self, prompt: str, letter: LetterInput) -> LLMResult: ...


class OllamaBackend:
    """Local models served by Ollama (https://ollama.com)."""

    def __init__(self, host: str, model: str, timeout_s: float = 300.0) -> None:
        self._client = ollama.Client(host=host, timeout=timeout_s)
        self._model = model

    def extract(self, prompt: str, letter: LetterInput) -> LLMResult:
        user_content = prompt
        if letter.text:
            user_content += f"\n\n<letter_text>\n{letter.text}\n</letter_text>"
        messages: list[dict[str, object]] = [
            {"role": "user", "content": user_content, "images": letter.images}
        ]

        input_tokens = output_tokens = 0
        for _ in range(MAX_ATTEMPTS):
            try:
                response = self._client.chat(
                    model=self._model,
                    messages=messages,
                    format=LetterExtraction.model_json_schema(),
                    options={"temperature": 0, "num_ctx": 16384},
                )
            except ollama.ResponseError as exc:
                raise LLMError(f"The model failed: {exc.error}") from exc
            except ConnectionError as exc:
                raise LLMError("Ollama is not running. Start it with 'ollama serve'.") from exc

            input_tokens += response.prompt_eval_count or 0
            output_tokens += response.eval_count or 0
            content = response.message.content or ""
            try:
                extraction = LetterExtraction.model_validate_json(content)
            except ValidationError as exc:
                messages += [
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "Your JSON did not match the schema. Fix these errors and "
                        f"answer with the complete corrected JSON only:\n{exc}",
                    },
                ]
                continue
            return LLMResult(extraction, self._model, input_tokens, output_tokens)

        raise LLMError("The model returned invalid data. Please try again.")
