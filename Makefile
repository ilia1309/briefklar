.PHONY: install lint format test dev-backend dev-frontend

install:
	cd backend && uv sync
	cd frontend && pnpm install

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && pnpm lint

format:
	cd backend && uv run ruff format . && uv run ruff check --fix .

test:
	cd backend && uv run pytest

dev-backend:
	cd backend && uv run uvicorn briefklar.api.main:app --reload

dev-frontend:
	cd frontend && pnpm dev
