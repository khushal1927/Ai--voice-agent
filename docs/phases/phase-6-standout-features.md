# Phase 6: Hinglish & Noise Handling (Mandatory Scenario 7)

**Owners**: Khushal (STT language config & audio/noise testing) & Manthan (Code-mixed Hinglish prompt & text samples)  
**Branches**: `khushal/phase-6-hinglish-stt`, `manthan/phase-6-hinglish-prompt`

## Goal
Support natural **English + Hindi/Hinglish** code-mixed speech and noisy caller environments (Scenario 7) using configurable STT settings, Hinglish-aware prompts, and mock sandbox external APIs.

## Deliverables
- STT language/noise configuration (`en-IN` / multilingual code-switching + noise suppression)
- Hinglish-capable dialog prompt and response normalization (clean spoken replies)
- Hinglish & noisy-input test samples integrated into Scenario 7
- Mock sandbox APIs for calendar, CRM, and messaging (no brittle external integrations)

## Task Checklist
- [x] Configure STT adapter for English + Hindi/Hinglish code-switching (e.g., `en-IN` / multilingual mode) and document provider flag in `.env.example` (Khushal).
- [x] Update LLM system prompt and slot-extraction guidance to understand code-mixed Hinglish phrases (e.g., *"Kal subah 11 baje dental cleaning book kar do"*) and reply clearly (Manthan).
- [x] Add Hinglish and simulated-noise test samples (`data/hinglish_samples.json` or `backend/tests/scenarios/scenario_07.md`) and verify Scenario 7 passes in `run_evals.py` (Manthan).
- [x] Verify mock sandbox adapters for calendar, CRM, and messaging log clean confirmation payloads without blocking the voice turn (Manthan).
- [x] Benchmark P95 turn latency with Hinglish STT mode enabled to confirm `<= 2.0s` (Khushal). *(Scenario 7 eval `0.45 ms`; live P50 first audio `483.7 ms`.)*

## Exit Criteria
- Scenario 7 (background noise / mixed Hinglish) passes in automated evaluation and works live on mic input without breaking English turns.

## Skipped / Future Work (Out of Scope Before Deadline)
- **Twilio PSTN phone number**: Deferred (8kHz mulaw transcoding and webhook tunneling risk deadline stability).
- **Real Google Calendar OAuth sync**: Deferred; use **mock sandbox calendar API** instead.
- **Real SMS / Email notifications**: Deferred; use **mock sandbox messaging API** instead.
- **Sentiment-based escalation**: Deferred; explicit user handoff + 2-failure/timeout escalation covers demo needs.

## Risks / Notes
- Avoid auto-language-detection modes that add >300ms per turn; prefer a single multilingual/Hinglish-capable STT model.
