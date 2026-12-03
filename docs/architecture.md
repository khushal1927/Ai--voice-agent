# System Architecture

## Overview

`voice-agent` is a low-latency, full-duplex streaming pipeline paired with an **MCP tool layer**, deterministic backend validation, identity verification, human handoff, and per-call cost/latency observability.

```mermaid
flowchart LR
    User["User Client (Browser Mic / Audio Playback)"]
    GW["Voice Gateway (WebSocket + VAD + Barge-in)"]
    STT["Streaming STT (Swappable Adapter, Hinglish/en-IN)"]
    Agent["Dialog Manager & Streaming LLM (Slot State + Verify-Before-Confirm)"]
    ID["Identity Verification (Name + Phone / Booking ID)"]
    MCP["MCP Tool Server (check_slots, book, reschedule, cancel, faq_lookup, handoff)"]
    DB["MongoDB Atlas (services, slots, appointments, customers)"]
    KB["FAQ Knowledge Base (data/)"]
    Handoff["Human Handoff Module (Context Summary + Fallback)"]
    TTS["Streaming TTS (Sentence-Chunked Audio)"]
    Obs["Observability Module (Traces, Tool Logs, P95 Latency & Cost Tracker)"]
    Dash["Demo Dashboard (Call UI, Bookings, Cost per Resolved Call)"]

    User <-->|"Audio frames + control events"| GW
    GW -->|"Audio chunks"| STT
    STT -->|"Partial / final transcripts"| Agent
    Agent -->|"Verify caller before read/modify"| ID
    ID -->|"Verified context"| MCP
    Agent <-->|"MCP tool calls & results"| MCP
    MCP <-->|"Atomic commit-time re-check"| DB
    MCP -->|"Grounded lookup"| KB
    MCP -->|"Escalate / timeout fallback"| Handoff
    Agent -->|"Token stream -> sentence chunks"| TTS
    TTS -->|"Audio frames"| GW
    GW -->|"Turn latency, tool logs, cost"| Obs
    Obs -->|"Metrics & traces"| Dash
    DB -->|"Live bookings"| Dash
```

## End-to-End Data Flow

1. **Audio Ingress**: Client streams mic audio over `WS /ws/voice` to the Voice Gateway.
2. **VAD & Speech Segmentation**: The Voice Gateway runs VAD to detect speech onset (for `<100ms` barge-in) and endpoint silence (to finalize a turn).
3. **Streaming STT**: Audio chunks stream continuously to the swappable STT adapter (supporting English and Hinglish/noisy audio).
4. **Dialog Manager & Identity Verification**:
   - The Dialog Manager tracks `{service, date, time, name, phone, verified, status}`.
   - Before reading or modifying an existing appointment, the **Identity Verification** step validates `name + phone` or `booking_id` and refuses requests for another customer's data.
5. **MCP Tool Layer & Verify-Before-Confirm**:
   - The agent invokes `check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, and `handoff` exclusively via the **MCP Tool Server**.
   - `book` and `reschedule` perform a **commit-time slot re-check** inside an atomic DB transaction.
   - Under the **verify-before-confirm** rule, the agent never claims an action succeeded until the MCP tool returns success.
   - Mock sandbox APIs handle external calendar, CRM, and messaging side effects cleanly.
6. **Human Handoff & Recovery**:
   - On API timeout, unrecoverable error, out-of-KB question, or explicit user request, the **Handoff Module** generates a concise call summary (`intent`, `slots`, `reason`) and provides a fallback message/callback note if no human agent is available.
7. **Sentence-Chunked Streaming TTS**: LLM tokens stream through a clause/sentence chunker into the swappable TTS adapter for immediate playback.
8. **Observability Module**: Logs structured traces, tool call outcomes, per-turn latency (`P95 <= 2.0s`; internal `<800ms` first-audio target), and unit costs (`STT sec`, `LLM tokens`, `TTS chars`) to compute **Cost per Successfully Resolved Call**.

## Streaming Design Notes

### Latency & Cost Targets
| Metric | Brief Target | Internal Goal | Key Lever |
|---|---|---|---|
| P95 Turn Latency | `<= 2.0s` | `<= 1.2s` | Streaming STT/LLM/TTS + fast model routing |
| P50 First Audio | — | `< 800ms` | Sentence-chunked TTS + tuned VAD hangover |
| Cost per Resolved Call | Minimized (15% judging) | Tracked per call | Short 1–2 sentence replies + configurable price table |

### Barge-In & Cancellation
- Each turn runs inside an `asyncio` cancellation scope.
- When VAD detects user speech during `Speaking`, the gateway emits `{"type": "clear_audio"}`, cancels active LLM/TTS tasks in `<100ms`, and records only the spoken prefix in history.
