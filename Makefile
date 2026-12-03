.PHONY: install check test web run migrate
install:
	uv sync --frozen
	cd frontend && bun install --frozen-lockfile
check:
	uv run ruff check backend
	uv run ruff format --check backend
	cd frontend && bun run build
	cd frontend && bun run test
test:
	uv run pytest
	cd frontend && bun run test:e2e
web:
	cd frontend && bun run build
run:
	uv run uvicorn aag.main:app --host 127.0.0.1 --port 8000 --no-access-log
migrate:
	uv run alembic upgrade head
