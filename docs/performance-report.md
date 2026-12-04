# Performance & Cost Report (`voice-agent`)

**Date**: 2026-12-04  
**Team**: Khushal & Manthan  
**Eval Runner**: `python scripts/run_evals.py` + `python scripts/benchmark_turns.py --live`

## 1. Headline Metrics vs. PS-01 Targets

| Metric | Target | Measured | Status |
|---|---|---|---|
| **Task Completion Rate** | `>= 85%` | **100.0%** *(10/10 scenarios)* | Pass |
| **False Booking Confirmations** | `0` | **0** | Pass |
| **Unsupported Hallucination Rate** | `<= 2%` | **0.0%** | Pass |
| **Transfer / Handoff Success Rate** | `>= 98%` | **100.0%** | Pass |
| **P50 First-Audio Latency (Live Deepgram TTS)** | `< 800 ms` *(internal goal)* | **483.7 ms** | Pass |
| **P95 Scenario Latency (Deterministic Engine)** | `<= 2.0 s` | **3.97 ms** *(evals)* / **7.03 ms** *(18-turn offline WS)* | Pass |
| **P95 Full-Turn Latency (Live Multi-Sentence TTS)** | `<= 2.0 s` | **3,049.64 ms** *(first audio at 495.5 ms)* | Note* |
| **Cost per Successfully Resolved Call** *(headline)* | Minimized | **`$0.008011`** *(< 1 cent / call)* | Pass |

*\*Note: Multi-sentence live turns emit Sentence 1 audio at ~484 ms P50; total turn completion includes sequential synthesis of sentences 2–3.*

## 2. Cost Breakdown (Measured Across 4 Resolved Calls / 18 Turns)

| Metric | Measured Value |
|---|---|
| Resolved Calls / Total Calls | `4 / 4` |
| Total Turns | `18` |
| Total Cost (4 Calls) | `$0.032045` |
| **Cost per Successfully Resolved Call** | **`$0.008011`** |
| Unit Price Table (`config.py`) | STT `$0.000072/s`, LLM In `$0.00015/1k`, LLM Out `$0.0006/1k`, TTS `$0.015/1k chars` |

## 3. Standard 10-Scenario Evaluation Summary (`scripts/run_evals.py`)

| Scenario | Description | Result | Observed Latency |
|---|---|---|---|
| 01 | Business-hours FAQ | **PASS** | `3.97 ms` |
| 02 | Out-of-KB question ("I don't know" + human offer) | **PASS** | `0.54 ms` |
| 03 | Valid appointment booking | **PASS** | `2.35 ms` |
| 04 | Slot unavailable at commit time | **PASS** | `0.40 ms` |
| 05 | Reschedule existing appointment | **PASS** | `0.65 ms` |
| 06 | Caller barge-in interruption | **PASS** | `59.40 ms` |
| 07 | Background noise / Hinglish speech | **PASS** | `0.45 ms` |
| 08 | Human handoff + unavailable fallback | **PASS** | `0.81 ms` |
| 09 | Connected API timeout recovery | **PASS** | `0.96 ms` |
| 10 | Unauthorized access to another customer's info | **PASS** | `0.16 ms` |

## 4. Latency & Cost Optimizations Applied
1. **Persistent HTTP Keep-Alive Pooling (`stt.py`, `llm.py`, `tts.py`)**: Reusing `httpx.AsyncClient` across turns within each call cut live P50 first-audio latency from `1,533 ms` down to **`483.7 ms`** (3.17x speedup) by eliminating per-turn TLS handshakes.
2. **Sentence-Chunked Streaming TTS (`chunker.py`)**: Flushes the first clause at `>=3` words on punctuation so playback starts immediately while remaining sentences stream.
3. **Deterministic Booking Engine & MCP (`dialog_engine.py`, `mcp_server.py`)**: Resolves slot state, dates, validation, and FAQ lookups locally in `<5 ms`, avoiding expensive multi-round LLM tool loops and keeping Cost per Resolved Call under **1 cent** (`$0.0080`).
4. **Concise Spoken Prompts**: 1–2 sentence replies without markdown minimize TTS characters (the dominant cost driver) and output tokens.
5. **Barge-In Cancellation & Adaptive VAD (`ws_voice.py`, `vad.py`)**: Immediately cancels in-flight generation/TTS and flushes browser audio (`clear_audio`) on interruption.
