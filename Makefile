.PHONY: install check test web run dev-api dev-web worktree-info compose-up compose-down migrate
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
	python3 tools/worktree.py api
dev-api:
	python3 tools/worktree.py dev-api
dev-web:
	cd frontend && bun run dev
worktree-info:
	@python3 tools/worktree.py info
compose-up:
	python3 tools/worktree.py compose up --build -d
compose-down:
	python3 tools/worktree.py compose down
migrate:
	uv run alembic upgrade head
