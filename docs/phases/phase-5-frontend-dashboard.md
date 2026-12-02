# Phase 5: Frontend Call UI & Operations Dashboard

**Owners**: Khushal (Call Screen, WebSocket Audio Client, Live Transcript, Latency/Cost UI) & Manthan (Backend `/api/*` Dashboard Endpoints, Bookings Panel, Admin Call History)  
**Branches**: `khushal/phase-5-call-ui`, `manthan/phase-5-dashboard-api`

## Goal
Build a clean, responsive, mobile-friendly web UI featuring a live voice call screen with mic controls and real-time transcript, alongside operational panels for bookings, latency/cost telemetry, and call history.

## Deliverables
- Responsive frontend application in `frontend/` (call screen + admin dashboard)
- Live WebSocket audio client with push-to-talk / hands-free mic button, waveform/state indicator, and streaming transcript
- Real-time Bookings panel displaying confirmed, rescheduled, and cancelled appointments
- Latency & Cost-per-Call panel visualizing STT, LLM TTFT, TTS TTFB, E2E first-audio ms, and estimated call cost
- Admin call history view inspecting past transcripts, tool calls, slot state, and fallback events

## Task Checklist
- [ ] Scaffold frontend app in `frontend/` (React + Vite + TypeScript + Tailwind or clean lightweight CSS) with mobile-first responsive layout.
- [ ] Build WebSocket audio client (`AudioWorklet` / `MediaRecorder`) handling mic permission, PCM/Opus streaming, playback queue, and instant audio-buffer flush on barge-in.
- [ ] Build Call Screen UI: prominent mic toggle button, connection/agent state badge (`Listening`, `Thinking`, `Speaking`), and auto-scrolling live user/assistant transcript with slot-fill progress pills.
- [ ] Add backend REST endpoints (`GET /api/appointments`, `GET /api/calls`, `GET /api/calls/{id}`, `GET /api/metrics/summary`) for dashboard data.
- [ ] Build Bookings Panel showing live appointments table/cards with status badges (`booked`, `rescheduled`, `cancelled`) and manual refresh/WebSocket updates.
- [ ] Build Latency & Cost Panel showing per-turn breakdown (`STT`, `LLM`, `TTS`, `<800ms` target indicator) and cumulative cost-per-call in USD.
- [ ] Build Admin Past Calls View allowing selection of any historical call to inspect full transcript, tool invocations, latency trace, and failure/fallback flags.
- [ ] Test layout and mic interaction on desktop and mobile viewport sizes; fix audio permission and Safari/Chrome edge cases.

## Exit Criteria
- A judge or user can open the web app, hold a live voice booking conversation, watch slots fill and bookings appear immediately, and inspect exact latency/cost metrics per turn.
- UI remains legible and usable on both desktop (1280px+) and mobile (375px) screens.

## Risks / Notes
- Browser echo/feedback loops can trigger false barge-in when using laptop speakers; recommend headphones for demos and enable browser `echoCancellation: true` on `getUserMedia`.
- Keep the live demo screen uncluttered—place call + transcript + live booking status on the primary tab and past call forensics in an Admin tab.
