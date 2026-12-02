# Phase Plan Overview

Master tracker for building **voice-agent** with **Khushal** and **Manthan** working in parallel. Allowed statuses: `Not started` | `In progress` | `Done`.

## Phase Tracker

| Phase | Scope | Owner | Status | Checklist |
|---|---|---|---|---|
| Phase 0 | Repo setup, virtualenv, FastAPI `/health`, config, logging, lint, CI | Khushal & Manthan | Done | [phase-0-setup.md](phase-0-setup.md) |
| Phase 1 | End-to-end streaming STT → LLM → TTS voice loop MVP | **Khushal** | Not started | [phase-1-voice-loop-mvp.md](phase-1-voice-loop-mvp.md) |
| Phase 2 | DB schema, seed data, tool schemas, slot state, booking/reschedule/cancel | **Manthan** | Not started | [phase-2-booking-brain.md](phase-2-booking-brain.md) |
| Phase 3 | Full streaming, VAD/endpointing, barge-in, fillers, `<800ms` latency | **Khushal** | Not started | [phase-3-realtime-quality.md](phase-3-realtime-quality.md) |
| Phase 4 | Backend validation, fallbacks, FAQ KB, guardrails, 15–20 auto evals | **Manthan** | Not started | [phase-4-reliability-guardrails.md](phase-4-reliability-guardrails.md) |
| Phase 5 | Call UI + transcript (**Khushal**) & Bookings/Admin API + views (**Manthan**) | **Khushal & Manthan** | Not started | [phase-5-frontend-dashboard.md](phase-5-frontend-dashboard.md) |
| Phase 6 | Standout features evaluation (pick 1–2) behind feature flags | **Khushal & Manthan** | Not started | [phase-6-standout-features.md](phase-6-standout-features.md) |
| Phase 7 | Feature freeze, demo script, backup video, slides, README polish | **Khushal & Manthan** | Not started | [phase-7-demo-submission.md](phase-7-demo-submission.md) |

## Parallel Work & Conflict-Free Ownership

To work simultaneously without merge conflicts, **Khushal** and **Manthan** own separate directories and branches:

| Owner | Owned Directories | Active Branches |
|---|---|---|
| **Khushal** | `backend/app/voice/`, `backend/app/api/ws_voice.py`, `backend/app/core/metrics.py`, `frontend/` (Call Screen & Audio Client) | `khushal/phase-1-voice-loop`, `khushal/phase-3-realtime`, `khushal/phase-5-call-ui` |
| **Manthan** | `backend/app/db/`, `backend/app/tools/`, `backend/app/agent/`, `backend/app/api/routes_*.py`, `data/`, `scripts/`, `backend/tests/dialogues/` | `manthan/phase-2-booking-brain`, `manthan/phase-4-guardrails`, `manthan/phase-5-dashboard-api` |

### Integration Rules
- **Phase 1 + Phase 2 run in parallel**: Khushal builds the real-time voice loop (`WS /ws/voice`) using a simple `DialogEngine` protocol; Manthan builds the DB, booking tools, and `DialogEngine` + slot state independently with unit/text tests.
- **Phase 3 + Phase 4 run in parallel**: Khushal tunes streaming, VAD, barge-in, and `<800ms` latency; Manthan hardens validators, fallbacks, FAQ KB, and the 15–20 automated dialogue tests.
- **Shared files** (`backend/app/main.py`, `pyproject.toml`, `.env.example`, `docs/phases/README.md`): Only modify on integration/merge or coordinate before editing to avoid conflicts.
- Record non-obvious architectural choices and tradeoffs in [../decisions.md](../decisions.md).
