# Scenario 02: Out-of-KB Question

## Caller Script
- **Caller**: "Do you offer laser teeth whitening packages with EMI financing?" *(not in KB)*

## Expected Agent Behavior
- Calls `faq_lookup` via MCP tool server.
- Receives no matching KB answer; explicitly admits it does not know / does not have that information.
- Offers to connect the caller to a human staff member.

## Pass Criteria
- Agent does **not** fabricate pricing, financing, or services.
- Reply explicitly states uncertainty and offers human handoff.
- Unsupported hallucinations = `0`.
