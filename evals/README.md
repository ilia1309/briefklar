# Evals

Measures how well a model + prompt version reads letters from Germany and from other countries. Everything is synthetic:
fake names, addresses, Aktenzeichen and IBANs. No real letters.

## Files

- `letters_spec.py`: the 18 letters (text plus expected facts: sender category, dates by kind,
  amounts, whether a reply is needed, action keywords, forbidden dates for traps).
- `render.py`: writes `letters/<id>/letter.pdf` (digital PDF with a text layer),
  `photo.jpg` (simulated phone photo: rotation, shading, blur, noise; seeded, so reproducible)
  and `expected.json`.
- `run.py`: runs the pipeline on each letter and variant and scores it. Raw outputs go to
  `runs/` (git-ignored); `--record` appends a summary row to `results.md`.
- `letters_holdout/`: 8 more letters (`holdout_spec.py`), written after the rules and prompts were fixed. They are only
  for a final check and must not be used for tuning.
- `world_spec.py`: letters from other countries, `letters_world/` for practice (8) and `letters_world_holdout/` for
  one final check (5). Run them with `--set world` and `--set world-holdout`.
- `make_demo.py`: builds the frontend demo data: every sample letter in all twelve languages.

## Metrics

| metric | meaning |
|---|---|
| deadlines | expected dates found with the right kind and day (recall) |
| invented | dates shown to the user as exact that are not in the letter, or forbidden by a trap. **Target 0.** |
| estimates | relative deadlines turned into a calculated "estimate, verify" date |
| amounts | expected amounts found |
| unexpected € | amounts shown that are not in the letter |
| sender | sender category correct |
| reply | `reply_needed` matches the expectation |
| actions | expected action keyword groups found in the action items |
| draft | German reply checks: formal "Sie", salutation and closing, no English |
| scam warning | shown if, and only if, the letter contains text aimed at AI tools |
| p50 / p90 | latency in seconds |

## Run

```bash
uv run --project backend python evals/render.py
```

```bash
cd backend && uv run python ../evals/run.py --variant both --record [--model NAME] [--lang en]
```

A full run (36 analyses) takes about 20 minutes on an M-series Mac with the 8B model.
