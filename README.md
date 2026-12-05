# voice-agent

A low-latency, reliable, and cost-effective AI Voice Agent for natural appointment booking conversations—handling slot lookup, booking, rescheduling, cancellations, FAQs, Hinglish code-mixed speech, and human handoff.

## Architecture

```text
User Audio (Browser Mic / Text via WS /ws/voice)
  │
  ▼
Voice Gateway (backend/app/api/ws_voice.py — VAD + Barge-in + Fillers)
  │
  ▼
Streaming STT (backend/app/voice/stt.py — Deepgram en-IN / Mock)
  │
  ▼
BookingDialogEngine (backend/app/agent/dialog_engine.py — Slot State + Verify-Before-Confirm)
  ├──► MCPServer & MCPToolClient (backend/app/tools/mcp_server.py — check_slots, book, reschedule, cancel, faq_lookup, handoff)
  │       │
  │       ▼
  │    BookingStore (MongoDB Atlas / In-Memory Fallback) + Grounded FAQ (data/faq.json) + Sandbox Adapters
  ▼
Sentence Chunker + Streaming TTS (backend/app/voice/chunker.py, tts.py)
  │
  ▼
Demo Dashboard & Telemetry (frontend/index.html, /api/appointments, /api/metrics/summary, /api/calls)
```

See [docs/architecture.md](docs/architecture.md), [docs/performance-report.md](docs/performance-report.md), [docs/decisions.md](docs/decisions.md), [docs/khushal-walkthrough.md](docs/khushal-walkthrough.md), [docs/manthan-walkthrough.md](docs/manthan-walkthrough.md), and the [Phase Plan](docs/phases/README.md) for details.

## Performance, Reliability & Cost Summary

- **Task Completion Rate**: `100.0%` across all 10 standard scenarios (`scripts/run_evals.py`)
- **False Booking Confirmations**: `0` (verify-before-confirm + atomic commit-time slot re-check)
- **Unsupported Hallucination Rate**: `0.0%` (grounded `data/faq.json` + explicit `"I don't know"` fallback)
- **Handoff Success Rate**: `100.0%` (context summary + unavailable-human fallback)
- **Live P50 First-Audio Latency**: **`483.7 ms`** (`<800ms` goal via persistent HTTP keep-alive + sentence-chunked streaming TTS)
- **Cost per Successfully Resolved Call**: **`$0.008011`** (`<1 cent/call` measured over 4 resolved calls / 18 turns)

Key optimizations: persistent `httpx.AsyncClient` connection pooling (cut live first-audio latency 3.17x from `1,533 ms` to `483.7 ms`), clause-boundary TTS chunking (`chunker.py`), barge-in task cancellation (`ws_voice.py`), and concise 1–2 sentence spoken replies. See [docs/performance-report.md](docs/performance-report.md) for the full breakdown.

## Repository Layout

- `backend/` — FastAPI app (`api/`, `voice/`, `agent/`, `tools/`, `db/`, `core/`) and `tests/` (`scenarios/`, `test_*.py`)
- `frontend/` — Call UI, live transcript, bookings list, and latency/cost dashboard (`index.html`, `mic-test.html`)
- `data/` — FAQ knowledge base (`faq.json`), clinic seed data (`seed_services.json`), and Hinglish samples (`hinglish_samples.json`)
- `scripts/` — Database seed script (`seed_db.py`) and 10-scenario evaluation runner (`run_evals.py`)
- `docs/` — Architecture, ADRs, walkthroughs, and phased build plan (`docs/phases/`)

## Setup & Run

```bash
cp .env.example .env
# Optional: fill STT_API_KEY, LLM_API_KEY, TTS_API_KEY, and DATABASE_URL in .env
# Leave blank/placeholder for offline mock mode + in-memory seeded store

python -m venv .venv
# Windows: .venv\Scripts\python.exe -m pip install -e ".[dev]"
# Linux/macOS: .venv/bin/python -m pip install -e ".[dev]"

# Seed MongoDB Atlas (optional; app also auto-seeds on startup)
python scripts/seed_db.py

# Start FastAPI server & Demo Dashboard at http://localhost:8000
uvicorn app.main:app --app-dir backend --reload --host 0.0.0.0 --port 8000
```

## Verification & Automated Evaluations

```bash
# Lint & format check
ruff check backend scripts
ruff format --check backend scripts

# Run full pytest suite (unit + integration + 10-scenario tests)
pytest -v

# Run 10-scenario evaluation summary report
python scripts/run_evals.py

# Run 18-turn WebSocket latency & cost benchmark (offline mock or --live)
python scripts/benchmark_turns.py

# Phase 8 Innovation Track: analyze failed/escalated calls & draft human-gated KB proposal
python scripts/analyze_failures.py --input data/sample_failed_calls.json
# Approve & apply with automatic rollback snapshot:
# python scripts/analyze_failures.py --approve data/proposals/proposal_<timestamp>.json
# Instant rollback:
# python scripts/analyze_failures.py --rollback data/proposals/rollback_<timestamp>.json
```
