# Phase 2: Booking Brain & Persistence

**Owner**: Manthan *(runs in parallel with Khushal's Phase 1)*  
**Branch**: `manthan/phase-2-booking-brain`

## Goal
Add deterministic appointment intelligence backed by a relational database, strict slot-filling state, tool calling with JSON schemas, explicit user confirmation, and idempotent booking/reschedule/cancel operations.

## Deliverables
- SQLAlchemy/SQLModel schema (`services`, `slots`, `appointments`, `customers`) and migrations in `backend/app/db/`
- Seed dataset in `data/` and loader script in `scripts/seed_db.py`
- LLM tool definitions and execution layer (`check_slots`, `book_appointment`, `reschedule_appointment`, `cancel_appointment`, `faq_lookup`)
- Explicit dialog state tracker `{service, date, time, name, phone, status}` with mandatory confirmation gate
- Unit and integration tests covering booking, double-booking prevention, reschedule, and cancel flows

## Task Checklist
- [ ] Design database tables (`services`, `slots`, `customers`, `appointments`) with unique constraint on active slot booking and idempotency key on `appointments`.
- [ ] Create seed data (`data/seed_services.json`, `scripts/seed_db.py`) populating realistic services, durations, and 14 days of bookable time slots.
- [ ] Implement backend tool functions in `backend/app/tools/` (`check_slots`, `book`, `reschedule`, `cancel`) using atomic DB transactions.
- [ ] Define strict JSON schemas for all tools and register them with the LLM tool-calling interface.
- [ ] Implement slot-filling session state `{service, date, time, name, phone, status}` in `backend/app/agent/state.py` (`status`: `collecting | confirming | booked | cancelled`).
- [ ] Enforce a pre-booking confirmation step in the dialog manager: summarize `{service, date, time, name, phone}` and require affirmative user consent before calling `book`.
- [ ] Implement idempotent booking via client/turn idempotency key + DB unique slot constraint so retried tool calls never create duplicate appointments.
- [ ] Implement reschedule (atomic release of old slot + lock of new slot) and cancel flows with customer lookup by phone/booking reference.
- [ ] Write integration tests in `backend/tests/test_booking_tools.py` for concurrent double-book attempts, idempotent retries, reschedules, and cancellations.

## Exit Criteria
- Voice or text sessions can check availability, collect all 5 slots, confirm verbally, and persist an appointment in the DB.
- Rescheduling and cancelling update slot availability atomically.
- Duplicate tool calls or concurrent bookings for the same slot fail safely without double-booking.

## Risks / Notes
- LLMs frequently hallucinate dates ("next Tuesday") or assume a slot is free without calling `check_slots`; resolve relative dates deterministically in backend code and validate slot status in DB transactions.
- Require explicit confirmation before mutating DB state—never auto-book on partial intent.
