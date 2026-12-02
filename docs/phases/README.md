# Phase Plan Overview

Master tracker for building **voice-agent**. Allowed statuses: `Not started` | `In progress` | `Done`.

| Phase | Scope | Status | Checklist |
|---|---|---|---|
| Phase 0 | Repo setup, virtualenv, FastAPI `/health`, config, logging, lint, CI | Not started | [phase-0-setup.md](phase-0-setup.md) |
| Phase 1 | End-to-end streaming STT → LLM → TTS voice loop MVP | Not started | [phase-1-voice-loop-mvp.md](phase-1-voice-loop-mvp.md) |
| Phase 2 | DB schema, seed data, tool schemas, slot state, booking/reschedule/cancel | Not started | [phase-2-booking-brain.md](phase-2-booking-brain.md) |
| Phase 3 | Full streaming, VAD/endpointing, barge-in, fillers, `<800ms` latency | Not started | [phase-3-realtime-quality.md](phase-3-realtime-quality.md) |
| Phase 4 | Backend validation, fallbacks, FAQ KB, guardrails, 15–20 auto evals | Not started | [phase-4-reliability-guardrails.md](phase-4-reliability-guardrails.md) |
| Phase 5 | Mobile-friendly Call UI, bookings, latency/cost & admin call dashboard | Not started | [phase-5-frontend-dashboard.md](phase-5-frontend-dashboard.md) |
| Phase 6 | Standout features evaluation (pick 1–2) behind feature flags | Not started | [phase-6-standout-features.md](phase-6-standout-features.md) |
| Phase 7 | Feature freeze, demo script, backup video, slides, README polish | Not started | [phase-7-demo-submission.md](phase-7-demo-submission.md) |

## Working Conventions
- Work on one phase branch at a time (starting with `phase-0-setup`).
- Check off `- [x]` items inside each phase file as tasks complete and update this status table accordingly.
- Record non-obvious architectural choices and tradeoffs in [../decisions.md](../decisions.md).
