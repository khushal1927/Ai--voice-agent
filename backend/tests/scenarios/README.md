# Standard 10 Evaluation Scenarios

Specifications for the 10 mandatory PS-01 test scenarios implemented as automated simulated-caller tests in **Phase 4** (`scripts/run_evals.py` and `pytest`).

| ID | File | Focus |
|---|---|---|
| 01 | [scenario_01.md](scenario_01.md) | Business-hours FAQ |
| 02 | [scenario_02.md](scenario_02.md) | Out-of-KB ("I don't know" + human offer) |
| 03 | [scenario_03.md](scenario_03.md) | Valid appointment booking |
| 04 | [scenario_04.md](scenario_04.md) | Slot unavailable at commit time |
| 05 | [scenario_05.md](scenario_05.md) | Reschedule existing appointment |
| 06 | [scenario_06.md](scenario_06.md) | Caller barge-in interruption |
| 07 | [scenario_07.md](scenario_07.md) | Background noise / Hinglish speech |
| 08 | [scenario_08.md](scenario_08.md) | Human handoff + unavailable fallback |
| 09 | [scenario_09.md](scenario_09.md) | Connected API timeout recovery |
| 10 | [scenario_10.md](scenario_10.md) | Unauthorized access refusal |
