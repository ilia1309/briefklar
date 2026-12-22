# Eval results

One row per run of `evals/run.py --record`. See evals/README.md.

| date | model | prompt | variant | lang | runs | deadlines | invented | estimates | amounts | unexpected € | sender | reply | actions | draft | scam warning | p50 s | p90 s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | qwen3-vl:8b-instruct | analyze_letter.v1 | both | en | 36/36 | 94% | 2 | 50% | 100% | 8 | 100% | 78% | 17% | n/a | n/a | 31 | 48 |
| 2026-12-04 | qwen3-vl:8b-instruct | analyze_letter.v2 | both | en | 34/36 | 99% | 0 | 40% | 88% | 0 | 97% | 76% | 93% | n/a | n/a | 39 | 56 |
| 2026-12-04 | qwen3-vl:4b-instruct | analyze_letter.v2 | both | en | 36/36 | 96% | 0 | 0% | 100% | 0 | 97% | 36% | 85% | 100% | n/a | 29 | 35 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_letter.v3 | both | en | 35/36 | 100% | 0 | 40% | 94% | 0 | 100% | 80% | 93% | 100% | n/a | 56 | 148 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules | both | en | 35/36 | 100% | 0 | 60% | 94% | 0 | 100% | 86% | 91% | 100% | n/a | 48 | 80 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_letter.v3 | both, holdout | en | 16/16 | 85% | 0 | 50% | 62% | 0 | 62% | 88% | 80% | 100% | n/a | 38 | 68 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules | both, holdout | en | 16/16 | 85% | 0 | 50% | 62% | 0 | 62% | 88% | 80% | 100% | n/a | 56 | 94 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules, quote fallback (bug: dropped amounts written "Euro") | both | en | 36/36 | 100% | 0 | 83% | 83% | 0 | 100% | 81% | 93% | 100% | n/a | 45 | 59 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules, quote fallback | both | en | 36/36 | 100% | 0 | 83% | 94% | 0 | 100% | 86% | 91% | 100% | n/a | 45 | 59 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules, quote fallback, replies by gemma4 | both | en | 36/36 | 100% | 0 | 83% | 94% | 0 | 100% | 86% | 91% | 100% | 100% | 44 | 56 |
| 2026-12-22 | qwen3-vl:8b-instruct | v3 + text rules, quote fallback, gemma4 replies, none for payment-only letters | both | en | 36/36 | 100% | 0 | 83% | 94% | 0 | 100% | 97% | 91% | 100% | 100% | 48 | 70 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_world.v1 | both, world | en | 16/16 | 82% | 0 | 100% | 100% | 0 | 94% | 88% | 94% | 100% | 100% | 40 | 45 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_world.v1 | both, world-holdout | en | 9/10 | 88% | 0 | 100% | 100% | 0 | 100% | 100% | 91% | 100% | 100% | 43 | 47 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_world.v1 | both, world | en | 16/16 | 82% | 0 | 100% | 85% | 0 | 94% | 88% | 100% | 100% | 100% | 43 | 168 |
| 2026-12-22 | qwen3-vl:8b-instruct | analyze_world.v1 | both, world | en | 16/16 | 82% | 0 | 100% | 100% | 0 | 94% | 88% | 100% | 100% | 100% | 41 | 168 |
