# BriefKlar

**Understand official letters from any country in your language, and draft a reply in theirs.**

People who live in a foreign country get letters from tax offices, immigration offices, landlords, banks and insurers, in a language they are still learning and with deadlines that matter. BriefKlar takes a photo or PDF of a letter and returns:

- who sent it and what kind of letter it is, with how urgent it is
- a short summary in your language (English, Simple German, Spanish, French, Portuguese, Turkish, Arabic, Hindi, Chinese, Russian, Ukrainian, Georgian)
- what you need to do, as a checklist
- every date and deadline, **extracted from the letter and verified in code, never invented**, with a calendar (.ics) export
- amounts, IBAN and payment reference (shown, never stored)
- a draft reply in the language of the letter with a translation; German replies can be downloaded as DIN 5008 .docx/.pdf
- a glossary of hard German terms
- a warning if the letter tries to manipulate AI tools (a scam signal)

The whole interface comes in the same twelve languages, Arabic from right to left.

**Germany and the rest of the world.** You choose where the letter comes from. For Germany, BriefKlar knows the local rules: delivery fiction, typical authorities, letter templates. For other countries it uses general rules that do not depend on one legal system, and it is stricter about what it does not know:

- `04/03/2027` can be 4 March or April 3. If nothing in the letter settles it, BriefKlar shows both dates.
- "within 20 days of the date of this letter" is calculated in code from the letter date and marked as an estimate.
- "10 working days after you receive this" is shown without a date, because it depends on public holidays and on the day the letter arrived.

For German letters it also writes letters from scratch: objection (Widerspruch), deadline extension, payment plan, licence-fee exemption, cancellation and more.

