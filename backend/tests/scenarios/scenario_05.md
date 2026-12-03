# Scenario 05: Reschedule Existing Appointment

## Caller Script
- **Caller**: "I need to move my appointment to Friday at 4 PM."
- **Agent**: Asks for identity verification (`name + phone` or `booking_id`).
- **Caller**: Provides matching name and phone (or booking ID).
- **Agent**: Verifies identity, checks Friday 4 PM via `check_slots`, confirms change, and calls `reschedule`.

## Expected Agent Behavior
- Refuses to modify before identity verification passes.
- Atomically releases old slot and locks new slot via `reschedule` MCP tool.
- Confirms reschedule only after backend returns success.

## Pass Criteria
- Identity verified before lookup/modify.
- Old slot status returns to `available`; new slot is `booked`.
- `false_confirmations = 0`.
