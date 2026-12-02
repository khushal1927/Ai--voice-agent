# Phase 3: Real-Time Quality & Latency (<800ms)

**Owner**: Khushal *(runs in parallel with Manthan's Phase 4)*  
**Branch**: `khushal/phase-3-realtime`

## Goal
Optimize the voice pipeline for natural, interruption-safe real-time conversation with end-to-end streaming, tuned endpointing, barge-in cancellation, filler phrases during tool execution, and sub-800ms time-to-first-audio.

## Deliverables
- Full-duplex streaming pipeline (partial STT → streaming LLM tokens → sentence-chunked streaming TTS)
- Tuned VAD and endpointing configuration in `backend/app/voice/vad.py`
- Immediate barge-in interruption handling across WebSocket, LLM, and TTS tasks
- Non-blocking tool filler phrase injection ("Let me check Thursday's openings for you...")
- Per-turn latency instrumentation (`stt_ms`, `llm_ttft_ms`, `tts_ttfb_ms`, `e2e_first_audio_ms`) in `backend/app/core/metrics.py`

## Task Checklist
- [ ] Upgrade STT integration to consume interim/partial transcripts and trigger speculative LLM preparation safely on stable endpoint detection.
- [ ] Stream LLM output tokens through a sentence/clause boundary chunker (`backend/app/voice/chunker.py`) into streaming TTS without waiting for full completion.
- [ ] Integrate and tune VAD + endpointing thresholds (silence hangover ~350–500ms, speech onset threshold) to cut dead air without clipping mid-sentence pauses.
- [ ] Implement barge-in: on new user speech detected during assistant playback, send audio-clear control signal to client and cancel active LLM/TTS asyncio tasks within <100ms.
- [ ] Add contextual filler phrases emitted immediately when a tool call starts if tool execution exceeds ~250ms, without corrupting conversation history.
- [ ] Instrument per-turn stage timestamps in `backend/app/core/metrics.py`: user speech end, STT final, LLM first token, TTS first byte, client playback start.
- [ ] Add per-turn token/character cost estimation alongside latency metrics for each call session.
- [ ] Benchmark 20 spoken turns on realistic queries and tune chunk size, model selection, and voice settings until P50 first-audio latency is under 800ms.

## Exit Criteria
- P50 end-of-speech to first-audio-byte latency is `<800ms` (with stage breakdown logged for every turn).
- Speaking mid-reply stops bot audio cleanly and switches to listening for the user's new utterance.
- Tool-calling turns sound responsive with natural filler acknowledgment instead of awkward silence.

## Risks / Notes
- Over-aggressive endpointing interrupts users who pause mid-phrase (e.g., reading a phone number); consider dynamic hangover extension when collecting phone/date slots.
- TTS chunking on tiny fragments (e.g., 2 words) harms prosody; buffer to natural punctuation or minimum ~6–10 words after the first clause.
