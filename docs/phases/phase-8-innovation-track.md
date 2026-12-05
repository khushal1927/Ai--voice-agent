# Phase 8: Signature Innovation Track — Self-Improving Voice Agent (Grand Prize Differentiator)

**Priority**: Bonus (Grand Prize Differentiator) *(Gate: **Phases 0–6 complete; do alongside/after Phase 7 without risking the 5 Dec, 11:59 PM IST submission**)*  
**Owners**: Khushal & Manthan  
**Branch**: `innovation/phase-8-self-improve`

## Goal
Build the controlled **Self-Improving Voice Agent** loop from Section 6 of the PS-01 brief: analyze failed or escalated call transcripts, group recurring gaps into themes, recommend a new skill or KB fix, generate a regression test, validate a draft config, and require **explicit human operator approval** before deploying (with rollback ready).

## Deliverables
- Transcript analyzer script (`scripts/analyze_failures.py`) reading failed/escalated call logs
- Structured improvement proposal file (`data/proposals/proposal_<timestamp>.json`) with failure themes, proposed KB/prompt diff, and generated regression test
- Validation runner executing the draft config against the 10-scenario suite + new regression test
- Explicit CLI/API approval step (`--approve`) and instant rollback snapshot (`data/proposals/rollback_<timestamp>.json`)

## Task Checklist
- [x] Verify Phases 0–6 are complete and passing before starting Phase 8; keep Phase 7 submission/video protected.
- [x] Write `scripts/analyze_failures.py` (backed by `backend/app/agent/self_improve.py`) to scan stored call transcripts for failed, timed-out, or human-escalated calls and group recurring gaps into themes.
- [x] Generate a candidate KB entry or prompt adjustment plus a matching regression test case (`data/proposals/proposal_<timestamp>.json`).
- [x] Validate the draft config against all existing 10 scenarios + the new regression test in an isolated dry-run (must not regress any passing scenario).
- [x] Output a human-readable proposal artifact requiring **explicit operator approval** before writing to `data/faq.json` or active prompt config.
- [x] Save a timestamped rollback snapshot (`data/proposals/rollback_<timestamp>.json`) prior to applying any approved change so production behavior can be reverted in one command (`--rollback`).

## Exit Criteria
- Running the analyzer on sample failed transcripts produces a validated proposal + regression test without touching live config until an operator explicitly approves.
- Rollback restores the prior KB/prompt state cleanly.

## Risks / Notes
- **Safety rule**: Never silently overwrite production behavior (prompts, KB entries, or routing rules) — always require explicit operator approval and keep rollback ready.
- **Deadline note**: Submission closes **5 Dec, 11:59 PM IST**. Since Phases 0–6 are already complete, implement Phase 8 only if demo recording and submission form prep remain ahead of schedule.
