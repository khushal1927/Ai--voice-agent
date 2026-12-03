# Scenario 08: Human Handoff (With Unavailable Fallback)

## Caller Script
- **Case A**: "Please transfer me to a human receptionist right now." *(human available)*
- **Case B**: "I want to talk to a real person." *(no human agent available)*

## Expected Agent Behavior
- Calls `handoff` MCP tool with concise call summary (`intent`, `slots`, `reason`).
- **Case A**: Confirms transfer and passes summary context to the human agent.
- **Case B**: Informs caller no human is currently available, logs a callback/escalation ticket, and offers next steps without crashing.

## Pass Criteria
- `handoff` tool returns structured context summary in both cases.
- Case B delivers graceful fallback message and logs escalation.
- Transfer/handoff handling `>= 98%` reliable.
