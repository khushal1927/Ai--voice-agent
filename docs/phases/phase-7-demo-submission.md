# Phase 7: Demo, Performance Report & Submission

**Owners**: Khushal & Manthan (Joint)  
**Branch**: `main` (post-freeze polish)

## Goal
Deliver a verified, deadline-ready submission by **4 December, 10:30 AM**: performance & cost report, architecture/optimization write-up, clear `README.md`, and a rehearsed live/recorded demo showcasing both happy paths and failure recovery.

## Deliverables
- Performance and cost report completed from [../report-template.md](../report-template.md)
- Short architecture and latency/cost optimization write-up (linked from `README.md`)
- Polished `README.md` with exact setup, env, run, and eval instructions
- Live demo (plus 1080p backup video) showing **at least one failure and recovery** (e.g., Scenario 4 slot conflict or Scenario 9 API timeout)
- Feature freeze checkpoint before rehearsal

## Demo Script (Target: ~3 Minutes)
1. **Normal Booking & Identity Check (~45s)**: Book an appointment, hear verbal summary, confirm, and see DB + Bookings list update.
2. **Barge-In Interruption (~25s)**: Interrupt the agent mid-sentence to switch time; verify immediate audio stop.
3. **Failure & Recovery (~40s)**: Trigger Scenario 4 (slot becomes unavailable at commit time) or Scenario 9 (API timeout → honest message, single retry, handoff offer) and show clean recovery without false confirmation.
4. **KB / Guardrail (~25s)**: Ask an out-of-KB question (admits "I don't know" + offers human) or Hinglish query (Scenario 7).
5. **Metrics & Cost Tour (~30s)**: Show P95 latency (`<=2.0s`), `<800ms` first audio, and **Cost per Successfully Resolved Call**.

## Task Checklist
- [ ] Enforce **Feature Freeze** well ahead of 4 Dec, 10:30 AM; merge verified branches to `main` and tag `v0.1-freeze`.
- [ ] Run full automated suite (`ruff`, `pytest`, `scripts/run_evals.py` on Scenarios 1–10) and record final numbers.
- [ ] Fill out the **Performance & Cost Report** using [../report-template.md](../report-template.md) (task completion, false confirmations, hallucination rate, P95 latency, transfer success, Cost per Successfully Resolved Call).
- [ ] Write a concise architecture & latency/cost optimization summary in `README.md` (streaming, chunking, short spoken prompts, model routing).
- [ ] Polish `README.md` with verified setup, run, and evaluation commands on a clean environment.
- [ ] Rehearse the 5-part demo script (including at least one failure + recovery) 3 times under 3 minutes.
- [ ] Record a clean 1080p backup demo video with audio in case of venue Wi-Fi or API hiccups.
- [ ] Complete final submission check (repo public/accessible, report committed, backup video ready, API credits verified).

## Exit Criteria
- `README.md`, performance & cost report, and architecture write-up are complete and accurate.
- Live demo (and backup recording) cleanly demonstrate booking, barge-in, failure recovery, and Cost per Successfully Resolved Call.

## Risks / Notes
- Protect the 4 Dec, 10:30 AM deadline ruthlessly: if Phase 8 or nice-to-have UI items are incomplete at freeze time, leave them out.
