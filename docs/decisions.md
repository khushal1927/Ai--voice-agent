# Architecture Decision Records (ADRs)

Concise log of architectural decisions, tradeoffs, and default assumptions for `voice-agent`.

---

## ADR Template

```markdown
## ADR-XXXX: <Short Decision Title>
- **Status**: Proposed | Accepted | Superseded
- **Date**: YYYY-MM-DD
- **Context**: What problem or ambiguity are we addressing?
- **Decision**: What concrete choice did we make?
- **Alternatives Considered**: What else was evaluated and why was it not chosen?
- **Consequences**: Positive outcomes, tradeoffs, and follow-up constraints.
```

---

## ADR-0001: Streaming-first pipeline
- **Status**: Accepted
- **Date**: 2026-12-02
- **Context**: Sequential turn-based voice pipelines (wait for complete audio → batch STT → full LLM completion → full TTS audio file) routinely incur 2.5–4s of latency per turn, breaking conversational flow and preventing natural interruptions.
- **Decision**: Build a streaming-first pipeline from Phase 1 onward: WebSocket audio streaming into streaming STT, streaming LLM token output piped through a sentence/clause chunker, and streaming TTS returning audio frames progressively, coordinated by per-turn `asyncio` cancellation scopes for barge-in.
- **Alternatives Considered**:
  - *Request/response REST pipeline*: Simpler to debug initially, but requires rewriting the core transport and state machine in Phase 3 to hit `<800ms` latency or support barge-in.
  - *End-to-end speech-to-speech realtime model only*: Lower wiring effort, but higher API cost, less deterministic tool-calling control, and weaker visibility into per-stage STT/LLM/TTS metrics.
- **Consequences**:
  - Enables `<800ms` time-to-first-audio and clean mid-utterance barge-in.
  - Introduces async concurrency complexity (cancellation propagation, client audio queue flushing, and spoken vs. generated transcript tracking).

## ADR-0002: Backend validates all bookings; the LLM only proposes
- **Status**: Accepted
- **Date**: 2026-12-02
- **Context**: LLMs can misinterpret relative dates ("next Friday"), hallucinate open slots, emit malformed arguments, or retry tool calls mid-stream—any of which can cause double-bookings or invalid reservations.
- **Decision**: Treat the LLM strictly as a conversational proposer. All date normalization, business-hour checks, slot availability lookups, confirmation gating (`status == confirming`), and DB mutations are enforced in backend Python validators (`backend/app/tools/`) inside atomic DB transactions backed by unique constraints and idempotency keys.
- **Alternatives Considered**:
  - *Prompt-only booking rules*: Easy to prototype, but unreliable under noisy STT transcripts, adversarial prompts, or concurrent requests.
  - *LLM directly writing SQL/ORM queries*: Unacceptable security and data-integrity risk.
- **Consequences**:
  - Guarantees zero double-bookings and deterministic error messages the LLM can communicate back to the caller.
  - Requires maintaining explicit slot-filling state (`{service, date, time, name, phone, status}`) and clear tool error schemas.

## ADR-0003: Sensible defaults for ambiguous project specifications
- **Status**: Accepted
- **Date**: 2026-12-02
- **Context**: Several implementation details were intentionally left open in the initial project brief (domain data, concrete backend/frontend stack, STT/LLM/TTS providers, local DB engine, and repo placement).
- **Decision**: Adopt the following defaults for fast hackathon execution while keeping adapters modular:
  1. **Repository location**: Place the git repo inside `voice-agent/` under the workspace root (`ai-voice/voice-agent/`) with default branch `main`.
  2. **Backend stack**: Python 3.11+ with FastAPI, Pydantic Settings, async WebSockets, and SQLAlchemy/SQLModel (`backend/`).
  3. **Database default**: Local SQLite (`sqlite+aiosqlite:///./voice_agent.db`) via `DATABASE_URL` for zero-setup development, keeping schema compatible with PostgreSQL for production.
  4. **Frontend stack**: React + Vite + TypeScript in `frontend/`, connecting to backend REST + WebSocket APIs.
  5. **Voice & LLM providers**: Define abstract provider interfaces (`STTProvider`, `LLMProvider`, `TTSProvider`) configured via `.env` so specific vendors (e.g., Deepgram, OpenAI/Gemini, Cartesia/ElevenLabs) can be plugged in or swapped without changing pipeline logic.
  6. **Audio transport**: Browser WebSocket mic client first (Phases 1 & 5) before optional PSTN/Twilio telephony (Phase 6).
  7. **Sample domain**: Seed `data/` with a generic appointment-based service clinic (services, 14-day slots, FAQs) that can be swapped via JSON files.
- **Alternatives Considered**: Heavy Docker/Postgres orchestration upfront, vendor-locked SDK calls directly inside WebSocket handlers, or Twilio-first audio transport.
- **Consequences**: Zero infrastructure friction on day one; any component (DB, frontend, or voice vendor) can be swapped independently in later phases.
