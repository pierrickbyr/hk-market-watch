PYTHON ?= python3.12
VENV := .venv

.DEFAULT_GOAL := test
.PHONY: install lint format test

install:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -e . --group dev

lint:
	$(VENV)/bin/ruff check src tests
	$(VENV)/bin/ruff format --check src tests

format:
	$(VENV)/bin/ruff format src tests

test:
	$(VENV)/bin/pytest
