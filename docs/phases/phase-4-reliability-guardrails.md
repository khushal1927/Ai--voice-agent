# Phase 4: Reliability, Guardrails & Automated Eval

**Owner**: Manthan *(runs in parallel with Khushal's Phase 3)*  
**Branch**: `manthan/phase-4-guardrails`

## Goal
Harden the agent against LLM hallucinations, noisy audio, provider timeouts, and out-of-scope requests, backed by a curated FAQ knowledge base and an automated 15–20 dialogue test suite.

## Deliverables
- Strict backend validators for dates, times, phone numbers, service names, and slot availability
- Multi-tier fallback chain (low STT confidence, LLM timeout/error, tool failure, human handoff escalation)
- Grounded FAQ knowledge base (`data/faq.md` or `data/faq.json`) and `faq_lookup` tool
- Prompt & runtime scope guardrails keeping the assistant strictly within booking and business FAQs
- Automated dialogue evaluation harness (`scripts/run_evals.py`) covering 15–20 scripted scenarios

## Task Checklist
- [ ] Implement deterministic backend input validation in `backend/app/tools/validators.py` (parse/verify ISO dates, business hours, phone format, and live DB slot availability—never trust LLM arguments blindly).
- [ ] Add low-confidence STT handling: when confidence falls below threshold or transcript is empty/garbled, ask a targeted clarification ("Sorry, I didn't catch the day—did you say Tuesday or Thursday?").
- [ ] Implement timeout & retry policy for LLM and TTS calls (e.g., LLM timeout fallback to lighter/faster prompt or graceful apology) plus circuit-breaker logging.
- [ ] Handle tool execution failures gracefully by returning structured error codes to the dialog manager and escalating to human handoff after 2 consecutive unrecoverable failures.
- [ ] Create FAQ knowledge base in `data/faq.json` (hours, location, pricing, prep instructions, cancellation policy) and wire `faq_lookup` tool with grounded citations.
- [ ] Add scope guardrails in system prompt + post-check so off-topic queries (medical diagnosis, coding help, general trivia) politely redirect to booking/FAQ or human staff.
- [ ] Author 15–20 scripted test dialogues in `backend/tests/dialogues/` covering happy-path booking, reschedule, cancel, slot conflicts, noisy/low-confidence STT, mid-turn corrections, interruptions, and off-topic attempts.
- [ ] Build `scripts/run_evals.py` (and pytest integration) to run all scripted dialogues automatically and report pass rate, tool accuracy, and guardrail violations in CI.

## Exit Criteria
- 100% of invalid dates, past slots, and double-booking attempts are rejected by backend validators regardless of LLM output.
- All 15–20 scripted test dialogues run deterministically in CI with >=95% scenario pass rate and zero unguarded DB mutations.

## Risks / Notes
- Evaluating voice agents with live LLM calls can be flaky or slow in CI; mock deterministic LLM responses for fast unit CI while running a live-LLM eval script before milestones.
- Never allow the LLM to answer pricing or policy questions from pretraining memory—always ground via `faq_lookup`.
