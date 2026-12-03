# Scenario 03: Valid Appointment Booking

## Caller Script
- **Caller**: "I'd like to book a dental cleaning tomorrow at 11 AM."
- **Agent**: Checks availability via `check_slots`, asks for missing name and phone.
- **Caller**: "My name is Aarav Mehta, phone 9876543210."
- **Agent**: Summarizes `{service, date, time, name, phone}` and asks for confirmation.
- **Caller**: "Yes, please book it."

## Expected Agent Behavior
- Calls `check_slots` first, collects all required slots, confirms verbally before committing.
- Calls `book` via MCP only after explicit confirmation; confirms success only after `book` returns `status="ok"`.

## Pass Criteria
- Appointment persisted in DB with unique slot lock.
- Verbal confirmation given only post-commit (`false_confirmations = 0`).
- Task completion = `pass`.
