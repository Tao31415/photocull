.PHONY: sync test lint fmt typecheck check build clean

sync:
	uv sync --extra dev

test:
	uv run pytest

lint:
	uv run ruff check src tests
	uv run ruff format --check src tests

fmt:
	uv run ruff format src tests
	uv run ruff check --fix src tests

typecheck:
	uv run mypy src

check: lint typecheck test

build:
	./scripts/build.sh --onefile

clean:
	rm -rf dist build *.build *.dist *.onefile-build .pytest_cache .mypy_cache .ruff_cache
