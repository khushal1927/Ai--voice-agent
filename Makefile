.PHONY: setup run test lint

VENV ?= .venv
PYTHON := $(if $(wildcard $(VENV)/Scripts/python.exe),$(VENV)/Scripts/python.exe,$(VENV)/bin/python)

setup:
	@if [ ! -d "$(VENV)" ]; then python -m venv $(VENV); fi
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev]"
	@if [ ! -f ".env" ]; then cp .env.example .env; fi

run:
	$(PYTHON) -m uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check backend
	$(PYTHON) -m ruff format --check backend
