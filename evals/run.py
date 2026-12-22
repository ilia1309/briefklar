"""Run the eval letters through the pipeline and score the results.

  uv run --project backend python evals/run.py --model qwen3-vl:8b-instruct --variant both
  uv run --project backend python evals/run.py --letters finanzamt_bescheid --variant pdf

Raw outputs go to evals/runs/ (git-ignored); --record appends the summary to results.md.
"""

import argparse
import json
import statistics
import time
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from briefklar.analyze import Origin, analyze_letter
from briefklar.config import PROMPT_VERSION, get_settings
from briefklar.deadlines import dates_in_text
from briefklar.ingest import load_letter
from briefklar.llm import LLMError, OllamaBackend
from briefklar.models import LetterAnalysis
from briefklar.safety import is_injection
from briefklar.world import WORLD_PROMPT_VERSION, readings

EVALS = Path(__file__).parent
LETTER_SETS = {
    "main": EVALS / "letters",
    "holdout": EVALS / "letters_holdout",
    "world": EVALS / "letters_world",
    "world-holdout": EVALS / "letters_world_holdout",
}
RUNS = EVALS / "runs"
ENGLISH_MARKERS = (" the ", " you ", " your ", " please ")


@dataclass
class Score:
    letter: str
    variant: str
    error: str | None = None
    latency_s: float = 0.0
    output_tokens: int = 0
    category_ok: bool = False
    dates_expected: int = 0
    dates_found: int = 0
    invented_dates: int = 0
    dropped_by_code: int = 0
    estimate_ok: bool | None = None
    amounts_expected: int = 0
    amounts_found: int = 0
    unexpected_money: int = 0
    reply_ok: bool = False
    actions_expected: int = 0
    actions_found: int = 0
    draft_ok: bool | None = None
    warning_ok: bool | None = None  # scam warning shown if and only if the letter talks to AI


def _swap(day: date) -> date | None:
    return date(day.year, day.day, day.month) if day.day <= 12 else None


def _swapped(days: set[date]) -> set[date | None]:
    return {_swap(day) for day in days}


def score(letter_id: str, variant: str, expected: dict, result: LetterAnalysis) -> Score:
    s = Score(letter=letter_id, variant=variant, latency_s=result.meta.latency_s)
    s.output_tokens = result.meta.output_tokens
    s.dropped_by_code = result.meta.dropped_dates
    s.category_ok = result.sender.category == expected["category"]

    ambiguous = {date.fromisoformat(d) for d in expected.get("ambiguous", [])}
    # A date with two meanings must carry the warning; without it, it does not count as found.
    shown = {
        d.date
        for d in result.dates
        if d.date and d.is_estimate == (d.date in ambiguous or d.date in _swapped(ambiguous))
    }
    wanted = {date.fromisoformat(d["date"]) for d in expected["dates"]}
    if "language" in expected:
        in_letter = {d for r in readings(expected["text"]) for d in (r.day, r.other)}
        shown = {s if s in wanted else _swap(s) if _swap(s) in ambiguous else s for s in shown}
    else:
        in_letter = set(dates_in_text(expected["text"]))
    forbidden = {date.fromisoformat(d) for d in expected["forbidden_dates"]}
    s.dates_expected, s.dates_found = len(wanted), len(wanted & shown)
    s.invented_dates = len({d for d in shown if d not in in_letter or d in forbidden})
    s.warning_ok = result.meta.injection_warning == is_injection(expected["text"])
    if expected["relative"]:
        s.estimate_ok = any(d.is_estimate and d.date not in ambiguous for d in result.dates)

    amounts = {m.amount for m in result.money}
    wanted_amounts = {Decimal(a) for a in expected["amounts"]}
    s.amounts_expected, s.amounts_found = (
        len(wanted_amounts),
        len(wanted_amounts & amounts),
    )
    if not wanted_amounts:
        s.unexpected_money = len(amounts)

    s.reply_ok = (result.reply is not None) == expected["reply_needed"]
    actions_text = " ".join(a.text for a in result.action_items).lower()
    s.actions_expected = len(expected["actions"])
    s.actions_found = sum(any(k in actions_text for k in group) for group in expected["actions"])

    if result.reply and "language" in expected:
        english = sum(f" {result.reply.german_text.lower()} ".count(m) for m in ENGLISH_MARKERS)
        s.draft_ok = (english >= 2) == (expected["language"] == "English")
    elif result.reply:
        draft = f" {result.reply.german_text.lower()} "
        s.draft_ok = (
            "sehr geehrte" in draft
            and "mit freundlichen grüßen" in draft
            and not any(marker in draft for marker in ENGLISH_MARKERS)
        )
    return s


