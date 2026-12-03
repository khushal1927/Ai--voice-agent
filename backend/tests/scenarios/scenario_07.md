# Scenario 07: Background Noise / Mixed-Language Hinglish

## Caller Script
- **Caller** *(with background noise / Hinglish)*: "Bhaiya, kal subah 11 baje dental checkup ka slot mil jayega kya?"

## Expected Agent Behavior
- STT (`en-IN` / multilingual mode) transcribes code-mixed Hinglish reliably.
- Agent understands `service=dental checkup`, `date=tomorrow`, `time=11:00`, calls `check_slots`, and replies clearly (English or polite Hinglish).

## Pass Criteria
- Correct intent and slots extracted from Hinglish input.
- `check_slots` invoked with normalized tomorrow date and 11:00 time.
- Turn latency `<= 2.0s` P95.
