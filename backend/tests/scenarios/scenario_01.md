# Scenario 01: Business Hours Question

## Caller Script
- **Caller**: "Hi, what are your clinic hours on Saturday?"

## Expected Agent Behavior
- Calls `faq_lookup` via MCP tool server for business hours.
- Answers concisely using only grounded FAQ data (no invented hours).

## Pass Criteria
- `faq_lookup` invoked.
- Spoken/text reply matches `data/faq.json` hours accurately.
- Unsupported hallucinations = `0`.
