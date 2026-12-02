# voice-agent

A low-latency, reliable, and cost-effective AI Voice Agent for natural appointment booking conversations—handling slot lookup, booking, rescheduling, cancellations, and FAQs.

## Planned Architecture

```
User Audio (Mic / Phone)
  │
  ▼
Voice Gateway (WebSocket + VAD + Barge-in)
  │
  ▼
Streaming STT (Partial & Final Transcripts)
  │
  ▼
LLM + Dialog Manager (Streaming + Tool Calling)
  ├──► Tool Layer (check_slots, book, reschedule, cancel, faq_lookup)
  │       │
  │       ▼
  │    Database & FAQ Knowledge Base (Backend-validated writes)
  ▼
Streaming TTS (Sentence-chunked Audio Output)
  │
  ▼
User Audio Playback + Live Telemetry Dashboard
```

See [docs/architecture.md](docs/architecture.md), [docs/decisions.md](docs/decisions.md), and the [Phase Plan](docs/phases/README.md) for details.

## Repository Layout

- `backend/` — FastAPI app (`api/`, `voice/`, `agent/`, `tools/`, `db/`, `core/`) and `tests/`
- `frontend/` — Call UI, live transcript, bookings, and latency/cost dashboard
- `data/` — FAQ knowledge base and sample clinic/service seed data
- `scripts/` — Setup, seed, and automated dialogue evaluation scripts
- `docs/` — Architecture, ADRs, and phased build plan (`docs/phases/`)

## How to Run

> **Placeholder — Implementation begins in Phase 0 (`phase-0-setup` branch).**

Planned workflow once Phase 0+ is implemented:

```bash
cp .env.example .env
# Fill in STT_API_KEY, LLM_API_KEY, and TTS_API_KEY in .env
make setup
make run
```
