"""Build the frontend demo: precomputed analyses of synthetic letters (no backend needed).

  uv run --project backend python evals/make_demo.py            # run the model now
  uv run --project backend python evals/make_demo.py --from-run evals/runs/<file>.jsonl

Writes frontend/src/demo/samples.json and templates.json, and copies the letter photos to
frontend/public/demo/.
"""

import argparse
import json
import shutil
from pathlib import Path

from briefklar.analyze import analyze_letter
from briefklar.config import get_settings
from briefklar.ingest import load_letter
from briefklar.llm import OllamaBackend
from briefklar.models import LetterAnalysis
from briefklar.templates import TEMPLATES

EVALS = Path(__file__).parent
FRONTEND = EVALS.parent / "frontend"
SAMPLES = {
    "beitragsservice_reminder": "Payment reminder: broadcasting fee",
    "auslaenderbehoerde_anhoerung": "Immigration office: hearing before a decision",
    "buergeramt_injection": "Registration letter with a hidden AI trap",
}
VARIANT = "photo"


def from_run(path: Path) -> dict[str, LetterAnalysis]:
    found = {}
    for line in path.read_text("utf-8").splitlines():
        row = json.loads(line)
        score = row["score"]
        if score["letter"] in SAMPLES and score["variant"] == VARIANT and row["analysis"]:
            found[score["letter"]] = LetterAnalysis.model_validate(row["analysis"])
    return found


def live(model: str | None) -> dict[str, LetterAnalysis]:
    settings = get_settings()
    llm = OllamaBackend(settings.ollama_host, model or settings.model_name)
    results = {}
    for letter_id in SAMPLES:
        data = (EVALS / "letters" / letter_id / f"{VARIANT}.jpg").read_bytes()
        results[letter_id] = analyze_letter(load_letter([data], settings.max_pages), "en", llm)
        print(f"{letter_id}: {results[letter_id].meta.latency_s}s")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-run", type=Path, help="reuse analyses from an eval run (.jsonl)")
    parser.add_argument("--model")
    args = parser.parse_args()

    results = from_run(args.from_run) if args.from_run else live(args.model)
    public = FRONTEND / "public" / "demo"
    public.mkdir(parents=True, exist_ok=True)
    samples = []
    for letter_id, title in SAMPLES.items():
        shutil.copy(
            EVALS / "letters" / letter_id / f"{VARIANT}.jpg",
            public / f"{letter_id}.jpg",
        )
        samples.append(
            {
                "id": letter_id,
                "title": title,
                "image": f"/demo/{letter_id}.jpg",
                "analysis": results[letter_id].model_dump(mode="json"),
            }
        )
    templates = [t.model_dump(mode="json") for t in TEMPLATES.values()]
    demo = FRONTEND / "src" / "demo"
    demo.mkdir(exist_ok=True)
    for name, data in (("samples", samples), ("templates", templates)):
        text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
        (demo / f"{name}.json").write_text(text, "utf-8")
    print(f"wrote {len(samples)} samples and {len(templates)} templates to {demo}")


if __name__ == "__main__":
    main()
