# Khushal's Implementation Guide (Phases 1, 3, 5 & 6)

This guide explains **what** was built in your track, **why** each piece exists for the PS-01 brief, and **how** it works under the hood—plus the exact handoff points where **Manthan's** Phase 2/4/5 work plugs in without merge conflicts.
this is for my personal understanding

---

## 1. End-to-End Voice Flow Built So Far

```text
Browser Mic / Text (frontend/index.html)
  │  WebSocket (WS /ws/voice)
  ▼
Voice Gateway (backend/app/api/ws_voice.py)
  ├─► STT (backend/app/voice/stt.py, en-IN / Hinglish)
  ├─► LLM or Manthan's DialogEngine (app.state.dialog_engine)
  ├─► Sentence Chunker (backend/app/voice/chunker.py)
  ├─► Streaming TTS (backend/app/voice/tts.py)
  └─► MetricsStore (backend/app/core/metrics.py -> GET /api/metrics/summary)
```

---

## 2. Step-by-Step Breakdown (What / Why / How)

### A. Provider-Agnostic Interfaces (`backend/app/voice/interfaces.py`, `backend/app/agent/interfaces.py`)
- **What**: Python `Protocol` contracts for `STTProvider`, `LLMProvider`, `TTSProvider`, and `DialogEngine`.
- **Why**: Integration flexibility is 10% of judging. Binding our WebSocket pipeline to interfaces lets us swap Deepgram, Groq, OpenAI, Gemini, or offline mocks via `.env` without changing pipeline logic.
- **How**: Every stage uses `async for ... in ...` (`AsyncIterator`), so audio bytes, transcript events, LLM tokens, and TTS audio frames flow incrementally instead of waiting for full completions.
- **Integration Boundary with Manthan**: `ws_voice.py` checks `websocket.app.state.dialog_engine`. Until Manthan's Phase 2 `DialogEngine` is mounted, it uses `LLMProvider` directly; once Manthan sets `app.state.dialog_engine`, the voice loop automatically gains slot tracking (`slot_state`), MCP tools, and slow-tool filler phrases!

### B. Sentence & Clause Chunker (`backend/app/voice/chunker.py`)
- **What**: `chunk_text_stream(tokens)` buffers incoming LLM tokens and yields complete clauses/sentences.
- **Why**: In Phase 1, TTS waited for the *entire* LLM response before synthesizing audio (~2.6–4.2s). Sending the first clause as soon as punctuation (`. ! ? , ; :`) arrives slashes **time-to-first-audio** toward `<800ms`.
- **How**:
  - **First chunk**: Flushes aggressively after at least 3 words on a clause break (or 2 words on sentence end) so the caller hears a voice quickly.
  - **Subsequent chunks**: Waits for full sentences or at least 6 words on clause breaks so TTS prosody stays natural instead of sounding choppy.

### C. Sentence-Chunked Streaming TTS (`backend/app/voice/tts.py`)
- **What**: `MockTTSProvider`, `DeepgramTTSProvider`, and `OpenAITTSProvider` synthesize **per chunk** from `chunk_text_stream` and yield audio bytes immediately.
- **Why**: Lets the browser start playing Sentence 1 while the LLM is still generating Sentence 2.
- **How**: `create_tts_provider(settings)` auto-selects `DeepgramTTSProvider` when `TTS_API_KEY == STT_API_KEY` (reusing your Deepgram credits), `OpenAITTSProvider` for OpenAI keys, or `MockTTSProvider` (in-memory 16kHz WAV tone) when no key is set.

### D. VAD & Adaptive Endpointing (`backend/app/voice/vad.py`)
- **What**: `VoiceActivityDetector` and `pcm16_rms(frame_bytes)` compute root-mean-square audio energy per frame.
- **Why**: Voice agents need to distinguish a natural pause (reading a phone number) from end-of-turn, and detect speech onset quickly to trigger barge-in.
- **How**:
  - Requires `onset_frames_required=2` loud frames above `speech_rms_threshold=450.0` before firing `speech_started` (prevents single clicks/pops from falsely interrupting).
  - Uses `silence_hangover_ms=400` normally, and `extended_hangover_ms=850` (`extend_hangover=True`) when collecting phone numbers or dates.

### E. Barge-In Cancellation & Filler Phrases (`backend/app/api/ws_voice.py`)
- **What**: Runs each turn inside a cancellable `asyncio.Task` (`active_turn_task`) and runs a background timer (`_emit_filler_if_slow`) when a tool starts.
- **Why**:
  - **Barge-In (Scenario 6)**: If a caller interrupts mid-sentence (`{"type": "barge_in"}`), the agent must stop speaking immediately.
  - **Fillers**: If a DB/MCP tool takes `>250ms`, silence feels broken—a quick filler (*"Let me check our available slots for you."*) keeps the conversation natural.
