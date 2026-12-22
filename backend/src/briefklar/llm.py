"""LLM access behind a small interface, so models/providers can be swapped and faked in tests."""

import json
from dataclasses import dataclass
from importlib.resources import files
from typing import Protocol

import httpx
import ollama
from pydantic import BaseModel, ValidationError

from briefklar.config import Language, Settings
from briefklar.ingest import LetterInput
from briefklar.models import LetterExtraction, ReplyDraft, Translations

# One extra attempt with the validation errors fed back to the model.
MAX_ATTEMPTS = 2
# A full analysis is ~600-2000 tokens; the cap stops a looping model.
MAX_OUTPUT_TOKENS = 3000


class LLMError(RuntimeError):
    """The model could not produce a usable answer. The message is safe to show."""


class AnswerTooLong(LLMError):
    """The model did not stop by itself."""


@dataclass(frozen=True)
class LLMResult:
    extraction: LetterExtraction
    model: str
    input_tokens: int
    output_tokens: int


class LLMBackend(Protocol):
    """What the app needs from a language model."""

    def extract(
        self,
        prompt: str,
        letter: LetterInput,
        schema: type[LetterExtraction] = LetterExtraction,
    ) -> LLMResult:
        """Analyse a letter (images + optional text) into a LetterExtraction."""
        ...

    def draft_reply(self, prompt: str) -> ReplyDraft:
        """Write a reply letter from a text-only prompt."""
        ...

    def translate(self, texts: list[str], language: Language, temperature: float = 0) -> list[str]:
        """Translate English texts. Returns one text per input, in the same order."""
        ...


class OllamaBackend:
    """Local models served by Ollama (https://ollama.com)."""

    def __init__(
        self, host: str, model: str, text_model: str = "", timeout_s: float = 120.0
    ) -> None:
        self._client = ollama.Client(host=host, timeout=timeout_s)
        self._model = model
        self._text_model = text_model or model

    @classmethod
    def from_settings(cls, settings: Settings, model: str | None = None) -> "OllamaBackend":
        return cls(settings.ollama_host, model or settings.model_name, settings.text_model_name)

    def extract(
        self,
        prompt: str,
        letter: LetterInput,
        schema: type[LetterExtraction] = LetterExtraction,
    ) -> LLMResult:
        content = prompt
        if letter.text:
            content += f"\n\n<letter_text>\n{letter.text}\n</letter_text>"
        message = {"role": "user", "content": content, "images": letter.images}
        extraction, input_tokens, output_tokens = self._structured([message], schema)
        return LLMResult(extraction, self._model, input_tokens, output_tokens)

    def draft_reply(self, prompt: str) -> ReplyDraft:
        draft, _, _ = self._structured(
            [{"role": "user", "content": prompt}], ReplyDraft, self._text_model
        )
        return draft

    def translate(self, texts: list[str], language: Language, temperature: float = 0) -> list[str]:
        template = files("briefklar.prompts").joinpath("translate.v1.md").read_text("utf-8")
        numbered = "\n".join(f"{i}. {json.dumps(t)}" for i, t in enumerate(texts, start=1))
        prompt = template.format(
            target_language=language.prompt_name,
            count=len(texts),
            texts=numbered,
            hint=f"- {language.translation_hint}\n" if language.translation_hint else "",
        )
        try:
            answer, _, _ = self._structured(
                [{"role": "user", "content": prompt}],
                Translations,
                self._text_model,
                temperature,
            )
        except LLMError:
            if len(texts) == 1:
                raise
            answer = Translations(translations=[])
        if len(answer.translations) == len(texts):
            return answer.translations
        if len(texts) == 1:
            return [""]
        # A long list confuses small models: halve it.
        middle = len(texts) // 2
        return [
            text
            for part in (texts[:middle], texts[middle:])
            for text in self.translate(part, language, temperature)
        ]

    def _structured[T: BaseModel](
        self,
        messages: list[dict[str, object]],
        schema: type[T],
        model: str | None = None,
        temperature: float = 0,
    ) -> tuple[T, int, int]:
        """Ask for JSON matching `schema`; retry once with the validation errors."""
        input_tokens = output_tokens = 0
        for _ in range(MAX_ATTEMPTS):
            content, prompt_count, eval_count = self._chat(
                messages, schema, model or self._model, temperature
            )
            input_tokens += prompt_count
            output_tokens += eval_count
            try:
                return schema.model_validate_json(content), input_tokens, output_tokens
            except ValidationError as exc:
                messages = [
                    *messages,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "Your JSON did not match the schema. Fix these errors and "
                        f"answer with the complete corrected JSON only:\n{exc}",
                    },
                ]
        raise LLMError("The model returned invalid data. Please try again.")

    def _chat(
        self,
        messages: list[dict[str, object]],
        schema: type[BaseModel],
        model: str,
        temperature: float,
    ) -> tuple[str, int, int]:
        """One call, and a second one with a penalty for repeating if the model talks in circles.

        On a photo that never finished, 1.1 helped and a higher temperature did not.
        """
        try:
            return self._stream(messages, schema, model, temperature)
        except AnswerTooLong:
            return self._stream(messages, schema, model, temperature, repeat_penalty=1.1)

    def _stream(
        self,
        messages: list[dict[str, object]],
        schema: type[BaseModel],
        model: str,
        temperature: float,
        **options: float,
    ) -> tuple[str, int, int]:
        """One streamed call. Streaming means the timeout applies between chunks, not in total.

        Returns (content, prompt tokens, output tokens).
        """
        parts: list[str] = []
        try:
            stream = self._client.chat(
                model=model,
                messages=messages,
                format=schema.model_json_schema(),
                think=False,  # reasoning models: 5-10x slower, no gain for extraction
                stream=True,
                options={
                    "temperature": temperature,
                    "num_ctx": 16384,
                    "num_predict": MAX_OUTPUT_TOKENS,
                    **options,
                },
            )
            for chunk in stream:
                parts.append(chunk.message.content or "")
                if chunk.done:
                    if chunk.done_reason == "length":
                        raise AnswerTooLong("The model's answer was too long. Please try again.")
                    return "".join(parts), chunk.prompt_eval_count or 0, chunk.eval_count or 0
        except ollama.ResponseError as exc:
            raise LLMError(f"The model failed: {exc.error}") from exc
        except ConnectionError as exc:
            raise LLMError("Ollama is not running. Start it with 'ollama serve'.") from exc
        except httpx.TimeoutException as exc:
            raise LLMError("The model stopped responding. Please try again.") from exc
        raise LLMError("The model's answer ended unexpectedly.")
