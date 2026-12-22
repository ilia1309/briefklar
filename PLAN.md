# BriefKlar: Project Plan

> Status: **draft v2, waiting for approval** (2026-12-04)
> Brief: explain German official letters to international students/expats in their language and draft a formal German reply.
> **Constraint: €0 budget.** Portfolio/CV project. No paid APIs, no paid hosting, no paid services.

---

## 1. Key decisions

| # | Decision | Choice | Why |
|---|---|---|---|
| D1 | Monorepo layout | `backend/`, `frontend/`, `evals/`, `docs/` | As in brief |
| D2 | Python | 3.12 managed by `uv` (system has 3.15; uv installs 3.12 per project, free) | Stable, all libs support it |
| D3 | Package layout | `backend/src/briefklar/` (src layout), run as `python -m briefklar` | Standard packaging, no accidental CWD imports |
| D4 | **LLM runtime** | **Local models via Ollama** (free, open source) on your M5 / 16 GB. Python lib `ollama` | €0, and nothing leaves the machine: the privacy story becomes "your letter never leaves your computer" |
| D5 | **Provider-agnostic LLM layer** | `LLMBackend` protocol (`analyze(images, text, schema) -> result + usage`). Implementations: `OllamaBackend` (real), `FakeBackend` (tests). A hosted backend (Claude, etc.) is one extra file later if you ever get credits; **not built now** | Clean architecture, testable, and swapping models is a talking point in interviews |
| D6 | Model choice | Pick the best **vision** model that fits 16 GB RAM (≈ 7–12B params, 4-bit). Shortlist 2–3 candidates in Phase 1, choose by **eval scores** in Phase 2. Model name in config. A smaller text model is the "fast mode" | Decided by data, not by guessing |
| D7 | Structured output | Ollama `format=<JSON schema>` generated from the Pydantic model (`LetterAnalysis.model_json_schema()`), then `model_validate_json()`. On validation failure: one repair retry, then a clear error | Constrained decoding gives valid JSON even from small models |
| D8 | PDFs | Digital PDFs: extract the **text layer** (`pypdf`) and render pages to images (`pypdfium2`), send both. Scanned PDFs: images only. Page limit in config (default 5) | Small local models read clean text far better than page images |
| D9 | Images | Pillow: EXIF-rotate, grayscale/contrast option, resize so long edge ≤ 1500 px. HEIC via `pillow-heif` | Faster local inference |
| D10 | **Deadlines (code-enforced)** | LLM returns each date with a **verbatim source quote**; Python verifies the quote appears in the text (fuzzy match for OCR/photo noise) and the date matches the quote. Unverifiable → dropped and counted. Relative deadlines ("innerhalb eines Monats nach Bekanntgabe") computed in Python (incl. the 3-day *Bekanntgabefiktion*), shown with calculation, flagged "estimate — verify" | Small models hallucinate more, so the guarantee must come from code |
| D11 | Sensitive data | IBAN/reference shown to the user only; `redact()` for anything logged; no persistence | DSGVO by default |
| D12 | Logging | `structlog` JSON: request ID, latency, token counts, model, error type. Never content | Brief requirement |
| D13 | Prompt | `prompts/analyze_letter.v1.md`, version in every result and eval run | Prompt changes tracked against eval results |
| D14 | Languages | `SUPPORTED_LANGUAGES` in config (`en`, `de-simple`, `ka`, `ru`, `uk`). Georgian quality on small local models may be weak: measured in evals, documented honestly | One-line change to add a language |
| D15 | Rate limiting (phase 3) | `slowapi` (in-memory, per IP) | Simple |
| D16 | Frontend | Next.js (App Router) + TypeScript + Tailwind, `pnpm` | Brief |
| D17 | Reply export (phase 4) | `python-docx` (.docx) + PDF via a free library (choose in phase 4) in DIN 5008 layout | Server-side layout control |
| D18 | Tests | `pytest`; unit tests use `FakeBackend`; real-model tests marked `@pytest.mark.local_llm`, skipped unless Ollama is running | Fast, deterministic CI |
| D19 | CI | GitHub Actions (free for public repos): ruff + pytest + frontend lint/build | Green badge on the README for your CV |
| D20 | **Public demo (free)** | Frontend deployed to Vercel Hobby (free) in **demo mode**: precomputed analyses of the synthetic letters, clearly labelled. Real analysis runs locally (`docker compose up`: backend + frontend + Ollama) | Hosting an LLM is not free; a demo + 1-minute video + good README is what recruiters actually look at |

