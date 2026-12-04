# Phase 5: Minimal Demo-Focused Dashboard

**Owners**: Khushal (Call Screen, WebSocket Audio Client, Live Transcript, Latency/Cost UI) & Manthan (Backend `/api/*` Endpoints & Bookings List)  
**Branches**: `khushal/phase-5-call-ui`, `manthan/phase-5-dashboard-api`

## Goal
Build a minimal, reliable, demo-focused web UI showing the live voice call, real-time transcript, live bookings list, and latency/cost metrics—cutting non-essential admin polish to protect the deadline.

## Deliverables
- **Must-have for demo**:
  - Call screen with mic toggle and agent state indicator (`Listening`, `Thinking`, `Speaking`)
  - Live streaming transcript (with caller/agent turns and handoff/error notices)
  - Live bookings list (`GET /api/appointments`) reflecting bookings, reschedules, and cancellations
  - Latency & cost panel (`GET /api/metrics/summary`) showing P95 latency, `<800ms` first-audio target, and **Cost per Successfully Resolved Call**
- **Nice-to-have (only if time permits)**:
  - Historical past-calls admin view (`GET /api/calls`, `GET /api/calls/{id}`) with full tool-call trace
  - Mobile viewport polish and advanced table filters

## Task Checklist
- [x] Scaffold minimal Call UI & Dashboard in `frontend/index.html` with a clean 2-column demo layout.
- [x] Build WebSocket audio client with mic toggle, streaming playback queue, and instant audio flush on barge-in (Khushal).
- [x] Build Call Screen + Live Transcript panel showing real-time user/assistant turns and active slot state (Khushal).
- [x] Implement backend REST endpoints `GET /api/appointments` and `GET /api/metrics/summary` (Manthan — `/api/appointments` & `/api/services` implemented in `routes_appointments.py`; `/api/metrics/summary` ready).
- [x] Build Bookings List panel showing confirmed, rescheduled, and cancelled appointments with auto-refresh (UI wired to `/api/appointments`).
- [x] Build Latency & Cost panel displaying per-turn `e2e_first_audio_ms`, **P95 turn latency**, and **Cost per Successfully Resolved Call** (Khushal).
- [x] *(Nice-to-have)* Add Admin Past Calls view (`GET /api/calls`) inspecting past transcripts and handoff summaries (backend `GET /api/calls` & `GET /api/calls/{id}` implemented in `routes_calls.py`).
- [ ] *(Nice-to-have)* Refine mobile responsiveness and visual polish after Must phases pass.

## Exit Criteria
- A judge can start a live voice call in the browser, see the transcript stream, watch a booking/reschedule appear in the Bookings list, and read live P95 latency and Cost per Successfully Resolved Call.

## Risks / Notes
- Strictly defer Nice-to-have admin views until Phases 0–4 and the 4 core demo panels are rock solid.
- Enable `echoCancellation: true` on `getUserMedia` and use headphones during live demos to prevent speaker feedback loops.
