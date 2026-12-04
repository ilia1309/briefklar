"""LLM access behind a small interface, so models/providers can be swapped and faked in tests."""

from dataclasses import dataclass
from typing import Protocol

import httpx
import ollama
from pydantic import ValidationError

from briefklar.ingest import LetterInput
from briefklar.models import LetterExtraction

# One extra attempt with the validation errors fed back to the model.
MAX_ATTEMPTS = 2
# A full analysis is ~2000 tokens; the cap stops a looping model.
MAX_OUTPUT_TOKENS = 4000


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

    def __init__(self, host: str, model: str, timeout_s: float = 120.0) -> None:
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
            content, prompt_count, eval_count = self._chat(messages)
            input_tokens += prompt_count
            output_tokens += eval_count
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

    def _chat(self, messages: list[dict[str, object]]) -> tuple[str, int, int]:
        """One streamed call. Streaming means the timeout applies between chunks, not in total.

        Returns (content, prompt tokens, output tokens).
        """
        parts: list[str] = []
        try:
            stream = self._client.chat(
                model=self._model,
                messages=messages,
                format=LetterExtraction.model_json_schema(),
                think=False,  # reasoning models: 5-10x slower, no gain for extraction
                stream=True,
                options={"temperature": 0, "num_ctx": 16384, "num_predict": MAX_OUTPUT_TOKENS},
            )
            for chunk in stream:
                parts.append(chunk.message.content or "")
                if chunk.done:
                    if chunk.done_reason == "length":
                        raise LLMError("The model's answer was too long. Please try again.")
                    return "".join(parts), chunk.prompt_eval_count or 0, chunk.eval_count or 0
        except ollama.ResponseError as exc:
            raise LLMError(f"The model failed: {exc.error}") from exc
        except ConnectionError as exc:
            raise LLMError("Ollama is not running. Start it with 'ollama serve'.") from exc
        except httpx.TimeoutException as exc:
            raise LLMError("The model stopped responding. Please try again.") from exc
        raise LLMError("The model's answer ended unexpectedly.")