**Dropped because of €0 budget:** Claude/OpenAI APIs, paid hosting, waitlist + Postgres, Plausible analytics, Sentry, custom domain, cost-per-letter tracking in €. Cost guardrails (Phase 5) become *performance* guardrails (timeouts, max pages, max image size).

### Trade-offs to be honest about
- **Quality:** a 7–12B local model is clearly weaker than frontier APIs, especially for Georgian and formal German drafting. The evals will show exactly how big the gap is; that measurement *is* the AI-engineering part of the project.
- **Speed:** expect roughly 20–90 s per letter on an M5 with 16 GB (measured in Phase 2). The "< 20 s" target is replaced by "< 60 s p90 locally".
- **RAM / disk:** one model ≈ 5–9 GB download; you have 305 GB free. Close heavy apps while running it.

### ❓ Open questions
1. **Install Ollama?** It's a free macOS app (`brew install ollama` or the installer from ollama.com) plus 5–9 GB per model. OK to install it in Phase 1?
2. **Public GitHub repo?** For a CV it should be public (also gives free CI). OK to create one at the end of Phase 0? (You'd create it or I'd use `gh` if you're logged in.)
3. **Photo variants for evals:** besides clean synthetic PDFs, also generate "phone photo" versions (rotation, shadow, noise)? Default: yes, a few.
4. **Simple German:** target "Einfache Sprache" (≈ B1) rather than strict "Leichte Sprache"? Default: yes.

---

## 2. Output schema (Pydantic, phase 1)

```
LetterAnalysis
├── meta: prompt_version, model, target_language, page_count, latency_s
├── sender: name, category (enum: finanzamt, beitragsservice, auslaenderbehoerde,
│           krankenkasse, jobcenter, landlord, university, bank, buergeramt, other),
│           letter_type, reference_number | None
├── summary: str (3–5 sentences, target language)
├── action_items: list[ActionItem(text, due_date_ref | None)]
├── dates: list[ExtractedDate(kind: letter_date|due_date|appointment|other,
│           date | None, source_quote, verified: bool, is_estimate, calculation | None)]
├── urgency: Urgency(level: low|medium|high, reason)
├── money: list[MoneyItem(amount: Decimal, currency, purpose, iban | None, payment_reference | None)]
├── reply: ReplyDraft(needed, german_text | None, translation | None, placeholders) | None
├── glossary: list[GlossaryTerm(term, explanation)] (3–8)
└── disclaimer: str (fixed, localized text from config, NOT LLM-generated)
```

Implementation note: a small model may do better with **two calls** (1: German extraction of facts/dates/amounts; 2: explanation + reply in the target language) than one big call. Phase 2 evals decide.

---

## 3. Phases

Each phase ends with: tests green, `ruff` clean, summary + Python notes, exact run commands, commit(s), **stop and wait**.

### Phase 0: Plan & scaffold
- [x] `git init`, `.gitignore`, `.editorconfig`, MIT license
- [x] `PLAN.md`, `CLAUDE.md`, `README.md` (setup steps)
- [x] `backend/`: `uv init`, deps (`fastapi`, `uvicorn`, `pydantic`, `pydantic-settings`, `structlog`), dev deps (`pytest`, `ruff`, `httpx2`); structlog deferred to Phase 3
- [x] `config.py` (`Settings`; `APP_NAME = "BriefKlar"`)
- [x] `GET /health` + test
- [x] `frontend/`: `pnpm create next-app` (TS, Tailwind, App Router, ESLint), placeholder page
- [x] `.env.example`: `OLLAMA_HOST`, `MODEL_NAME`, `FAST_MODEL_NAME`, `MAX_UPLOAD_MB`, `MAX_PAGES`, `LOG_LEVEL`
- [x] `Makefile`: `lint`, `test`, `dev-backend`, `dev-frontend`
- [x] GitHub Actions CI workflow
- **Done when:** `make lint && make test` pass; `/health` returns `{"status":"ok"}`; Next.js page loads.

### Phase 1: Core pipeline as a CLI
- [x] Install Ollama + pull candidate model (`qwen3-vl:8b-instruct`; more candidates in Phase 2)
- [x] `models.py` (schema above), `ingest.py` (magic-byte type detection, image preprocessing, PDF text layer + page rendering, multi-photo letters)
- [x] `llm.py`: `LLMBackend` protocol, `OllamaBackend` (streaming, retry on invalid JSON); `FakeBackend` lives in `tests/`
- [x] `prompts/analyze_letter.v1.md`
- [x] `deadlines.py`: quote verification, relative-deadline calculation
- [x] `analyze.py` pipeline; CLI `python -m briefklar analyze letter.pdf --lang en [--model NAME] [--json]` (`typer` + `rich`)
- [x] Unit tests: ingest, deadline math, schema validation, pipeline with `FakeBackend`
- **Done when:** a synthetic letter produces all 9 sections; latency printed.

**Phase 1 findings** (sample Beitragsservice letter, M5 / 16 GB, 2026-12-04):

| Setup | Latency | Output tokens | Result |
|---|---|---|---|
| `qwen3-vl:8b` (thinking variant, `think=False` is ignored) | 267 s | 5,593 | dates OK; wrong sender category, missing IBAN, needless reply |
| same, after prompt fixes + compact JSON | 64–80 s | 1,400–1,800 | still spends ~4,600 chars on hidden thinking |
| `qwen3-vl:8b-instruct` | **25 s** (en), 28 s (ru), 35 s (de-simple) | ~560 | all key facts correct, 0 dropped dates, deterministic |
| `qwen3-vl:8b-instruct`, Georgian | timeout | 4,000 (cap) | **fails**: ungrammatical Georgian, then a repetition loop; `repeat_penalty` 1.1 didn't help |

Lessons: pick instruct (non-thinking) variants; ask for compact JSON (indentation tripled token count); normalize German number formats in code ("55,08") instead of hoping the model complies (it caused a retry on every call).
Georgian was solved on 2026-12-22 by analysing in English and translating with Gemma 4 (`translate.py`). Also seen then: Russian run returned no action items, model misses "Beitragsnummer" as reference number, and wording like "you must pay" vs the RDG wording rule.

### Phase 2: Evals (the core of the CV story)
- [x] 18 synthetic letters (Finanzamt, Beitragsservice incl. Mahnung, Ausländerbehörde appointment, Krankenkasse, Nebenkostenabrechnung, Rückmeldung, Inkasso, Jobcenter, a "no deadline" trap, a prompt-injection trap). Fake names/addresses/IBANs only. Generated HTML → PDF (+ photo variants)
- [x] `expected.yaml` per letter (sender category, dates by kind, amounts, required actions, reply_needed)
- [x] `evals/run.py` scores: deadline accuracy, **invented deadlines (target 0)**, amount accuracy, action-item recall (local LLM judge + keyword fallback), German draft checks (formal "Sie", salutation/closing, no English), latency p50/p90, tokens
- [x] Model comparison table (2–3 local models × 1–2 prompt variants) → `evals/results.md`
- **Done when:** baseline + model comparison recorded; best model set as default.

### Phase 3: API
- [x] `POST /analyze` (multipart `files[]`, `lang`, `mode` = quality | fast) → `LetterAnalysis`
- [x] Validation (magic bytes, size, page/image count, language whitelist), error schema `{error: {code, message}}`
- [x] `slowapi` per-IP limit, request-ID middleware, content-free logging
- [x] Long-running request handling: decided on a plain synchronous request + one-slot queue (see below)
- [x] Tests with `FakeBackend` via FastAPI dependency override; OpenAPI → TypeScript types (done in Phase 4)
- **Done when:** `curl -F files=@letter.pdf -F lang=en localhost:8000/analyze` works.

**Phase 3 summary**
- Endpoints: `GET /health`, `GET /languages`, `POST /analyze`. Errors are always `{error: {code, message}}`: 400 `invalid_file`, 413 `file_too_large`, 422 `unsupported_language` / `invalid_request`, 429 `rate_limited`, 502 `model_error`, 503 `busy`.
- Decision (long requests): no job queue/polling. One analysis takes 20–60 s, and Ollama handles one request at a time anyway, so an `asyncio.Semaphore(1)` serialises model calls and a waiting request gets 503 `busy` after `QUEUE_TIMEOUT_S` (120 s). The blocking model call runs in a thread pool so the server stays responsive. Simpler, and nothing has to be stored between requests (privacy rule).
- Logs (structlog, JSON): request ID, method, path, status, ms, model, page count, language, latency, tokens, dropped dates. Never letter content.
- New deps: `structlog`, `slowapi`, `python-multipart`, `httpx2` (dev). All free/open source.
- Run: `make dev-backend`, then `curl -F files=@evals/letters/finanzamt_bescheid/letter.pdf -F lang=en localhost:8000/analyze`. Docs at `localhost:8000/docs`.
- Python notes: `Annotated[Settings, Depends(get_settings)]` is FastAPI dependency injection: FastAPI calls `get_settings()` and passes the result, and tests swap it via `app.dependency_overrides`. `async def` routes run on the event loop, so the slow model call is moved to a thread with `run_in_threadpool`. `asyncio.wait_for(sem.acquire(), timeout)` is a queue with a timeout in one line.

### Phase 4: Web app + templates
- [x] Upload (drag & drop, phone camera `capture="environment"`, multi-photo), language picker, progress indicator
- [x] Result page with all sections, copy buttons, `.ics` calendar export for deadlines
- [x] Reply download as `.docx` + `.pdf` (DIN 5008)
- [x] Templates: Widerspruch, Fristverlängerung, Ratenzahlung, Rundfunkbeitrag-Befreiung, Kündigung, Terminanfrage, Adressänderung, generic (form → LLM fills → Python checks placeholders)
- [x] Disclaimer on every result; Impressum/Datenschutz placeholder pages
- [x] Mobile-first, tested at 375 px (no horizontal overflow)

**Phase 4 summary**
- Backend: `templates.py` (8 templates; form answers are wrapped in `<field>` tags and treated as data), `prompts/draft_reply.v1.md`, `export.py` (DIN 5008-style `.docx` via python-docx and `.pdf` via reportlab; the "Betreff:" line becomes a bold subject without the label). Endpoints: `GET /templates`, `POST /templates/{id}/draft`, `POST /reply/export?format=docx|pdf`. The form is validated *before* waiting for the model slot.
- Frontend (Next.js 16, client components, Tailwind): upload with drag & drop, camera capture and up to 5 photos; language and quality/fast pickers; progress steps with elapsed time; result page with scam warning, summary, to-do checklist, dates with source quotes, "estimate, verify" badges and `.ics` export (3-day reminder), money with copy buttons, editable German reply with placeholder warnings and DOCX/PDF download, glossary, disclaimer. `/templates` page, Impressum/Datenschutz placeholders. Types are generated from the OpenAPI schema (`make api-types`).
- Checked in the browser: a real analysis of the injection letter (4B model) and the templates page; mobile layout at 375 px in demo mode.
- New deps: `python-docx`, `reportlab` (backend); `openapi-typescript` (frontend, dev). All free/open source.
- Run: `make dev-backend` and `make dev-frontend`, then open http://localhost:3000.
- Python notes: `class DraftResult(BaseModel)` + returning it from a route makes FastAPI validate the output and document it in OpenAPI. `io.BytesIO()` is an in-memory file, so exports never touch the disk. `importlib.resources.files("briefklar.prompts")` reads prompt files from inside the installed package.

### Phase 5: Portfolio launch (free)
- [x] Dockerfiles + `docker-compose.yml` (backend, frontend, Ollama) → one-command local run
- [x] Demo mode (prepared); **deploy to Vercel Hobby is left for Ilia** (needs the account): steps in `docs/deploy.md`
- [x] README for recruiters: problem, architecture diagram, eval results table, limitations
- [ ] Screenshots and a short demo GIF (left for Ilia: a screen recording of the demo site)

**Phase 5 summary**
- `docker compose up --build` runs backend + frontend against Ollama on the host (`host.docker.internal`, keeps GPU speed on a Mac); `--profile ollama` runs Ollama in a container too (and pulls the models once), `--profile bot` runs the Telegram bot. Backend image: python:3.12-slim + uv, locked deps, non-root user. Frontend image: Next.js `output: "standalone"` (only the traced files), non-root.
- Docker isn't installed on the dev Mac, so CI builds both images on every push (`docker` job). CI also fails if `frontend/openapi.json` is out of date with the API.
- Demo mode: `NEXT_PUBLIC_DEMO_MODE=true` gives a static site with four synthetic sample letters and precomputed results in all five languages (`evals/make_demo.py`), templates listed but drafting disabled. Works on Vercel Hobby for €0 with no backend. The normal app also offers the samples as one-click test files.
- Guardrails: per-IP rate limit (API), per-user limit (bot), one model call at a time, 10 MB / 5 page limits, output token cap, `busy` after 120 s in the queue.
- New deps: none at runtime (Docker images are free). Base images: `python:3.12-slim`, `node:24-alpine`, `ghcr.io/astral-sh/uv`, `ollama/ollama`.
- Run: `docker compose up --build`, open http://localhost:3000. Demo locally: `NEXT_PUBLIC_DEMO_MODE=true pnpm --dir frontend dev`.
- Python notes: `COPY --from=ghcr.io/astral-sh/uv` copies only the uv binary into the image; `uv sync --locked --no-install-project` installs dependencies first, so Docker caches them across code changes.

### Phase 6 (later, optional): Telegram bot
- [x] Local-only bot (`python-telegram-bot`, long polling from your machine; free) reusing `analyze()`.
- [ ] Create the bot with @BotFather and put the token in `backend/.env` (left for Ilia).

**Phase 6 summary**
- `briefklar/bot.py`: `/start` (language buttons), `/lang`, photo/PDF/image-document handler. Same pipeline and checks as the web app; the answer is HTML (all model text escaped), split under Telegram's 4096-char limit; the reply also comes as `antwort.docx`. In-memory only: the file, the result and the chosen language are never written anywhere; logs hold language, latency and error type only.
- Guardrails: 5 analyses per user per hour (sliding window), one analysis at a time (`asyncio.Lock`), size limit from config. One photo per message (albums are not combined yet).
- New dep: `python-telegram-bot` (free, open source).
- Run: set `TELEGRAM_BOT_TOKEN` in `backend/.env`, then `cd backend && uv run python -m briefklar bot` (needs Ollama), or `docker compose --profile bot up --build`.
- Python notes: `async def` handlers run on one event loop; the blocking model call goes to a thread with `asyncio.to_thread` so the bot keeps answering. `SecretStr` hides the token in logs and reprs; `.get_secret_value()` reads it. `deque` + `popleft()` makes the sliding-window rate limiter O(1) per event.

---

## 4. Success criteria (adapted to €0)

| Criterion | Target | Measured by |
|---|---|---|
| Deadline extraction accuracy | ≥ 90 % | `evals/run.py` |
| Invented deadlines | **0** (enforced by code checks) | `evals/run.py` + trap letter |
| Amounts correct | ≥ 95 % | `evals/run.py` |
| Latency (1–2 pages, M5 16 GB) | p90 < 60 s | `evals/run.py` |
| Money spent | **€0** | — |
| Understandable for non-German speakers | 2–3 friends test it | manual, phase 4 |

---

## 5. Risks

- **Local model too weak** → text-layer extraction, two-step prompting, code-side checks; evals quantify the gap; honest "limitations" section in README.
- **Date hallucination** → quote verification in code + trap letters.
- **Bad photos** → preprocessing + "please retake" signal.
- **Legal (RDG)** → prompt wording rules, fixed disclaimer, eval check for "you will win"/"you must".
- **Prompt injection via letter text** → letter passed as data, schema-constrained output, eval trap.
