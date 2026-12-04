# BriefKlar

**Understand German official letters in your language, and reply in correct formal German.**

International students and expats in Germany get letters from the Finanzamt, Ausländerbehörde, Beitragsservice, Krankenkasse and others written in complicated German. BriefKlar takes a photo or PDF of a letter and returns:

- who sent it and what kind of letter it is
- a short summary in your language (English, Simple German, Georgian, Russian, Ukrainian)
- what you need to do, as a checklist
- every deadline, **extracted from the letter and verified in code, never invented**
- amounts and payment details
- a draft reply in formal German, with a translation
- a glossary of hard German terms

Everything runs **locally with open-source models** (via [Ollama](https://ollama.com)): your letter never leaves your computer.

> Status: early development (Phase 0: scaffold). See [PLAN.md](PLAN.md) for the roadmap.

> ⚠️ BriefKlar gives automated explanations and templates, **not legal advice**.

## Tech stack

| Part | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, uv, ruff, pytest |
| LLM | Local vision models via Ollama, behind a provider-agnostic interface |
| Frontend | Next.js (App Router), TypeScript, Tailwind CSS, pnpm |
| Evals | Synthetic letters with expected facts, scored per model and prompt version |

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Node.js 20+, [pnpm](https://pnpm.io), make.

```bash
make install
cp backend/.env.example backend/.env
```

Run the backend (http://localhost:8000/health, API docs at /docs):

```bash
make dev-backend
```

Run the frontend (http://localhost:3000):

```bash
make dev-frontend
```

Lint and test:

```bash
make lint
make test
```

## Project layout

```
backend/    FastAPI app, analysis pipeline, CLI
frontend/   Next.js web app
evals/      synthetic letters + evaluation harness
docs/       notes and diagrams
```

## License

MIT
