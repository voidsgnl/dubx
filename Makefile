.PHONY: bootstrap dev check test lint

bootstrap:
	bash scripts/bootstrap.sh

dev:
	bash scripts/dev.sh

check:
	bash scripts/check.sh

test:
	uv run pytest

lint:
	uv run ruff check .
