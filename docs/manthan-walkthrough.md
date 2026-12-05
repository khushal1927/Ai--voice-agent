# Manthan's Implementation Guide (Phases 2, 4, 5 & 6)

This guide documents **Manthan's** deliverables across **Phases 2, 4, 5, and 6**, and how they integrate into Khushal's real-time voice pipeline (`backend/app/api/ws_voice.py` and `frontend/index.html`).

---

## 1. Architecture Summary

```text
WS /ws/voice (Khushal)
  │  websocket.app.state.dialog_engine
  ▼
BookingDialogEngine (backend/app/agent/dialog_engine.py)
  ├─► Validators (backend/app/tools/validators.py — Hinglish dates/times, phones, business hours)
  ├─► MCPToolClient (backend/app/tools/mcp_server.py — 1 auto-retry on TimeoutError)
  │     └─► Official MCPServer ("voice-agent-tools")
  │           ├─► check_slots / book / reschedule / cancel (backend/app/tools/booking.py)
  │           ├─► faq_lookup (backend/app/tools/faq.py -> data/faq.json)
  │           └─► handoff (backend/app/tools/handoff.py)
  ├─► MockSandboxSuite (backend/app/tools/sandbox.py — Calendar, CRM, Messaging)
  └─► BookingStore (backend/app/db/store.py — MongoBookingStore / InMemoryBookingStore)
```

---

## 2. Phase-by-Phase Deliverables

### Phase 2: Booking Brain, MCP Tools & Persistence (`manthan/phase-2-booking-brain`)
- **Database Store & Indexes (`backend/app/db/models.py`, `backend/app/db/store.py`)**:
  - `MongoBookingStore` (`pymongo.AsyncMongoClient`) creates unique indexes on `services.service_id`, `slots.(service_id, date, time)`, `customers.phone`, `appointments.booking_id`, `appointments.idempotency_key`, and a partial unique index on `appointments.slot_id` for active bookings (`confirmed`, `rescheduled`).
  - `InMemoryBookingStore` mirrors the exact same atomic slot locks and idempotency guarantees for zero-dependency CI and offline testing.
- **Seed Data & CLI (`data/seed_services.json`, `backend/app/db/seed.py`, `scripts/seed_db.py`)**:
  - Seeds 4 dental services, 14 days of bookable Mon–Sat slots (384 slots), and sample appointments (`BK-RAHUL1`, `BK-VIKRAM`).
- **MCP Server (`backend/app/tools/mcp_server.py`)**:
  - Uses `mcp.server.mcpserver.MCPServer` to expose `check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, and `handoff`.
- **Identity Verification, Verify-Before-Confirm & Commit-Time Re-Check (`backend/app/tools/booking.py`, `backend/app/agent/dialog_engine.py`)**:
  - Enforces `name + phone` or `booking_id` verification before reading/modifying bookings.
  - Requires explicit verbal summary confirmation (`status == "confirming"`) before calling `book`.
  - Atomically locks slots (`available -> booked`) at commit time and returns nearest alternatives on races (`Scenario 4`).

### Phase 4: Reliability, Guardrails & Automated Evals (`manthan/phase-4-guardrails`)
- **Deterministic Validators (`backend/app/tools/validators.py`)**: Normalizes 10-digit phones, relative English/Hinglish dates (`kal`, `aaj`, `somvar`), times (`subah 11 baje`, `4 PM`), and clinic hours (`Mon–Sat 09:00–18:00`).
- **Grounded FAQ (`data/faq.json`, `backend/app/tools/faq.py`)**: Answers strictly from `data/faq.json` and replies *"I don't know"* + human receptionist offer when out-of-KB (`Scenarios 1 & 2`).
- **Timeout Recovery (`MCPToolClient.call_tool`)**: Retries once automatically on `TimeoutError`; if retry fails, reports honest failure without false confirmation and offers human handoff (`Scenario 9`).
- **Human Handoff (`backend/app/tools/handoff.py`)**: Produces structured call summaries (`intent`, `slots`, `reason`) and queues callback tickets (`TKT-*`) when no human is available (`Scenario 8`).
- **10-Scenario Automated Suite (`backend/tests/scenarios/runner.py`, `backend/tests/scenarios/test_scenarios.py`, `scripts/run_evals.py`)**: Verifies Scenarios 01–10 in `pytest` and via CLI (`100%` completion, `0` false confirmations, `0%` hallucinations, `100%` handoff success).

### Phase 5: Dashboard Backend APIs (`manthan/phase-5-dashboard-api`)
- **`backend/app/api/routes_appointments.py`**: `GET /api/appointments` (live bookings table in `frontend/index.html`) and `GET /api/services`.
- **`backend/app/api/routes_calls.py`**: `GET /api/calls` and `GET /api/calls/{call_id}` exposing persisted transcripts, slot snapshots, and tool-call traces.
- **`backend/app/main.py`**: Attaches `BookingStore`, `MCPServer`, `MCPToolClient`, and `BookingDialogEngine` to `app.state`.

### Phase 6: Hinglish & Sandbox Verification (`manthan/phase-6-hinglish-prompt`)
- **Hinglish Prompt & Slot Extraction**: Updated `VOICE_SYSTEM_PROMPT` (`backend/app/agent/llm.py`) and `HINGLISH_VOICE_SYSTEM_PROMPT` (`backend/app/agent/dialog_engine.py`), plus `data/hinglish_samples.json`.
- **Mock Sandbox Suite (`backend/app/tools/sandbox.py`, `backend/tests/test_hinglish_sandbox.py`)**: Logs non-blocking Calendar, CRM, and SMS/WhatsApp payloads on every booking/reschedule/cancel.

### Phase 8: Signature Innovation Track — Self-Improving Voice Agent
- **Failure Analyzer & Proposal Engine (`backend/app/agent/self_improve.py`, `scripts/analyze_failures.py`, `backend/app/api/routes_proposals.py`)**:
  - Scans persisted or sample call transcripts (`data/sample_failed_calls.json`), groups out-of-KB, timeout, and escalation gaps into themes, and synthesizes candidate FAQ entries + regression tests.
  - Validates every draft proposal in an isolated temporary directory against all 10 standard scenarios + new regression tests (`0` regressions allowed) before saving `data/proposals/proposal_<timestamp>.json` as `pending_approval`.
  - Requires explicit operator approval (`--approve` or `POST /api/proposals/{id}/approve`), saves a rollback snapshot (`data/proposals/rollback_<timestamp>.json`), and supports one-command rollback (`--rollback`).
