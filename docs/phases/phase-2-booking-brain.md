# Phase 2: Booking Brain, MCP Tools & Persistence

**Owner**: Manthan *(runs in parallel with Khushal's Phase 1)*  
**Branch**: `manthan/phase-2-booking-brain`

## Goal
Add deterministic appointment intelligence backed by **MongoDB Atlas**, strict identity verification, **verify-before-confirm** execution, commit-time slot re-checking, and an **MCP server** exposing all booking, FAQ, and handoff tools.

## Deliverables
- MongoDB Atlas collections & indexes (`services`, `slots`, `appointments`, `customers`) and seed loader (`data/`, `scripts/seed_db.py`)
- MCP server (`backend/app/tools/mcp_server.py`) exposing `check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, and `handoff`
- Agent tool-calling client wired to invoke tools through the MCP server
- Explicit dialog state `{service, date, time, name, phone, verified, status}` with identity verification and mandatory pre-booking confirmation
- Integration tests covering identity verification, refusal of other customers' data, commit-time slot re-check, idempotency, reschedule, and cancel

## Task Checklist
- [x] Design MongoDB collections (`services`, `slots`, `customers`, `appointments`) with unique active-slot index and unique `idempotency_key` index on `appointments`.
- [x] Create seed data (`data/seed_services.json`, `scripts/seed_db.py`) for services, business hours, and 14 days of bookable slots.
- [x] Implement deterministic backend tool functions (`check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, `handoff`) with mock sandbox adapters for calendar/CRM/messaging.
- [x] Expose `check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, and `handoff` as MCP tools via an MCP server, and route agent tool calls through MCP.
- [x] Implement **identity verification** (`name + phone` or `booking_id`) before reading or modifying any existing appointment, with explicit refusal when a caller requests another customer's data (Scenario 10).
- [x] Enforce **verify-before-confirm**: the agent may only tell the caller an action succeeded after the MCP/backend tool returns `status="ok"`.
- [x] Add **commit-time slot re-check** inside `book` and `reschedule` transactions so if a slot became unavailable mid-conversation, the agent recovers and offers alternatives (Scenario 4).
- [x] Implement slot-filling state `{service, date, time, name, phone, verified, status}` and require verbal summary confirmation before calling `book`.
- [x] Write integration tests in `backend/tests/test_booking_tools.py` for double-booking prevention, commit-time slot conflict, idempotent retries, identity refusal, reschedule, and cancel.

## Exit Criteria
- All 3 workflows (book, reschedule, cancel) execute through MCP tools against real DB persistence with `0` false booking confirmations.
- Unverified callers cannot read or modify another customer's appointment.
- Concurrent or stale slot bookings fail atomically at commit time and return structured alternatives.

## Risks / Notes
- Never trust LLM date strings or availability assumptions—resolve dates and re-verify slot availability inside the DB transaction.
- Keep MCP tool schemas concise so the LLM selects tools accurately within the turn latency budget.