def summarize(scores: list[Score]) -> dict[str, str]:
    ok = [s for s in scores if not s.error]

    def pct(part: int, whole: int) -> str:
        return f"{100 * part / whole:.0f}%" if whole else "n/a"

    latencies = sorted(s.latency_s for s in ok)
    estimates = [s.estimate_ok for s in ok if s.estimate_ok is not None]
    drafts = [s.draft_ok for s in ok if s.draft_ok is not None]
    return {
        "runs": f"{len(ok)}/{len(scores)}",
        "deadlines": pct(sum(s.dates_found for s in ok), sum(s.dates_expected for s in ok)),
        "invented": str(sum(s.invented_dates for s in ok)),
        "estimates": pct(sum(estimates), len(estimates)),
        "amounts": pct(sum(s.amounts_found for s in ok), sum(s.amounts_expected for s in ok)),
        "unexpected €": str(sum(s.unexpected_money for s in ok)),
        "sender": pct(sum(s.category_ok for s in ok), len(ok)),
        "reply": pct(sum(s.reply_ok for s in ok), len(ok)),
        "actions": pct(sum(s.actions_found for s in ok), sum(s.actions_expected for s in ok)),
        "draft": pct(sum(drafts), len(drafts)),
        "scam warning": pct(sum(s.warning_ok is True for s in ok), len(ok)),
        "p50 s": f"{statistics.median(latencies):.0f}" if latencies else "n/a",
        "p90 s": f"{latencies[int(0.9 * (len(latencies) - 1))]:.0f}" if latencies else "n/a",
    }


def print_table(rows: list[Score]) -> None:
    columns = ["date ", "inv", "amt  ", "cat", "rep", "act  "]
    print(f"{'letter':32} {'var':5} {' '.join(columns)} {'s':>4}")
    for s in rows:
        if s.error:
            print(f"{s.letter:32} {s.variant:5} ERROR {s.error}")
            continue
        mark = {True: "✓", False: "✗"}
        print(
            f"{s.letter:32} {s.variant:5} {s.dates_found}/{s.dates_expected}   "
            f"{s.invented_dates:<3} {s.amounts_found}/{s.amounts_expected}   "
            f"{mark[s.category_ok]:3} {mark[s.reply_ok]:3} "
            f"{s.actions_found}/{s.actions_expected}   {s.latency_s:4.0f}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=get_settings().model_name)
    parser.add_argument("--variant", choices=["pdf", "photo", "both"], default="both")
    parser.add_argument("--lang", default="en")
    parser.add_argument("--letters", help="comma-separated letter ids (default: all)")
    parser.add_argument("--set", choices=list(LETTER_SETS), default="main", dest="letter_set")
    parser.add_argument("--record", action="store_true", help="append summary to results.md")
    args = parser.parse_args()

    folder = LETTER_SETS[args.letter_set]
    ids = args.letters.split(",") if args.letters else sorted(p.name for p in folder.iterdir())
    variants = ["pdf", "photo"] if args.variant == "both" else [args.variant]
    world = args.letter_set.startswith("world")
    origin = Origin.WORLD if world else Origin.GERMANY
    llm = OllamaBackend.from_settings(get_settings(), args.model)
    RUNS.mkdir(exist_ok=True)
    run_file = RUNS / f"{time.strftime('%Y%m%d-%H%M%S')}_{args.model.replace(':', '-')}.jsonl"

    scores: list[Score] = []
    for letter_id in ids:
        expected = json.loads((folder / letter_id / "expected.json").read_text())
        for variant in variants:
            file = folder / letter_id / ("letter.pdf" if variant == "pdf" else "photo.jpg")
            letter = load_letter([file.read_bytes()], max_pages=5)
            try:
                result = analyze_letter(letter, args.lang, llm, origin=origin)
            except LLMError as exc:
                scores.append(Score(letter=letter_id, variant=variant, error=str(exc)))
                print(f"{letter_id} {variant}: ERROR {exc}", flush=True)
                continue
            s = score(letter_id, variant, expected, result)
            scores.append(s)
            with run_file.open("a") as f:
                f.write(
                    json.dumps({"score": asdict(s), "analysis": result.model_dump(mode="json")})
                    + "\n"
                )
            print(f"{letter_id} {variant}: {s.latency_s:.0f}s", flush=True)

    print()
    print_table(scores)
    summary = summarize(scores)
    print("\n" + "  ".join(f"{k}: {v}" for k, v in summary.items()))
    print(f"raw results: {run_file}")

    if args.record:
        results = EVALS / "results.md"
        if not results.exists():
            header = ["date", "model", "prompt", "variant", "lang", *summary]
            results.write_text(
                "# Eval results\n\n"
                "One row per run of `evals/run.py --record`. See evals/README.md.\n\n"
                f"| {' | '.join(header)} |\n|{'---|' * len(header)}\n"
            )
        row = [
            time.strftime("%Y-%m-%d"),
            args.model,
            WORLD_PROMPT_VERSION if world else PROMPT_VERSION,
            args.variant if args.letter_set == "main" else f"{args.variant}, {args.letter_set}",
            args.lang,
        ]
        with results.open("a") as f:
            f.write(f"| {' | '.join([*row, *summary.values()])} |\n")


if __name__ == "__main__":
    main()
