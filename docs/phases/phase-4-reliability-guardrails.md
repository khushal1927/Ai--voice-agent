# Phase 4: Reliability, Guardrails & Automated Eval

**Owner**: Manthan *(runs in parallel with Khushal's Phase 3)*  
**Branch**: `manthan/phase-4-guardrails`

## Goal
Harden the agent against hallucinations, API timeouts, and out-of-scope queries, and verify all **10 standard scenarios** automatically with quantitative pass/fail metrics.

## Deliverables
- Grounded FAQ knowledge base (`data/faq.json`) with strict **"I don't know"** + human-offer fallback (Scenarios 1 & 2)
- API-timeout recovery (honest failure message, single retry, offer handoff — Scenario 9)
- Human handoff module producing a concise call context summary + unavailable-agent fallback (Scenario 8)
- Simulated-caller automated test suite (`backend/tests/scenarios/`) covering Scenarios 1–10 and a metric summary runner (`scripts/run_evals.py`)

## Task Checklist
- [x] Implement deterministic backend validators (`backend/app/tools/validators.py`) for dates, business hours, phone format, and live DB availability.
- [x] Build `data/faq.json` and grounded `faq_lookup` MCP tool; enforce **"I don't know"** + human handoff offer when a question is outside the KB (Scenarios 1 & 2).
- [x] Implement **API-timeout recovery**: catch tool/provider timeouts, never claim success, retry once automatically, and offer human handoff if the retry fails (Scenario 9).
- [x] Implement **human handoff** (`handoff` MCP tool) generating a concise call summary (`intent`, `slots`, `reason`) and a graceful fallback message + callback/ticket note if no human is available (Scenario 8).
- [x] Add low-confidence STT clarification prompts and strict scope/security guardrails (refuse other customers' data — Scenario 10).
- [x] Implement automated simulated-caller tests in `backend/tests/scenarios/`—one test per scenario for `scenario_01` through `scenario_10`.
- [x] Build `scripts/run_evals.py` runner outputting per-scenario pass/fail plus aggregate **task completion rate** (`>=85%`), **false confirmations** (`=0`), **hallucination rate** (`<=2%`), and **handoff success** (`>=98%`).
- [x] Wire the scenario suite into CI (`pytest`) with deterministic mocks for fast checks alongside `scripts/run_evals.py` (and `scripts/benchmark_turns.py --live` for pre-demo live verification).

## Exit Criteria
- All 10 standard scenarios pass in the automated runner.
- Aggregate metrics meet brief targets: task completion `>=85%`, false booking confirmations `=0`, unsupported hallucinations `<=2%`, transfer success `>=98%`.

## Risks / Notes
- Never let the LLM answer business hours, pricing, or policies from pretraining memory—require `faq_lookup`.
- Ensure simulated-caller tests assert both spoken/text response *and* actual DB/tool state (no false confirmations).
