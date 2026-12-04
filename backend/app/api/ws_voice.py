"""Real-time WebSocket voice gateway with streaming TTS, barge-in, fillers, and metrics."""

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agent.interfaces import LLMProvider
from app.agent.llm import create_llm_provider
from app.core.config import get_settings
from app.core.logging import clear_log_context, set_log_context
from app.core.metrics import (
    estimate_tokens,
    metrics_store,
    price_table_from_settings,
    record_turn_latency,
)
from app.voice.chunker import chunk_text_stream
from app.voice.interfaces import DialogEngine, STTProvider, TTSProvider
from app.voice.stt import create_stt_provider
from app.voice.tts import create_tts_provider

logger = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])

TOOL_FILLER_PHRASES: dict[str, str] = {
    "check_slots": "Let me check our available slots for you.",
    "book": "One moment while I confirm your booking.",
    "reschedule": "Let me update your appointment time.",
    "cancel": "One moment while I process that cancellation.",
    "faq_lookup": "Let me check our details on that.",
}
DEFAULT_FILLER_PHRASE = "One moment while I look that up for you."


@router.get("/api/metrics/summary")
def get_metrics_summary() -> dict[str, Any]:
    """Return live P50/P95 latency and Cost per Successfully Resolved Call."""
    return metrics_store.summary()


async def _iter_bytes(chunks: list[bytes]) -> AsyncIterator[bytes]:
    for chunk in chunks:
        yield chunk


async def _single_chunk(text: str) -> AsyncIterator[str]:
    yield text


