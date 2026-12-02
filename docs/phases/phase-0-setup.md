# Phase 0: Setup & Backend Skeleton

**Owner**: Khushal & Manthan (Completed)  
**Branch**: `phase-0-setup`

## Goal
Establish a reproducible local development environment, runnable FastAPI service skeleton with `/health`, typed environment configuration, structured JSON logging, linting, and baseline CI.

## Deliverables
- Python virtual environment and pinned `pyproject.toml` / `requirements.txt`
- FastAPI entrypoint with `GET /health` checking app & DB readiness
- Typed settings loader in `backend/app/core/config.py` reading `.env`
- Structured JSON logger in `backend/app/core/logging.py` with request/call correlation IDs
- Working `Makefile` targets (`setup`, `run`, `test`, `lint`), pre-commit hooks, and GitHub Actions CI workflow

## Task Checklist
- [x] Pin Python version (3.11+) and initialize `pyproject.toml` with FastAPI, Uvicorn, Pydantic Settings, Ruff, and Pytest.
- [x] Wire `make setup` to create `.venv`, install backend dependencies, and copy `.env.example` if `.env` is absent.
- [x] Implement `backend/app/core/config.py` using `pydantic-settings` to validate `STT_API_KEY`, `LLM_API_KEY`, `TTS_API_KEY`, `DATABASE_URL`, and `ENV`.
- [x] Implement structured JSON logging in `backend/app/core/logging.py` supporting `call_id` and `turn_id` context fields.
- [x] Create FastAPI app factory in `backend/app/main.py` and register `GET /health` in `backend/app/api/health.py` returning service status, `env`, and timestamp.
- [x] Add initial smoke test `backend/tests/test_health.py` verifying `GET /health` returns HTTP `200` and expected payload.
- [x] Configure `ruff` (lint + format) and `.pre-commit-config.yaml`; wire `make lint`, `make test`, and `make run`.
- [x] Add `.github/workflows/ci.yml` to run lint and unit tests on push and pull requests.

## Exit Criteria
- `make setup && make lint && make test` passes on a clean clone.
- `uvicorn app.main:app` starts and `GET /health` returns `200 OK` with structured logs printed to stdout.
- CI pipeline passes on the `phase-0-setup` branch.

## Risks / Notes
- Keep dependencies minimal in Phase 0; defer heavy ML/audio packages until Phase 1/3 so installs stay fast.
- Ensure `.env` stays untracked and startup fails loudly only when required runtime keys are missing for active endpoints (allow `/health` without live API keys in CI).