- **How**:
  - On `barge_in`, `_cancel_active_turn()` cancels `active_turn_task` (`asyncio.CancelledError`), sends `{"type": "clear_audio"}` so the browser pauses & flushes its audio queue, and marks any spoken prefix as `[interrupted]` in `history`.
  - Filler phrases are sent straight to TTS and **never** appended to `history`, so they don't confuse the LLM on later turns.

### F. Latency & Cost Observability (`backend/app/core/metrics.py` + `GET /api/metrics/summary`)
- **What**: Implements `TurnMetrics`, `CallSummary`, `PriceTable`, `compute_p95_latency_ms`, `compute_cost_per_resolved_call`, and `MetricsStore`.
- **Why**: Cost Efficiency (15%, headlined by **Cost per Successfully Resolved Call**) and Latency (15%, target `P95 <= 2.0s`) are 30% of judging.
- **How**:
  - Every turn records `stt_ms`, `llm_ttft_ms`, `tts_ttfb_ms`, `e2e_first_audio_ms`, `turn_total_ms`, STT audio seconds, estimated LLM input/output tokens (`~4 chars/token`), and TTS characters.
  - `compute_turn_cost()` multiplies usage by `PriceTable` (configurable via `.env`).
  - `compute_cost_per_resolved_call()` computes: `sum(total_cost_usd across all calls) / count(resolved calls)`.
  - Exposed live over WebSocket (`{"type": "metrics", ...}`) and HTTP (`GET /api/metrics/summary`).

### G. Hinglish / Noise STT Config (`backend/app/core/config.py`, `backend/app/voice/stt.py`)
- **What**: Added `stt_model="nova-2"` and `stt_language="en-IN"` (`smart_format=true`) passed to Deepgram (Scenario 7).
- **Why**: Standard `en-US` struggles with Indian English and Hinglish code-switching (*"Kal subah 11 baje..."*). `en-IN` + `nova-2` improves transcription accuracy without adding auto-detect latency.

### H. Minimal Demo Dashboard (`frontend/index.html` at `GET /`)
- **What**: Responsive 2-column dark UI with **Live Call Screen** (mic capture, barge-in button, slot pills, streaming audio queue, live transcript) and **Observability + Bookings** panels.
- **Why**: Gives judges immediate proof of `<800ms` goal / `<=2.0s` P95 latency, Cost per Resolved Call, barge-in, and live bookings—with zero Node build step required.
- **How**:
  - Mic recording collects `recordedBlobs` in order and sends one valid WebM `Blob` on `Send Turn` (preventing out-of-order WebM chunk corruption).
  - Audio playback queues each incoming sentence chunk (`enqueueAudio`) and clears `playbackQueue` + pauses `currentAudio` on `clear_audio`.
  - Polls `GET /api/appointments` every 5s (automatically populates as soon as Manthan merges his Phase 2/5 bookings endpoint).

---

## 3. Automated Tests Covering Your Track
- [backend/tests/test_health.py](backend/tests/test_health.py): `/health`, config key checks, JSON context logger (`3 tests`).
- [backend/tests/test_ws_voice.py](backend/tests/test_ws_voice.py): `/mic-test`, full audio & text turns, `DeepgramTTSProvider` selection (`4 tests`).
- [backend/tests/test_metrics.py](backend/tests/test_metrics.py): Turn cost, P95 latency, Cost per Resolved Call, `MetricsStore` (`3 tests`).
- [backend/tests/test_realtime_pipeline.py](backend/tests/test_realtime_pipeline.py): `SentenceChunker`, `VoiceActivityDetector` onset/adaptive hangover, Hinglish STT config, `/` dashboard & `/api/metrics/summary`, slow-tool filler + `slot_state` + `barge_in` (`5 tests`).

---

## 4. What Still Waits for Manthan's Merge
1. **`app.state.dialog_engine`** (Phase 2/4): Real slot filling, MongoDB Atlas persistence, identity verification, commit-time slot re-check, MCP tools (`check_slots`, `book`, `reschedule`, `cancel`, `faq_lookup`, `handoff`), Hinglish prompt, and 10-scenario eval runner.
2. **`GET /api/appointments`** (Phase 2/5): Live bookings feed for the right-hand **Live Bookings** table in `frontend/index.html`.
3. **Final Live Benchmark & Report** (Phase 3 exit / Phase 7): Run 20 live spoken turns together after merging Manthan's `DialogEngine` and paste the measured P50/P95 + Cost per Resolved Call into [docs/report-template.md](report-template.md).