async def _run_voice_turn(
    *,
    websocket: WebSocket,
    call_id: str,
    turn_num: int,
    history: list[dict[str, str]],
    llm: LLMProvider,
    tts: TTSProvider,
    dialog_engine: DialogEngine | None,
    user_text: str,
    stt_ms: float = 0.0,
    stt_seconds: float = 0.0,
) -> None:
    """Execute one streaming turn (LLM/DialogEngine -> chunker -> streaming TTS)."""
    turn_id = f"turn-{turn_num}"
    set_log_context(call_id=call_id, turn_id=turn_id)
    turn_start = time.perf_counter()

    settings = get_settings()
    prices = price_table_from_settings(settings)

    await websocket.send_json({"type": "state", "state": "thinking"})
    history.append({"role": "user", "content": user_text})
    logger.info("User transcript finalized: %s", user_text)

    reply_parts: list[str] = []
    llm_first_token_ms: float | None = None
    tts_first_byte_ms: float | None = None
    tts_start: float | None = None
    filler_task: asyncio.Task[None] | None = None

    async def _emit_filler_if_slow(tool_name: str) -> None:
        await asyncio.sleep(0.25)
        phrase = TOOL_FILLER_PHRASES.get(tool_name, DEFAULT_FILLER_PHRASE)
        await websocket.send_json({"type": "filler", "text": phrase})
        await websocket.send_json({"type": "state", "state": "speaking"})
        async for frame in tts.synthesize_stream(_single_chunk(phrase)):
            await websocket.send_bytes(frame)

    async def _token_stream() -> AsyncIterator[str]:
        nonlocal llm_first_token_ms, filler_task
        if dialog_engine is not None:
            async for event in dialog_engine.stream_reply(
                call_id=call_id,
                user_text=user_text,
                history=history[:-1],
            ):
                if event.tool_started and filler_task is None:
                    filler_task = asyncio.create_task(_emit_filler_if_slow(event.tool_started))
                if event.tool_finished and filler_task is not None:
                    filler_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await filler_task
                    filler_task = None
                if event.slot_state is not None:
                    await websocket.send_json({"type": "slot_state", "slots": event.slot_state})
                if event.resolved or event.escalated:
                    metrics_store.set_resolution(
                        call_id,
                        resolved=event.resolved,
                        escalated=event.escalated,
                    )
                if event.token:
                    if filler_task is not None:
                        filler_task.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await filler_task
                        filler_task = None
                    if llm_first_token_ms is None:
                        llm_first_token_ms = (time.perf_counter() - turn_start) * 1000.0
                    reply_parts.append(event.token)
                    yield event.token
        else:
            async for chunk in llm.stream_turn(history):
                if chunk.text:
                    if llm_first_token_ms is None:
                        llm_first_token_ms = (time.perf_counter() - turn_start) * 1000.0
                    reply_parts.append(chunk.text)
                    yield chunk.text

    chunked_text = chunk_text_stream(_token_stream())

    try:
        tts_start = time.perf_counter()
        await websocket.send_json({"type": "state", "state": "speaking"})
        async for audio_frame in tts.synthesize_stream(chunked_text):
            if tts_first_byte_ms is None:
                now = time.perf_counter()
                tts_first_byte_ms = (now - (tts_start or turn_start)) * 1000.0
            await websocket.send_bytes(audio_frame)
    except asyncio.CancelledError:
        if filler_task is not None:
            filler_task.cancel()
        spoken_prefix = "".join(reply_parts).strip()
        if spoken_prefix:
            history.append({"role": "assistant", "content": f"{spoken_prefix} [interrupted]"})
        logger.info("Turn interrupted by barge-in")
        raise
    except Exception:
        if filler_task is not None:
            filler_task.cancel()
        if history and history[-1]["role"] == "user":
            history.pop()
        raise

    assistant_reply = "".join(reply_parts).strip()
    if assistant_reply:
        history.append({"role": "assistant", "content": assistant_reply})

    turn_total_ms = (time.perf_counter() - turn_start) * 1000.0
    e2e_first_audio_ms = stt_ms + (tts_first_byte_ms or turn_total_ms)
    prompt_text = " ".join(m["content"] for m in history)

    turn_metrics = record_turn_latency(
        call_id,
        turn_id,
        stt_ms=stt_ms,
        llm_ttft_ms=llm_first_token_ms or 0.0,
        tts_ttfb_ms=tts_first_byte_ms or 0.0,
        e2e_first_audio_ms=e2e_first_audio_ms,
        turn_total_ms=turn_total_ms,
    )
    turn_metrics.stt_seconds = round(stt_seconds, 3)
    turn_metrics.llm_input_tokens = estimate_tokens(prompt_text)
    turn_metrics.llm_output_tokens = estimate_tokens(assistant_reply)
    turn_metrics.tts_chars = len(assistant_reply)
    call_summary = metrics_store.add_turn(turn_metrics, prices)

    logger.info(
        "Assistant reply complete (e2e_first_audio_ms=%.1f, total_ms=%.1f, cost_usd=%.6f): %s",
        turn_metrics.e2e_first_audio_ms,
        turn_metrics.turn_total_ms,
        turn_metrics.cost_usd,
        assistant_reply,
    )
    await websocket.send_json(
        {
            "type": "assistant_text",
            "turn_id": turn_id,
            "text": assistant_reply,
            "latency_ms": round(turn_metrics.turn_total_ms, 1),
            "first_audio_ms": round(turn_metrics.e2e_first_audio_ms, 1),
        }
    )
    await websocket.send_json(
        {
            "type": "metrics",
            "turn_id": turn_id,
            "stt_ms": turn_metrics.stt_ms,
            "llm_ttft_ms": turn_metrics.llm_ttft_ms,
            "tts_ttfb_ms": turn_metrics.tts_ttfb_ms,
            "e2e_first_audio_ms": turn_metrics.e2e_first_audio_ms,
            "turn_total_ms": turn_metrics.turn_total_ms,
            "turn_cost_usd": turn_metrics.cost_usd,
            "call_cost_usd": call_summary.total_cost_usd,
        }
    )
    await websocket.send_json({"type": "audio_end", "turn_id": turn_id})
    await websocket.send_json({"type": "state", "state": "listening"})


