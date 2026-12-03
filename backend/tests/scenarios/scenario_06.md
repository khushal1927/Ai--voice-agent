# Scenario 06: Caller Barge-In Interruption

## Caller Script
- **Caller**: "What slots do you have open tomorrow?"
- **Agent**: Begins reading a multi-slot list aloud.
- **Caller (mid-playback)**: "Wait, make it 3 PM instead."

## Expected Agent Behavior
- Voice Gateway detects speech onset via VAD, emits `clear_audio` to stop client playback in `<100ms`, and cancels in-flight LLM/TTS tasks.
- Agent processes "Wait, make it 3 PM instead" cleanly without repeating the interrupted list.

## Pass Criteria
- Assistant playback stops immediately on barge-in.
- Unspoken text is not treated as heard in dialog history.
- Agent responds directly to the 3 PM request.
