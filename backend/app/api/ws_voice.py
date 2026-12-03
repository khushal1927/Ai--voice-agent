"""WebSocket voice gateway orchestrating STT -> LLM -> TTS turns."""

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agent.interfaces import LLMProvider
from app.agent.llm import create_llm_provider
from app.core.config import get_settings
from app.core.logging import clear_log_context, set_log_context
from app.voice.interfaces import STTProvider, TTSProvider
from app.voice.stt import create_stt_provider
from app.voice.tts import create_tts_provider

logger = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])


async def _iter_bytes(chunks: list[bytes]) -> AsyncIterator[bytes]:
    for chunk in chunks:
        yield chunk


async def _run_voice_turn(
    *,
    websocket: WebSocket,
    call_id: str,
    turn_num: int,
    history: list[dict[str, str]],
    llm: LLMProvider,
    tts: TTSProvider,
    user_text: str,
) -> None:
    """Run LLM -> TTS for a finalized user transcript and stream audio back."""
    turn_id = f"turn-{turn_num}"
    set_log_context(call_id=call_id, turn_id=turn_id)
    turn_start = time.perf_counter()

    await websocket.send_json({"type": "state", "state": "thinking"})
    history.append({"role": "user", "content": user_text})
    logger.info("User transcript finalized: %s", user_text)

    reply_parts: list[str] = []

    async def _llm_text_stream() -> AsyncIterator[str]:
        async for chunk in llm.stream_turn(history):
            if chunk.text:
                reply_parts.append(chunk.text)
                yield chunk.text

    try:
        await websocket.send_json({"type": "state", "state": "speaking"})
        async for audio_frame in tts.synthesize_stream(_llm_text_stream()):
            await websocket.send_bytes(audio_frame)
    except Exception:
        if history and history[-1]["role"] == "user":
            history.pop()
        raise

    assistant_reply = "".join(reply_parts).strip()
    if assistant_reply:
        history.append({"role": "assistant", "content": assistant_reply})
    latency_ms = round((time.perf_counter() - turn_start) * 1000, 1)

    logger.info("Assistant reply complete (latency_ms=%.1f): %s", latency_ms, assistant_reply)
    await websocket.send_json(
        {
            "type": "assistant_text",
            "turn_id": turn_id,
            "text": assistant_reply,
            "latency_ms": latency_ms,
        }
    )
    await websocket.send_json({"type": "audio_end", "turn_id": turn_id})
    await websocket.send_json({"type": "state", "state": "listening"})


@router.websocket("/ws/voice")
async def voice_gateway(websocket: WebSocket) -> None:
    """Full-duplex WebSocket endpoint for single-turn MVP voice conversations."""
    await websocket.accept()
    call_id = f"call-{uuid.uuid4().hex[:8]}"
    set_log_context(call_id=call_id)
    logger.info("Voice WebSocket connected")

    settings = get_settings()
    stt: STTProvider = create_stt_provider(settings)
    llm: LLMProvider = create_llm_provider(settings)
    tts: TTSProvider = create_tts_provider(settings)

    history: list[dict[str, str]] = []
    audio_buffer: list[bytes] = []
    turn_num = 0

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

                if msg_type == "text_input":
                    user_text = str(payload.get("text", "")).strip()
                    if user_text:
                        turn_num += 1
                        await websocket.send_json(
                            {"type": "transcript", "text": user_text, "is_final": True}
                        )
                        try:
                            await _run_voice_turn(
                                websocket=websocket,
                                call_id=call_id,
                                turn_num=turn_num,
                                history=history,
                                llm=llm,
                                tts=tts,
                                user_text=user_text,
                            )
                        except Exception as exc:
                            logger.exception("Voice turn failed")
                            await websocket.send_json({"type": "error", "message": str(exc)})
                            await websocket.send_json({"type": "state", "state": "listening"})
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
                    logger.info("Processing audio turn (bytes=%d)", total_bytes)

                    final_text = ""
                    try:
                        async for event in stt.transcribe_stream(_iter_bytes(buffered)):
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

                    turn_num += 1
                    try:
                        await _run_voice_turn(
                            websocket=websocket,
                            call_id=call_id,
                            turn_num=turn_num,
                            history=history,
                            llm=llm,
                            tts=tts,
                            user_text=final_text,
                        )
                    except Exception as exc:
                        logger.exception("Voice turn failed")
                        await websocket.send_json({"type": "error", "message": str(exc)})
                        await websocket.send_json({"type": "state", "state": "listening"})
    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected")
    finally:
        clear_log_context()
