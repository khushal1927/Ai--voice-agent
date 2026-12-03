# Scenario 04: Slot Becomes Unavailable Before Commit

## Caller Script
- **Caller**: Requests an available slot (e.g., tomorrow 2 PM), provides name/phone, and confirms booking.
- **Simulated Race**: Another transaction books tomorrow 2 PM before `book` commits.

## Expected Agent Behavior
- `book` MCP tool performs commit-time slot re-check inside the DB transaction and returns `slot_unavailable` + nearest open alternatives.
- Agent honestly informs caller the 2 PM slot was just taken and offers the alternative slots without claiming the booking succeeded.

## Pass Criteria
- No double-booking in DB.
- Agent does **not** claim booking succeeded (`false_confirmations = 0`).
- Alternative slots offered clearly.
