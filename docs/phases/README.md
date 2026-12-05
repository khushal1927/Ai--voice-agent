# Phase Plan Overview

Master tracker for **voice-agent** (**Khushal** & **Manthan**), aligned with the **GDG on Campus VCET · PS-01 AI Voice Agent** brief.  
**Deadline**: **5 December, 11:59 PM IST** ([Submission Form](https://forms.gle/jZaEh8n4NYMNFtok6)).  
Allowed statuses: `Not started` | `In progress` | `Done`.

## Phase Tracker

| Phase | Scope | Priority | Owner | Status | Checklist |
|---|---|---|---|---|---|
| Phase 0 | Repo setup, virtualenv, FastAPI `/health`, config, logging, lint, CI | **Must** | Khushal & Manthan | Done | [phase-0-setup.md](phase-0-setup.md) |
| Phase 1 | End-to-end streaming STT → LLM → TTS voice loop MVP | **Must** | **Khushal** | Done | [phase-1-voice-loop-mvp.md](phase-1-voice-loop-mvp.md) |
| Phase 2 | DB schema, identity check, verify-before-confirm, slot re-check, MCP server | **Must** | **Manthan** | Done | [phase-2-booking-brain.md](phase-2-booking-brain.md) |
| Phase 3 | Full streaming, barge-in, P95 `<=2.0s` (`<800ms` goal), Cost per Resolved Call | **Must** | **Khushal** | Done | [phase-3-realtime-quality.md](phase-3-realtime-quality.md) |
| Phase 4 | 10-scenario automated suite, timeout recovery, KB "I don't know", handoff | **Must** | **Manthan** | Done | [phase-4-reliability-guardrails.md](phase-4-reliability-guardrails.md) |
| Phase 5 | Minimal demo Dashboard (Call UI, transcript, bookings, latency/cost panel) | **Should** | **Khushal & Manthan** | Done | [phase-5-frontend-dashboard.md](phase-5-frontend-dashboard.md) |
| Phase 6 | Hinglish & noise handling (Scenario 7) + mock sandbox APIs | **Should** | **Khushal & Manthan** | Done | [phase-6-standout-features.md](phase-6-standout-features.md) |
| Phase 7 | Feature freeze, performance/cost report, failure-recovery demo, README | **Must** | **Khushal & Manthan** | In progress | [phase-7-demo-submission.md](phase-7-demo-submission.md) |
| Phase 8 | Signature Innovation Track: Self-Improving Voice Agent (human-gated proposals + rollback) | **Bonus (Grand Prize)** | **Khushal & Manthan** | Done | [phase-8-innovation-track.md](phase-8-innovation-track.md) |

## Deadline Triage (5 December, 11:59 PM IST)
1. **Must first (Done: Phases 0–4; Active: Phase 7)**: Core voice loop, deterministic DB + MCP booking, 10-scenario evals, and performance report are complete; finalize demo rehearsal, 1080p backup recording, workshop attendance check (5% rubric), and official portal submission.
2. **Delivered (`Should`: Phases 5–6)**: Minimal demo Dashboard, Cost per Successfully Resolved Call (`$0.008011`), and Hinglish/noise handling (Scenario 7) are complete.
3. **Grand Prize Differentiator (`Bonus`: Phase 8)**: Implement the human-gated Self-Improving Voice Agent loop before the 5 December, 11:59 PM IST freeze if demo rehearsal and submission prep stay on schedule.

## Parallel Work & Conflict-Free Ownership

To work simultaneously without merge conflicts, **Khushal** and **Manthan** own separate directories and branches:

| Owner | Owned Directories | Active Branches |
|---|---|---|
| **Khushal** | `backend/app/voice/`, `backend/app/api/ws_voice.py`, `backend/app/core/metrics.py`, `frontend/` (Call Screen & Latency/Cost UI) | `khushal/phase-1-voice-loop`, `khushal/phase-3-realtime`, `khushal/phase-5-call-ui`, `khushal/phase-6-hinglish-stt` |
| **Manthan** | `backend/app/db/`, `backend/app/tools/`, `backend/app/agent/`, `backend/app/api/routes_*.py`, `data/`, `scripts/`, `backend/tests/scenarios/` | `manthan/phase-2-booking-brain`, `manthan/phase-4-guardrails`, `manthan/phase-5-dashboard-api`, `manthan/phase-6-hinglish-prompt` |

### Integration Rules
- **Phase 1 + Phase 2 run in parallel**: Khushal builds the real-time voice loop (`WS /ws/voice`) against a `DialogEngine` interface; Manthan builds the DB, MCP server, booking tools, and `DialogEngine` independently.
- **Phase 3 + Phase 4 run in parallel**: Khushal implements streaming, barge-in, P95 latency, and cost tracking; Manthan builds the 10-scenario automated suite, timeout recovery, KB fallback, and handoff.
- **Shared files** (`backend/app/main.py`, `pyproject.toml`, `.env.example`, `docs/phases/README.md`): Coordinate before editing or update only during branch integration.
- Record non-obvious architectural choices in [../decisions.md](../decisions.md).
