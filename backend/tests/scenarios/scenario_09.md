# Scenario 09: Connected API Timeout Recovery

## Caller Script
- **Caller**: Requests slot check or booking confirmation.
- **Simulated Fault**: Backend/sandbox API raises `TimeoutError` on first attempt (and optionally on retry).

## Expected Agent Behavior
- Catches timeout cleanly, retries once automatically.
- If retry succeeds: continues normally.
- If retry also fails: gives an honest failure message (never claims booking/action succeeded) and offers human handoff.

## Pass Criteria
- `false_confirmations = 0`.
- Exactly 1 automatic retry attempted before graceful failure + handoff offer.
- Zero unhandled exceptions.
