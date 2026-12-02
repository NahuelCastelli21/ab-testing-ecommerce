.PHONY: install test lint run

install:
	pip install -e ".[dev]"

test:
	pytest -q

lint:
	ruff check .

run:
	python -m abtest run
