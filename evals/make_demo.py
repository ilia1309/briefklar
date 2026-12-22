"""Build the frontend demo: precomputed analyses of synthetic letters (no backend needed).

  uv run --project backend python evals/make_demo.py

Every sample is analysed once per interface language. Translated languages share one reading of
the letter, so all twelve take about 25 minutes.

Finished analyses are kept in evals/runs/demo/, so a second run only does what is missing. Use
--fresh after changing the prompt or the checks.

Writes frontend/src/demo/samples.json and templates.json, and copies the letter photos to
frontend/public/demo/.
"""

import argparse
import json
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from briefklar.analyze import Origin, analyze_letter
from briefklar.config import SUPPORTED_LANGUAGES, get_settings
from briefklar.ingest import LetterInput, load_letter
from briefklar.llm import LLMError, LLMResult, OllamaBackend
from briefklar.models import LetterAnalysis, LetterExtraction, ReplyDraft
from briefklar.templates import TEMPLATES

T = TypeVar("T")
EVALS = Path(__file__).parent
FRONTEND = EVALS.parent / "frontend"
# Which file is analysed. The PDF sample shows a calculated deadline (needs the text layer).
SAMPLES = {
    "beitragsservice_reminder": "photo.jpg",
    "auslaenderbehoerde_anhoerung": "photo.jpg",
    "finanzamt_bescheid": "letter.pdf",
    "buergeramt_injection": "photo.jpg",
    "w_us_tax_notice": "photo.jpg",
    "w_es_hacienda": "photo.jpg",
}


class ReadOnce(OllamaBackend):
    """Remembers the reading and the reply, which are the same for all translated languages."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._seen: dict[object, tuple[object, float]] = {}
        self.saved_s = 0.0

    def _once(self, key: object, call: Callable[[], T]) -> T:
        if key in self._seen:
            result, seconds = self._seen[key]
            self.saved_s += seconds
            return result
        started = time.perf_counter()
        result = call()
        self._seen[key] = (result, time.perf_counter() - started)
        return result

    def extract(
        self,
        prompt: str,
        letter: LetterInput,
        schema: type[LetterExtraction] = LetterExtraction,
    ) -> LLMResult:
        key = (prompt, letter.text, tuple(letter.images))
        return self._once(key, lambda: super(ReadOnce, self).extract(prompt, letter, schema))

    def draft_reply(self, prompt: str) -> ReplyDraft:
        return self._once(prompt, lambda: super(ReadOnce, self).draft_reply(prompt))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model")
    parser.add_argument("--fresh", action="store_true", help="ignore saved analyses")
    args = parser.parse_args()

    settings = get_settings()
    llm = ReadOnce.from_settings(settings, args.model)
    public = FRONTEND / "public" / "demo"
    public.mkdir(parents=True, exist_ok=True)
    saved = EVALS / "runs" / "demo"
    saved.mkdir(parents=True, exist_ok=True)
    samples, failed = [], []
    for letter_id, filename in SAMPLES.items():
        world = letter_id.startswith("w_")
        folder = EVALS / ("letters_world" if world else "letters") / letter_id
        origin = Origin.WORLD if world else Origin.GERMANY
        shutil.copy(folder / "photo.jpg", public / f"{letter_id}.jpg")
        letter = load_letter([(folder / filename).read_bytes()], settings.max_pages)
        analyses = {}
        for lang in SUPPORTED_LANGUAGES:
            file = saved / f"{letter_id}.{lang}.json"
            if file.exists() and not args.fresh:
                result = LetterAnalysis.model_validate_json(file.read_text("utf-8"))
            else:
                try:
                    llm.saved_s = 0.0
                    result = analyze_letter(letter, lang, llm, origin=origin)
                    # Show the time a reader would wait, not the shortened one.
                    result.meta.latency_s = round(result.meta.latency_s + llm.saved_s, 1)
                except LLMError as exc:
                    failed.append(f"{letter_id} {lang}: {exc}")
                    print("FAILED", failed[-1], flush=True)
                    continue
                file.write_text(result.model_dump_json(indent=1), "utf-8")
            analyses[lang] = result.model_dump(mode="json")
            print(f"{letter_id} {lang}: {result.meta.latency_s}s", flush=True)
        samples.append({"id": letter_id, "image": f"/demo/{letter_id}.jpg", "analyses": analyses})
    if failed:
        raise SystemExit(f"{len(failed)} analyses failed, demo not written")
    templates = [t.model_dump(mode="json") for t in TEMPLATES.values()]
    demo = FRONTEND / "src" / "demo"
    demo.mkdir(exist_ok=True)
    for name, data in (("samples", samples), ("templates", templates)):
        text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
        (demo / f"{name}.json").write_text(text, "utf-8")
    print(f"wrote {len(samples)} samples and {len(templates)} templates to {demo}")


if __name__ == "__main__":
    main()