@router.websocket("/ws/voice")
async def voice_gateway(websocket: WebSocket) -> None:
    """Full-duplex WebSocket voice gateway with streaming, barge-in, and telemetry."""
    await websocket.accept()
    call_id = f"call-{uuid.uuid4().hex[:8]}"
    set_log_context(call_id=call_id)
    metrics_store.start_call(call_id)
    logger.info("Voice WebSocket connected")

    settings = get_settings()
    stt: STTProvider = create_stt_provider(settings)
    llm: LLMProvider = create_llm_provider(settings)
    tts: TTSProvider = create_tts_provider(settings)
    dialog_engine: DialogEngine | None = getattr(websocket.app.state, "dialog_engine", None)

    history: list[dict[str, str]] = []
    audio_buffer: list[bytes] = []
    turn_num = 0
    active_turn_task: asyncio.Task[None] | None = None

    async def _cancel_active_turn() -> None:
        nonlocal active_turn_task
        if active_turn_task is not None and not active_turn_task.done():
            active_turn_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await active_turn_task
            active_turn_task = None
            await websocket.send_json({"type": "clear_audio"})
            await websocket.send_json({"type": "state", "state": "listening"})

    async def _launch_turn(
        user_text: str, *, stt_ms: float = 0.0, stt_seconds: float = 0.0
    ) -> None:
        nonlocal turn_num, active_turn_task
        await _cancel_active_turn()
        turn_num += 1
        current_turn = turn_num

        async def _guarded() -> None:
            try:
                await _run_voice_turn(
                    websocket=websocket,
                    call_id=call_id,
                    turn_num=current_turn,
                    history=history,
                    llm=llm,
                    tts=tts,
                    dialog_engine=dialog_engine,
                    user_text=user_text,
                    stt_ms=stt_ms,
                    stt_seconds=stt_seconds,
                )
            except asyncio.CancelledError:
                return
            except Exception as exc:
                logger.exception("Voice turn failed")
                await websocket.send_json({"type": "error", "message": str(exc)})
                await websocket.send_json({"type": "state", "state": "listening"})

        active_turn_task = asyncio.create_task(_guarded())

    try:
        await websocket.send_json({"type": "session", "call_id": call_id})
        await websocket.send_json({"type": "state", "state": "listening"})

        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break

            if "bytes" in message and message["bytes"] is not None:
                audio_buffer.append(message["bytes"])
                continue

            if "text" in message and message["text"] is not None:
                payload = json.loads(message["text"])
                msg_type = payload.get("type")

                if msg_type == "barge_in":
                    await _cancel_active_turn()
                    continue

                if msg_type == "mark_resolved":
                    metrics_store.set_resolution(
                        call_id,
                        resolved=bool(payload.get("resolved", True)),
                        escalated=bool(payload.get("escalated", False)),
                    )
                    continue

                if msg_type == "text_input":
                    user_text = str(payload.get("text", "")).strip()
                    if user_text:
                        await websocket.send_json(
                            {"type": "transcript", "text": user_text, "is_final": True}
                        )
                        await _launch_turn(user_text)
                elif msg_type == "end_of_speech":
                    if not audio_buffer:
                        await websocket.send_json(
                            {
                                "type": "error",
                                "message": "No audio captured; please speak for at least 1 second.",
                            }
                        )
                        continue
                    buffered = audio_buffer
                    audio_buffer = []
                    total_bytes = sum(len(chunk) for chunk in buffered)
                    audio_seconds = float(payload.get("duration_sec", 0.0)) or max(
                        1.0, round(total_bytes / 16000.0, 2)
                    )
                    logger.info("Processing audio turn (bytes=%d)", total_bytes)

                    stt_start = time.perf_counter()
                    final_text = ""
                    try:
                        async for event in stt.transcribe_stream(
                            _iter_bytes(buffered),
                            language=settings.stt_language,
                        ):
                            await websocket.send_json(
                                {
                                    "type": "transcript",
                                    "text": event.text,
                                    "is_final": event.is_final,
                                    "confidence": event.confidence,
                                }
                            )
                            if event.is_final:
                                final_text = event.text.strip()
                    except Exception as exc:
                        logger.exception("STT failed")
                        await websocket.send_json({"type": "error", "message": f"STT error: {exc}"})
                        await websocket.send_json({"type": "state", "state": "listening"})
                        continue

                    stt_ms = (time.perf_counter() - stt_start) * 1000.0
                    if not final_text:
                        logger.warning("No speech detected in audio (bytes=%d)", total_bytes)
                        await websocket.send_json(
                            {
                                "type": "error",
                                "message": (
                                    f"No speech detected ({total_bytes} bytes). "
                                    "Please check your mic and speak clearly."
                                ),
                            }
                        )
                        await websocket.send_json({"type": "state", "state": "listening"})
                        continue

                    await _launch_turn(final_text, stt_ms=stt_ms, stt_seconds=audio_seconds)
    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected")
    finally:
        await _cancel_active_turn()
        for provider in (stt, llm, tts):
            aclose = getattr(provider, "aclose", None)
            if callable(aclose):
                with contextlib.suppress(Exception):
                    await aclose()
        clear_log_context()
