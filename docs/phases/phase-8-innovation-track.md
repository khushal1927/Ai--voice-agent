# Phase 8: Self-Improving Voice Agent (OPTIONAL Innovation Track)

**Priority**: Optional *(Gate: **Do ONLY if Phases 0–7 are completely done and verified**)*  
**Owners**: Khushal & Manthan  
**Branch**: `innovation/phase-8-self-improve`

## Goal
Build a minimal, human-gated self-improvement loop that analyzes failed or escalated call transcripts, surfaces recurring gaps, drafts a KB or prompt fix with a regression test, and requires **explicit operator approval** before applying (with rollback ready).

## Deliverables
- Transcript analyzer script (`scripts/analyze_failures.py`) reading failed/escalated call logs
- Structured improvement proposal file (`data/proposals/proposal_<timestamp>.json`) with failure themes, proposed KB/prompt diff, and generated regression test
- Validation runner executing the draft config against the 10-scenario suite + new regression test
- Explicit CLI/API approval step (`--approve`) and instant rollback snapshot (`data/proposals/rollback_<timestamp>.json`)

## Task Checklist
- [ ] Verify Phases 0–7 are 100% complete, frozen, and passing before starting any Phase 8 work.
- [ ] Write `scripts/analyze_failures.py` to scan stored call transcripts for failed, timed-out, or human-escalated calls and group recurring gaps into themes.
- [ ] Generate a candidate KB entry or prompt adjustment plus a matching regression test case in `backend/tests/scenarios/`.
- [ ] Validate the draft config against all existing scenarios + the new regression test in an isolated dry-run (must not regress any passing scenario).
- [ ] Output a human-readable proposal artifact requiring **explicit operator approval** before writing to `data/faq.json` or active prompt config.
- [ ] Save a timestamped rollback snapshot prior to applying any approved change so production behavior can be reverted in one command.

## Exit Criteria
- Running the analyzer on sample failed transcripts produces a validated proposal + regression test without touching live config until an operator explicitly approves.
- Rollback restores the prior KB/prompt state cleanly.

## Risks / Notes
- **Safety rule**: The self-improvement loop must **never** silently overwrite production prompts, KB entries, or routing rules.
- If time is tight before 4 Dec, 10:30 AM, skip implementation and keep this design as a roadmap slide.
