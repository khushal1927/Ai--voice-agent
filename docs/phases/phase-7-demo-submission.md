# Phase 7: Demo, Polish & Submission

**Owners**: Khushal & Manthan (Joint)  
**Branch**: `main` (post-freeze polish)

## Goal
Freeze features early, polish documentation and UX, rehearse a crisp end-to-end live demo (plus backup recording), and finalize hackathon submission artifacts.

## Deliverables
- Feature freeze tag/checkpoint prior to rehearsal
- Polished root `README.md` with setup steps, architecture overview, latency/cost metrics, and screenshots
- 3-minute live demo script covering 5 key scenarios
- Pre-recorded HD backup demo video (with audio)
- Pitch slide deck outline (Problem, Demo, Architecture, Metrics, Roadmap)
- Completed pre-demo rehearsal checklist

## Demo Script (Target: ~2.5–3 Minutes)
1. **Normal Booking (~45s)**: Greet agent, ask for a service, check availability, provide details, hear summary confirmation, confirm booking, and see it appear in the Bookings panel.
2. **Barge-In Interruption (~25s)**: Trigger a long agent reply (e.g., listing multiple slots), interrupt mid-sentence to pick a different time, and verify immediate playback stop + smooth continuation.
3. **Reschedule (~30s)**: Ask to move the just-booked appointment to another slot; show old slot freed and new slot locked in the dashboard.
4. **Off-Topic / Guardrail (~20s)**: Ask an out-of-scope question (e.g., medical advice or general trivia) and an FAQ question; show polite redirect vs grounded FAQ response.
5. **Dashboard Tour (~30s)**: Highlight Latency & Cost-per-Call panel (`<800ms` first audio, cost breakdown) and Admin call history transcript + tool trace.

## Slide Outline
1. **Problem**: Missed calls, rigid IVR phone trees, and high front-desk staffing costs for appointment businesses.
2. **Live Demo**: Natural conversation with `<800ms` latency, barge-in, and real-time dashboard visibility.
3. **Architecture**: Streaming-first Voice Gateway → STT → Tool-calling LLM → Backend Validator/DB → Sentence-chunked TTS.
4. **Metrics & Reliability**: Observed P50/P95 latency breakdown, cost per 3-minute call, idempotent DB constraints, and 15–20 automated eval pass rate.
5. **Roadmap**: Telephony (Twilio PSTN), multilingual expansion, calendar/CRM integrations, and multi-tenant self-serve onboarding.

## Task Checklist
- [ ] Enforce **Feature Freeze** checkpoint: merge final feature branch to `main`, tag `v0.1-freeze`, and allow only bug/UX/doc fixes afterward.
- [ ] Polish `README.md` with finalized "How to run" commands, `.env` instructions, measured benchmark table, and UI screenshots.
- [ ] Reset and re-seed clean demo database (`scripts/seed_db.py`) with realistic slots and FAQ entries.
- [ ] Run full automated checks (`make lint`, `make test`, `scripts/run_evals.py`) and verify zero warnings or failing tests.
- [ ] Rehearse the 5-part demo script at least 3 times with headphones and measured timing under 3 minutes.
- [ ] Record a clean 1080p backup video of the complete 5-part demo with clear mic/system audio in case Wi-Fi or external APIs hiccup on stage.
- [ ] Build pitch slides following the 5-section outline using real measured metrics from `backend/app/core/metrics.py`.
- [ ] Complete final pre-stage checklist: verify API key quotas/credits, charge laptop, close noisy background apps, confirm mic/speaker input device, and keep backup video open.

## Exit Criteria
- Live demo runs smoothly 3/3 times in rehearsal within time limit.
- Backup video, slides, and polished GitHub repository are submitted before deadline.

## Risks / Notes
- Venue Wi-Fi often throttles WebSockets or drops packets; test hotspot tethering and keep the backup video queued offline.
- Never reset DB live during Q&A unless via a one-click reset script tested beforehand.
