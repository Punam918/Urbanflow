SHELL := /bin/bash
PYTHON ?= python3
UV ?= uv

.PHONY: install install-platform install-ml install-all test lint format typecheck check demo api worker stack down web benchmark clean

install:
	$(UV) sync --extra dev

install-platform:
	$(UV) sync --extra dev --extra platform

install-ml:
	$(UV) sync --extra dev --extra ml --extra edge --extra evaluation

install-all:
	$(UV) sync --all-extras

test:
	$(UV) run pytest -q

lint:
	$(UV) run ruff check .
	$(UV) run ruff format --check .

format:
	$(UV) run ruff check --fix .
	$(UV) run ruff format .

typecheck:
	$(UV) run mypy src/urbanflow

check: lint typecheck test

demo:
	$(UV) run urbanflow serve --demo --host 0.0.0.0 --port 8000

api:
	$(UV) run urbanflow serve --host 0.0.0.0 --port 8000

worker:
	$(UV) run urbanflow run --config configs/cameras/synthetic_intersection.yaml

stack:
	docker compose up --build

down:
	docker compose down -v

web:
	cd web && npm install && npm run dev

benchmark:
	$(UV) run python scripts/benchmark_pipeline.py --frames 300

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage web/dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