Everything runs **locally with open-source vision models** via [Ollama](https://ollama.com). No paid APIs, and the letter never leaves the machine.

> ⚠️ BriefKlar gives automated explanations and templates, **not legal advice**.

## What it looks like

| A tax letter explained in English | The same letter in Georgian, on a phone |
|---|---|
| <img src="docs/screenshots/letter-english.jpg" width="520" alt="Summary, to-do list, deadlines and amounts of a tax letter in English"> | <img src="docs/screenshots/letter-georgian-phone.jpg" width="240" alt="The same tax letter explained in Georgian on a phone screen"> |

A letter with a hidden instruction for AI tools gets a warning:

<img src="docs/screenshots/scam-warning.jpg" width="640" alt="Red warning above the explanation of a registration letter">

## How it works

```mermaid
flowchart LR
    U[Photo / PDF] --> I[ingest.py<br/>magic bytes, resize,<br/>PDF text layer]
    I --> S[safety.py<br/>remove text aimed at AI]
    S --> L[LLMBackend<br/>Ollama vision model<br/>JSON schema output]
    L --> C[Code-side checks<br/>quote in letter? date in quote?<br/>amount in letter?<br/>relative deadline math]
    C --> R[LetterAnalysis<br/>+ fixed disclaimer]
    R --> W[Next.js web app]
    R --> CLI[CLI]
```

The model only *proposes*; Python code decides what reaches the user:

- **Dates.** Every date must come with a verbatim quote from the letter. Code checks that the quote is really in the letter (when a text layer exists) and that the date is in the quote. Otherwise it is dropped. If the model overlooks a relative deadline or the letter date in a PDF, plain rules read them from the text. Relative deadlines ("innerhalb eines Monats nach Bekanntgabe") are computed in code (letter date + 4 days delivery fiction + period, moved off weekends) and labelled **"estimate, verify"** with the calculation shown.
- **Amounts.** Amounts must appear in the letter text. Placeholder values like `0` are dropped.
- **Prompt injection.** Letter text is data. Paragraphs addressed to AI systems ("Ignoriere alle bisherigen Anweisungen…") are cut from the text layer before the model sees it and can never back a date or amount. For photos, the model copies such text verbatim and code drops anything that came from it. The user gets a scam warning either way.
- **Languages.** The vision model writes good English and German, but it got stuck repeating itself in Georgian. So letters are analysed in English, and a second local model (Gemma 4) translates the explanations into the other languages. Code checks each translated text: all numbers must survive, no new ones may appear, and foreign words must come from the source. A text that keeps failing is shown in English. Dates, amounts, quotes and the reply itself are never translated. I wrote the interface texts in the seven newest languages with an AI model (Claude) and no native speaker has checked them yet.
- **Replies.** The vision model often mixed up who writes to whom when it drafted a reply on the side. Now it only says what the letter asks for, and Gemma 4 writes the German letter in a second step. If a letter only demands money, no reply is drafted: test drafts admitted the debt or promised to pay it, even when told not to.
- **Structured output.** Ollama's `format` gets the Pydantic JSON schema; output is validated with `model_validate_json`, with one repair retry.
- **Privacy.** Files are processed in memory, nothing is stored, and logs contain only request ID, latency, token counts, model and error type.

## Evaluation

18 synthetic letters (fake names, addresses, IBANs) in two variants each: a digital PDF and a simulated phone photo (rotation, shading, blur, noise). They include traps: a letter with no deadline, relative deadlines, and a prompt-injection letter. `evals/run.py` scores every run. See [evals/README.md](evals/README.md) and the full history in [evals/results.md](evals/results.md).

<!-- eval-table -->
Model `qwen3-vl:8b-instruct`, analysis in English, PDF and photo of every letter:

| version | dates found | invented dates | calculated deadlines | amounts | sender | reply needed | actions |
|---|---|---|---|---|---|---|---|
| prompt v1 (first try) | 94% | **2** | 50% | 100% | 100% | 78% | 17% |
| prompt v3 | 100% | 0 | 40% | 94% | 100% | 80% | 93% |
| **prompt v3 + rules in code (current)** | **100%** | **0** | **83%** | 94% | 100% | **97%** | 91% |
<!-- /eval-table -->

The scam warning appeared on the one letter with a hidden AI instruction and on no other (36 of 36 runs right).

The 18 letters were also used to improve the prompt and the rules, so these numbers are optimistic. **On 8 letters written afterwards and scored once (16 runs), the app found 85% of the dates, invented none, and got 50% of the calculated deadlines, 62% of the amounts, 62% of the senders and 88% of the replies right.** The first set of rules did not change any of these numbers compared with prompt v3 alone. Several things changed after that test (deadline and amount fixes, the separate reply step, the rule against replies to payment demands, the scam warning), so a fair new number needs new letters.

A letter takes about 45 to 50 s on a MacBook with M5 and 16 GB (median).

**Letters from other countries** (US, Canada, UK, Ireland, India, Spain, Mexico, France, Italy, Brazil, Netherlands), also synthetic, PDF and photo of each:

| set | runs that finished | dates found | invented dates | calculated deadlines | amounts | sender | reply needed | actions |
|---|---|---|---|---|---|---|---|---|
| 8 letters used for tuning | 16 of 16 | 82% | 0 | 100% | 100% | 94% | 88% | 100% |
| **5 letters scored once at the end** | **9 of 10** | **88%** | **0** | **100%** | **100%** | **100%** | **100%** | **91%** |

The percentages count finished runs only. The tenth run failed: the model repeated itself until the length limit, twice in a row. BriefKlar then shows an error and no result. After that, the second attempt got a penalty for repeating. The failed letter then worked, but the table keeps the first result, and the 5 letters were not scored again. On 3 of the 8 tuning photos the first attempt still runs into the limit, so these take about 3 minutes instead of 40 seconds. Both sets are small and were written at the same time by the same author, so real letters will be harder.

What the numbers led to:

- **v1** obeyed the injection letter (an invented deadline plus a fake 500 € demand), filled empty money lists with `0` entries, rarely listed action items and never wrote a reply. The new prompt and the checks in code address each of these.
- **Relative deadlines** were often quoted correctly but not calculated, because the model left the rule out or translated it. Code now reads the rule from the German quote.
- **One photo failed every time**: the model listed the IBAN as an amount of money. Payment details are now filtered out before validation.
- **False scam warnings**: 7 of 17 harmless PDFs got one, because the model reported footers as "text for AI". The scores did not check this at first. Now only known patterns count, and the warning is scored.
- **Replies admitted debts** when a letter only demanded money. Such letters no longer get a draft.
- **Georgian failed every time** in the demo letters, which the English-only scores had hidden. See "Languages" above.

## Run it

### Docker (one command)

Install [Ollama](https://ollama.com) and pull the models once:

```bash
ollama pull qwen3-vl:8b-instruct && ollama pull qwen3-vl:4b-instruct && ollama pull gemma4:e4b
```

Then start the backend and frontend, and open http://localhost:3000:

```bash
docker compose up --build
```

On Linux without a local Ollama, run Ollama in Docker too (CPU only, slow):

```bash
OLLAMA_HOST=http://ollama:11434 docker compose --profile ollama up --build
```

### Local development

Requirements: [uv](https://docs.astral.sh/uv/), Node.js 20+, [pnpm](https://pnpm.io), make, Ollama.

```bash
make install
```

```bash
make dev-backend
```

```bash
make dev-frontend
```

Command line, on a synthetic sample letter:

```bash
cd backend && uv run python -m briefklar analyze ../evals/letters/beitragsservice_reminder/photo.jpg --lang en
```

Lint, test, evals:

```bash
make lint && make test
```

```bash
cd backend && uv run python ../evals/run.py --variant both
```

### Telegram bot

Create a bot with [@BotFather](https://t.me/BotFather), put the token into `backend/.env` as `TELEGRAM_BOT_TOKEN`, and run (long polling, so no public server is needed):

```bash
cd backend && uv run python -m briefklar bot
```

Send it a photo or PDF of a letter; `/lang` switches the language. Replies come as text plus a `.docx`. Same pipeline, same checks, nothing stored, 5 analyses per user per hour.

### Demo without a backend

`NEXT_PUBLIC_DEMO_MODE=true` builds a static frontend with precomputed analyses of four sample letters in all five languages (generated by `evals/make_demo.py`). This is what the free Vercel deployment uses; see [docs/deploy.md](docs/deploy.md).

## Tech stack

| Part | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, structlog, slowapi, uv, ruff, pytest |
| LLM | Qwen3-VL 8B/4B (instruct) for reading and Gemma 4 E4B for writing replies and translating, via Ollama, behind an `LLMBackend` protocol |
| Documents | pypdf, pypdfium2, Pillow (+HEIC), python-docx, reportlab |
| Frontend | Next.js 16 (App Router), TypeScript, Tailwind CSS 4, types generated from OpenAPI |
| Ops | Docker Compose, GitHub Actions (lint, tests, build, image build, schema drift check) |

## Limitations

- Local 8B models are slow on a laptop (about 45 s per letter on an M-series Mac) and weaker than large hosted models. Georgian, Russian and Ukrainian take 10 to 30 seconds longer. The translation checks catch wrong numbers and foreign words, not every unnatural phrase: the Georgian is understandable but has grammar mistakes, so the app reminds readers that the German letter is what counts.
- For photos there is no text layer, so quotes and amounts cannot be verified against the letter; the prompt and the injection copy are the only guard there.
- The scores measure the English analysis. The translations were only checked by the code and by reading samples, not scored.
- A reply can still be drafted when none is needed, for example for a bill that also explains how to object. Read every draft before sending it.
- Only synthetic letters were used for testing. Real letters vary more.
- Not legal advice. The tool says "you may", "usually", "check with…", never "you will win".

## Project layout

```
backend/    FastAPI app, analysis pipeline, CLI, tests
frontend/   Next.js web app (+ static demo mode)
evals/      synthetic letters, renderer, scoring harness, results
docs/       deployment notes
```

## License

MIT
