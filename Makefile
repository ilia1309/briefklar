.PHONY: install lint format test dev-backend dev-frontend api-types

install:
	cd backend && uv sync
	cd frontend && pnpm install

lint:
	cd backend && uv run ruff check . ../evals && uv run ruff format --check . ../evals
	cd frontend && pnpm lint

format:
	cd backend && uv run ruff format . && uv run ruff check --fix .

test:
	cd backend && uv run pytest

dev-backend:
	cd backend && uv run uvicorn briefklar.api.main:app --reload

dev-frontend:
	cd frontend && pnpm dev

# Regenerate frontend/src/lib/api-types.ts after changing API models.
api-types:
	cd backend && uv run python -c "import json; from briefklar.api.main import app; print(json.dumps(app.openapi(), indent=1))" > ../frontend/openapi.json
	cd frontend && pnpm exec openapi-typescript openapi.json -o src/lib/api-types.ts
