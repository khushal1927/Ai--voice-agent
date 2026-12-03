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

## ADR-0004: Parallel work split between Khushal and Manthan
- **Status**: Accepted
- **Date**: 2026-12-02
- **Context**: Two developers (**Khushal** and **Manthan**) are building `voice-agent` simultaneously and need to ship phases in parallel without merge conflicts.
- **Decision**: Partition ownership along clean vertical module boundaries and separate Git branches:
  - **Khushal** owns the real-time audio & call UI track: `backend/app/voice/`, `backend/app/api/ws_voice.py`, `backend/app/core/metrics.py`, and `frontend/` Call Screen (Phases 1, 3, and 5 Call UI).
  - **Manthan** owns the booking brain, data, reliability & admin API track: `backend/app/db/`, `backend/app/tools/`, `backend/app/agent/`, `backend/app/api/routes_*.py`, `data/`, `scripts/`, and `backend/tests/dialogues/` (Phases 2, 4, and 5 Dashboard APIs/Bookings).
  - Integration happens through a narrow `DialogEngine` interface (`handle_turn(call_id, transcript) -> AsyncIterator[str]`), and shared files (`backend/app/main.py`, `pyproject.toml`, `.env.example`) are only updated at coordinated merge points.
- **Alternatives Considered**:
  - *Sequential phase-by-phase pairing*: Avoids conflicts but halves parallel throughput.
  - *Splitting by frontend vs. backend only*: Leaves Phase 1–4 bottlenecked on one backend developer.
- **Consequences**: Phases 1 & 2 and Phases 3 & 4 run concurrently with near-zero file overlap; requires keeping the `DialogEngine` interface stable across merges.

## ADR-0005: MCP as the tool interface
- **Status**: Accepted
- **Date**: 2026-12-03
- **Context**: The PS-01 brief requires MCP tool integration alongside deterministic booking, FAQ, and handoff workflows.
- **Decision**: Expose `check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, and `handoff` through an MCP server (`backend/app/tools/mcp_server.py`) and route all agent tool calls through the MCP interface.
- **Alternatives Considered**: Calling Python functions directly from the LLM loop without an MCP boundary.
- **Consequences**: Standardizes tool discovery, schema validation, and tool-call logging; adds a thin local MCP transport hop that must stay `<20ms`.

## ADR-0006: Verify-before-confirm policy
- **Status**: Accepted
- **Date**: 2026-12-03
- **Context**: Voice agents can hallucinate booking confirmations before backend execution or when a slot is taken mid-call (Scenario 4) or an API times out (Scenario 9).
- **Decision**: Enforce a strict **verify-before-confirm** policy: (1) verify caller identity (`name + phone` or `booking_id`) before reading/modifying appointments, (2) re-check slot availability inside the commit transaction, and (3) forbid the agent from stating an action succeeded unless the MCP tool returns `status="ok"`.
- **Alternatives Considered**: Optimistic verbal confirmation before DB commit.
- **Consequences**: Guarantees `0` false booking confirmations and clean recovery prompts when slots conflict or APIs time out.

## ADR-0007: Mock sandbox APIs instead of real integrations
- **Status**: Accepted
- **Date**: 2026-12-03
- **Context**: With a 4 December, 10:30 AM deadline, live OAuth/PSTN integrations (Twilio, Google Calendar, SMS gateways) add credential, webhook, and latency failure modes.
- **Decision**: Keep real SQLite DB persistence for core appointments, and implement mock sandbox adapters for external calendar, CRM, and messaging notifications.
- **Alternatives Considered**: Wiring live Google Calendar OAuth and Twilio SMS/PSTN before the deadline.
- **Consequences**: Eliminates external OAuth/carrier flakiness during live judging while preserving clean adapter boundaries for post-hackathon production wiring.

## ADR-0008: Provider-agnostic interfaces for swappable STT, LLM, and TTS
- **Status**: Accepted
- **Date**: 2026-12-03
- **Context**: Integration flexibility accounts for 10% of judging; STT, LLM, and TTS providers must be swappable via configuration without rewriting the pipeline.
- **Decision**: Define minimal Python `Protocol` adapter interfaces in `backend/app/voice/` and `backend/app/agent/`:

```python
class STTProvider(Protocol):
    async def transcribe_stream(
        self, audio_chunks: AsyncIterator[bytes], *, language: str = "en-IN"
    ) -> AsyncIterator[TranscriptEvent]: ...

class LLMProvider(Protocol):
    async def stream_turn(
        self, messages: list[dict], tools: list[dict]
    ) -> AsyncIterator[LLMChunk]: ...

class TTSProvider(Protocol):
    async def synthesize_stream(
        self, text_chunks: AsyncIterator[str]
    ) -> AsyncIterator[bytes]: ...
```
- **Alternatives Considered**: Coupling directly to a single vendor SDK inside WebSocket handlers.
- **Consequences**: Any STT/LLM/TTS vendor (or deterministic mock for CI) can be swapped via `.env` with zero changes to the Voice Gateway or Dialog Manager.

## ADR-0009: MongoDB Atlas as the primary database
- **Status**: Accepted *(supersedes the SQLite default in ADR-0003)*
- **Date**: 2026-12-03
- **Context**: Two teammates (**Khushal** and **Manthan**) are developing in parallel, and a local SQLite file cannot be shared cleanly across machines or live demo deployments.
- **Decision**: Use **MongoDB Atlas** (via async `motor` / `pymongo`) as the primary database, storing `services`, `slots`, `customers`, `appointments`, and `calls` collections.
- **Alternatives Considered**: Local SQLite (`sqlite+aiosqlite`) or self-hosted PostgreSQL.
- **Consequences**:
  - Shared cloud state between Khushal and Manthan with zero local `.db` sync issues.
  - To preserve `false_confirmations = 0` and idempotency without SQL tables, we enforce **unique indexes** (e.g., partial unique index on `slot_id` for active bookings + unique `idempotency_key`) and **atomic `find_one_and_update`** (or Atlas multi-document transactions) for commit-time slot locking.
