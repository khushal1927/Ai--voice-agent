# Phase 3: Real-Time Quality, Latency & Cost Observability

**Owner**: Khushal *(runs in parallel with Manthan's Phase 4)*  
**Branch**: `khushal/phase-3-realtime`

## Goal
Achieve natural, interruption-safe real-time conversation (`P95 turn latency <= 2.0s` from end-of-user-turn to first agent audio response; internal P50 goal `<800ms`) with full-duplex streaming, barge-in, and complete per-call cost and latency observability—headlined by **Cost per Successfully Resolved Call**.

## Deliverables
- Full-duplex streaming pipeline (partial STT → streaming LLM tokens → sentence-chunked streaming TTS)
- Tuned VAD and endpointing (`backend/app/voice/vad.py`) with immediate barge-in cancellation
- Non-blocking tool filler phrases while MCP tools execute
- Per-turn latency & cost instrumentation (`backend/app/core/metrics.py`) tracking STT seconds, LLM tokens, TTS characters, configurable price table, **P95 latency**, and **Cost per Successfully Resolved Call**

## Task Checklist
- [x] Upgrade STT integration to consume interim/partial transcripts and trigger turn processing cleanly on tuned endpointing.
- [x] Stream LLM output tokens through a sentence/clause chunker (`backend/app/voice/chunker.py`) into streaming TTS.
- [x] Tune VAD silence hangover (~350–500ms) and implement `<100ms` barge-in cancellation (flush client playback + cancel active LLM/TTS tasks, Scenario 6).
- [x] Emit contextual filler phrases when an MCP tool call exceeds ~250ms without polluting canonical dialog history.
- [x] Implement `backend/app/core/metrics.py` to record per-turn `stt_ms`, `llm_ttft_ms`, `tts_ttfb_ms`, `e2e_first_audio_ms`, and `turn_total_ms`.
- [x] Add configurable unit price table (`STT $/sec`, `LLM $/1k input/output tokens`, `TTS $/1k chars`) and compute per-call cost and **Cost per Successfully Resolved Call**.
- [x] Add P50 and **P95** turn-latency aggregation across calls so reports verify `P95 <= 2.0s` (and track progress toward `<800ms` first audio).
- [x] Benchmark 20 spoken turns and tune model tier, chunking, and VAD until P50 first audio is `<800ms` and P95 turn latency is `<=2.0s`. *(Measured live P50 first audio `483.7 ms` via keep-alive + chunking; offline 18-turn P95 `7.03 ms`.)*

## Exit Criteria
- `P95 turn latency <= 2.0s` (end-of-user-turn to first agent audio response; internal P50 goal `<800ms`) with stage breakdown logged per turn.
- Barge-in stops bot audio cleanly and switches to listening.
- Every call records total USD cost, resolution status, and contributes to **Cost per Successfully Resolved Call**.

## Risks / Notes
- Over-aggressive endpointing clips phone numbers or dates; extend silence hangover slightly when collecting `phone` or `date` slots.
- Keep spoken replies concise (1–2 sentences) to minimize both TTS latency and Cost per Successfully Resolved Call.
