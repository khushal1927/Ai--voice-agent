# Phase 6: Standout Features (Pick 1–2)

**Owners**: Khushal & Manthan (split 1 feature each if two are selected)  
**Branches**: `khushal/phase-6-*`, `manthan/phase-6-*`

## Goal
Evaluate high-impact optional modules against hackathon time, latency, cost, and reliability tradeoffs, then implement **at most 1–2** selected features cleanly without destabilizing the core loop.

## Deliverables
- Completed tradeoff assessment and final feature selection (1–2 modules)
- Clean, isolated implementation of the selected module(s) behind feature flags in `.env`
- Updated tests and UI surface for the added capability

## Candidate Modules & Tradeoff Decision Table

| Option | User / Judge Impact | Effort | Latency & Reliability Risk | External Dependencies / Cost | Recommendation |
|---|---|---|---|---|---|
| **1. Multilingual (English + Hindi / Hinglish)** | Very high for Indian / global users; showcases natural code-switching | Medium | Medium — STT/TTS language switching adds slight delay if auto-detect is slow | Multilingual STT/TTS models (Deepgram Nova / Sarvam / ElevenLabs) | **Top Pick** if demo targets Hinglish speakers |
| **2. Google Calendar Sync** | High tangible proof ("look, it's on a real calendar") | Medium | Low — async post-booking webhook/API call; DB remains source of truth | Google OAuth/Service Account + Calendar API | **Top Pick** for reliable visual wow-factor |
| **3. SMS / Email Confirmation** | High practical realism; easy to verify live on phone | Low–Medium | Low — async fire-and-forget notification after DB commit | Twilio SMS or Resend/SMTP; small per-msg cost | **Strong Runner-up** (email via SMTP/Resend is fastest) |
| **4. Twilio Phone Number (PSTN)** | High realism (call a real phone number) | High | High — 8kHz mulaw transcoding, Twilio Media Streams, webhook tunneling | Twilio account, phone number purchase, ngrok/public HTTPS | Defer unless live PSTN call is required |
| **5. Sentiment-Based Escalation** | Moderate; useful for enterprise narrative | Low–Medium | Low — lightweight classifier or LLM tag per turn | Minimal cost; risk of false-positive handoffs | Nice-to-have; weaker standalone wow factor |

**Recommended Hackathon Selection (Pick 1–2):**
1. **Google Calendar Sync** (or **Email/SMS Confirmation**) — zero impact on voice turn latency because it runs asynchronously after booking confirmation, and creates instant visual proof during a live demo.
2. **Multilingual (English + Hindi/Hinglish)** — high differentiation if your STT/TTS provider supports seamless code-switching within the `<800ms` latency budget.

## Task Checklist
- [ ] Review remaining hackathon timeline and lock the 1–2 selected features from the decision table; record choice in `docs/decisions.md`.
- [ ] Add feature flags in `backend/app/core/config.py` and `.env.example` so standout modules degrade cleanly if disabled.
- [ ] Implement **Selected Feature A** behind a clean service interface (e.g., async post-booking Calendar sync or confirmation dispatcher) so core booking never blocks on third-party APIs.
- [ ] Implement **Selected Feature B** (if capacity allows, e.g., English/Hinglish language support or sentiment escalation tagger) with per-turn telemetry tracking.
- [ ] Surface the new feature visibly in the Frontend Dashboard (e.g., Calendar/SMS status badge or detected language pill).
- [ ] Benchmark latency after integration to verify P50 first-audio stays `<800ms`.
- [ ] Add unit/mocked tests covering external API failure (confirming booking still succeeds if Calendar/SMS fails).

## Exit Criteria
- Selected 1–2 features work end-to-end in live demo conditions and can be toggled off via env flags without breaking core booking.
- Core booking flow latency and test suite pass rate remain unaffected.

## Risks / Notes
- Never add features that introduce synchronous network hops into the critical audio path (`STT → LLM → TTS`).
- Scope creep kills hackathon demos—if a module isn't stable 12 hours before submission, disable its flag and stick to rock-solid core execution.
