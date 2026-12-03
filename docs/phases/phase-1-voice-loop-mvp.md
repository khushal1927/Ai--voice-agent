# Phase 1: Voice Loop MVP

**Owner**: Khushal *(runs in parallel with Manthan's Phase 2)*  
**Branch**: `khushal/phase-1-voice-loop`

## Goal
Build the first end-to-end conversational voice loop—mic audio → streaming STT → LLM reply → TTS → audio playback—using a minimal CLI or simple browser mic test page.

## Deliverables
- Streaming STT client wrapper (`backend/app/voice/stt.py`)
- Minimal LLM conversation wrapper (`backend/app/agent/llm.py`) with concise voice-friendly system prompt
- TTS synthesis wrapper (`backend/app/voice/tts.py`)
- WebSocket voice gateway endpoint (`backend/app/api/ws_voice.py`) orchestrating one full turn
- Simple browser mic test page (or Python CLI mic client in `scripts/`) to verify live conversation

## Task Checklist
- [x] Define abstract interfaces for `STTProvider`, `LLMProvider`, and `TTSProvider` in `backend/app/voice/` and `backend/app/agent/` to keep vendor SDKs swappable.
- [x] Implement streaming STT client accepting PCM16/WebM audio chunks and emitting partial and final transcripts.
- [x] Implement LLM chat client configured for short, natural spoken responses (1–2 sentences, no markdown formatting).
- [x] Implement TTS client converting assistant text replies into playable audio frames (PCM/MP3/WAV).
- [x] Build `WS /ws/voice` endpoint in `backend/app/api/ws_voice.py` to manage session audio input, transcript dispatch, and audio output frames.
- [x] Create a minimal browser mic capture + playback test page (or CLI audio loop in `scripts/voice_cli.py`) to stream audio to `/ws/voice`.
- [x] Wire a basic single-turn state machine (Listening → Thinking → Speaking) and log transcript and reply text per turn.
- [x] Verify a 5-turn natural conversation end-to-end on real microphone input and save sample latency measurements.

## Exit Criteria
- User speaks into a mic, hears a coherent spoken reply, and completes a multi-turn conversation without manual restarts.
- Transcripts and replies appear cleanly in backend logs with no unhandled WebSocket exceptions on disconnect.

## Risks / Notes
- Audio sample rate / encoding mismatch (e.g., browser 48kHz WebM/Opus vs STT 16kHz PCM16) is the #1 Phase 1 failure mode; standardize codec negotiation at session start.
- Keep responses plain spoken text—markdown bullets or asterisks sound unnatural in TTS.
