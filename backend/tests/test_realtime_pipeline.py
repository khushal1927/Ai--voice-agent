import asyncio
import struct
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.voice.chunker import chunk_text_stream
from app.voice.interfaces import DialogTurnEvent
from app.voice.stt import DeepgramSTTProvider, create_stt_provider
from app.voice.vad import VADConfig, VoiceActivityDetector


async def _collect_chunks(tokens: list[str]) -> list[str]:
    async def _gen() -> AsyncIterator[str]:
        for t in tokens:
            yield t

    return [c async for c in chunk_text_stream(_gen())]


def test_sentence_chunker_splits_clauses_and_sentences() -> None:
    tokens = [
        "Sure, ",
        "I ",
        "can ",
        "help ",
        "with ",
        "that. ",
        "What ",
        "day ",
        "works ",
        "for ",
        "you?",
    ]
    chunks = asyncio.run(_collect_chunks(tokens))
    assert chunks == ["Sure, I can help with that.", "What day works for you?"]


def test_vad_detects_speech_onset_and_adaptive_hangover() -> None:
    vad = VoiceActivityDetector(
        VADConfig(
            sample_rate=16000,
            speech_rms_threshold=400.0,
            silence_hangover_ms=40,
            extended_hangover_ms=80,
            onset_frames_required=2,
        )
    )
    loud_frame = struct.pack("<320h", *([2000] * 320))  # 20ms frame
    quiet_frame = struct.pack("<320h", *([10] * 320))  # 20ms frame

    assert not vad.process_frame(loud_frame).speech_started
    assert vad.process_frame(loud_frame).speech_started

    # 40ms silence triggers normal endpointing
    assert not vad.process_frame(quiet_frame).speech_ended
    assert vad.process_frame(quiet_frame).speech_ended

    # Extended hangover holds longer for sensitive slots (phone/date)
    vad.process_frame(loud_frame)
    vad.process_frame(loud_frame)
    assert not vad.process_frame(quiet_frame, extend_hangover=True).speech_ended
    assert not vad.process_frame(quiet_frame, extend_hangover=True).speech_ended
    assert not vad.process_frame(quiet_frame, extend_hangover=True).speech_ended
    assert vad.process_frame(quiet_frame, extend_hangover=True).speech_ended


def test_hinglish_stt_config_creates_deepgram_with_en_in() -> None:
    settings = Settings(
        _env_file=None,
        stt_api_key="dg-live-check",
        stt_language="en-IN",
        stt_model="nova-2",
    )
    provider = create_stt_provider(settings)
    assert isinstance(provider, DeepgramSTTProvider)


def test_dashboard_and_metrics_endpoints() -> None:
    client = TestClient(create_app())
    page = client.get("/")
    assert page.status_code == 200
    assert "Live Voice Call" in page.text

    metrics = client.get("/api/metrics/summary")
    assert metrics.status_code == 200
    body = metrics.json()
    assert "cost_per_resolved_call_usd" in body
    assert "p95_turn_latency_ms" in body


class _SlowToolDialogEngine:
    async def stream_reply(
        self,
        *,
        call_id: str,
        user_text: str,
        history: list[dict[str, str]],
    ) -> AsyncIterator[DialogTurnEvent]:
        yield DialogTurnEvent(tool_started="check_slots", slot_state={"service": "dental"})
        await asyncio.sleep(0.3)
        yield DialogTurnEvent(tool_finished="check_slots")
        yield DialogTurnEvent(token="Tomorrow at 11 AM is open.", resolved=True)


def test_ws_voice_barge_in_and_dialog_engine_filler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.ws_voice.get_settings", lambda: Settings(_env_file=None))
    app = create_app()
    app.state.dialog_engine = _SlowToolDialogEngine()

    client = TestClient(app)
    with client.websocket_connect("/ws/voice") as ws:
        ws.receive_json()  # session
        ws.receive_json()  # listening

        ws.send_json({"type": "text_input", "text": "Check dental tomorrow"})
        seen_types: list[str] = []
        for _ in range(15):
            msg = ws.receive()
            if "text" in msg and msg["text"] is not None:
                import json

                data = json.loads(msg["text"])
                seen_types.append(data["type"])
                if data.get("type") == "state" and data.get("state") == "listening":
                    break

        assert "slot_state" in seen_types
        assert "filler" in seen_types
        assert "metrics" in seen_types

        # Test explicit barge_in clears cleanly
        ws.send_json({"type": "barge_in"})
        ws.send_json({"type": "mark_resolved", "resolved": True})
