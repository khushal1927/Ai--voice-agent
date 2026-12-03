# Performance & Cost Report (`voice-agent`)

**Date**: YYYY-MM-DD  
**Team**: Khushal & Manthan  
**Commit / Tag**: `<git-sha / v0.1-freeze>`

## 1. Headline Metrics vs. Targets

| Metric | Target | Measured | Status |
|---|---|---|---|
| **Task Completion Rate** | `>= 85%` | `TBD%` | Pending |
| **False Booking Confirmations** | `0` | `TBD` | Pending |
| **Unsupported Hallucination Rate** | `<= 2%` | `TBD%` | Pending |
| **P95 Turn Latency** | `<= 2.0s` | `TBD s` | Pending |
| **P50 First-Audio Latency** *(internal goal)* | `< 800ms` | `TBD ms` | Pending |
| **Transfer / Handoff Success Rate** | `>= 98%` | `TBD%` | Pending |
| **Cost per Successfully Resolved Call** *(headline)* | Minimized | `$TBD` | Pending |

## 2. Cost Breakdown (Per Resolved Call)

| Component | Usage / Call (Avg) | Unit Price | Cost / Call (USD) |
|---|---|---|---|
| Streaming STT | `TBD sec` | `$TBD / min` | `$TBD` |
| LLM (Input + Output) | `TBD / TBD tokens` | `$TBD / 1k` | `$TBD` |
| Streaming TTS | `TBD chars` | `$TBD / 1k chars` | `$TBD` |
| **Total Cost per Successfully Resolved Call** | — | — | **`$TBD`** |

## 3. Standard 10-Scenario Evaluation Summary

| Scenario | Description | Result | Notes |
|---|---|---|---|
| 01 | Business-hours FAQ | Pending | |
| 02 | Out-of-KB question ("I don't know" + human offer) | Pending | |
| 03 | Valid appointment booking | Pending | |
| 04 | Slot becomes unavailable before commit | Pending | |
| 05 | Reschedule existing appointment | Pending | |
| 06 | Caller barge-in interruption | Pending | |
| 07 | Background noise / Hinglish speech | Pending | |
| 08 | Human handoff + unavailable fallback | Pending | |
| 09 | Connected API timeout recovery | Pending | |
| 10 | Unauthorized access to another customer's info | Pending | |

## 4. Latency & Cost Optimizations Applied
- **End-to-end streaming**: Partial STT → streaming LLM → sentence-chunked TTS.
- **Barge-in & VAD tuning**: Tuned silence hangover + `<100ms` task cancellation.
- **Prompt & output brevity**: 1–2 sentence spoken replies to cut TTS characters and LLM output tokens.
- **Deterministic tool validation**: Offloads date parsing, slot checks, and KB lookup from LLM reasoning to fast local MCP tools.
