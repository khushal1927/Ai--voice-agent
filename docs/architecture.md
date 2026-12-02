# System Architecture

## Overview

`voice-agent` is structured as a low-latency, full-duplex streaming pipeline paired with deterministic backend booking state and validation.

```mermaid
flowchart LR
    User["User Client (Browser Mic / Audio Playback)"]
    GW["Voice Gateway (WebSocket + VAD + Barge-in)"]
    STT["Streaming STT (Partial & Final Transcripts)"]
    Agent["Dialog Manager & Streaming LLM (Slot State + Tool Calls)"]
    Tools["Tool Layer & Validators (check_slots, book, reschedule, cancel, faq_lookup)"]
    DB["Relational DB (services, slots, appointments, customers)"]
    KB["FAQ Knowledge Base (data/)"]
    TTS["Streaming TTS (Sentence-Chunked Audio)"]
    Dash["Operations Dashboard & Metrics (REST + WS Telemetry)"]

    User <-->|"Audio frames + control events"| GW
    GW -->|"Audio chunks"| STT
    STT -->|"Partial / final transcripts"| Agent
    Agent <-->|"Validated tool calls & results"| Tools
    Tools <-->|"Atomic transactions"| DB
    Tools -->|"Grounded lookup"| KB
    Agent -->|"Token stream -> sentence chunks"| TTS
    TTS -->|"Audio frames"| GW
    GW -->|"Turn latency, transcript, cost"| Dash
    DB -->|"Bookings & call history"| Dash
```

## End-to-End Data Flow

1. **Audio Ingress**: Client captures microphone audio (16kHz PCM16 or Opus frames) and streams chunks over a persistent WebSocket (`WS /ws/voice`) to the Voice Gateway.
2. **VAD & Speech Segmentation**: The Voice Gateway runs Voice Activity Detection (VAD) to detect speech onset (for immediate barge-in) and endpoint silence (to finalize a turn).
3. **Streaming STT**: Audio chunks stream continuously to the STT provider. Interim transcripts aid endpointing/UI display; final endpointed text triggers a dialog turn.
4. **Dialog Manager & LLM Tool Calling**:
   - The Dialog Manager attaches conversation history and explicit slot state `{service, date, time, name, phone, status}` to the LLM prompt.
   - If the LLM invokes a tool (`check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`), the Tool Layer validates arguments deterministically and executes atomic DB queries or KB lookups.
   - If tool execution exceeds ~250ms, the gateway emits a short filler phrase so the caller never hears dead air.
5. **Confirmation Gate & Idempotent Write**: Before `book` commits, the agent enters `confirming` status and reads back the full booking summary. Only explicit user confirmation triggers the atomic DB write with an idempotency key and unique slot constraint.
6. **Sentence-Chunked Streaming TTS**: As the LLM streams reply tokens, a chunker buffers up to natural clause/sentence boundaries and dispatches each chunk immediately to streaming TTS. Audio chunks stream back over WebSocket for immediate playback.
7. **Observability**: Every turn records stage timestamps (`stt_ms`, `llm_ttft_ms`, `tts_ttfb_ms`, `e2e_first_audio_ms`), token/character counts, estimated USD cost, and fallback events for the dashboard.

## Streaming Design Notes

### Latency Budget (Target: `<800ms` First Audio)
| Stage | Target Budget | Key Lever |
|---|---|---|
| Endpointing + STT Final | 150–250ms | Tuned VAD silence hangover + continuous streaming STT |
| LLM Time-to-First-Token (TTFT) | 200–350ms | Concise system prompt, fast model tier, streaming output |
| Sentence Chunker + TTS TTFB | 150–250ms | Flush first short clause on punctuation, streaming TTS WebSocket |
| Network + Playback Buffering | 50–100ms | Persistent WebSocket + small client audio jitter buffer |

### Barge-In & Cancellation
- Each assistant turn runs under a per-turn cancellation scope (`asyncio.TaskGroup` / `asyncio.Event`).
- When VAD detects sustained user speech while the bot is `Speaking`, the Voice Gateway immediately:
  1. Sends a `{"type": "clear_audio"}` control frame so the client flushes its playback buffer.
  2. Cancels in-flight LLM token generation and TTS streaming tasks.
  3. Truncates unplayed assistant text from the canonical conversation history so the LLM knows what the user actually heard.

### Cost & Reliability Controls
- **Voice-first prompt brevity**: Restricting responses to 1–2 spoken sentences lowers both LLM output tokens and TTS character costs.
- **Model routing & timeouts**: Fast streaming models handle conversational turns; strict per-stage timeouts feed a fallback chain (retry → lighter response → human handoff).
- **Zero-trust LLM parameters**: Date parsing, business hours, and slot availability checks always execute in deterministic backend code (`backend/app/tools/validators.py`).
