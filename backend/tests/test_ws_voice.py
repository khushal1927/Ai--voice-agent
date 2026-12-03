import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.voice.tts import DeepgramTTSProvider, create_tts_provider


@pytest.fixture
def mock_voice_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force deterministic Mock* voice providers regardless of local `.env`."""
    monkeypatch.setattr("app.api.ws_voice.get_settings", lambda: Settings(_env_file=None))


def test_mic_test_page_served() -> None:
    client = TestClient(create_app())
    response = client.get("/mic-test")
    assert response.status_code == 200
    assert "voice-agent" in response.text


def test_ws_voice_audio_turn_end_to_end(mock_voice_settings: None) -> None:
    client = TestClient(create_app())
    with client.websocket_connect("/ws/voice") as ws:
        session_msg = ws.receive_json()
        assert session_msg["type"] == "session"
        assert session_msg["call_id"].startswith("call-")

        state_msg = ws.receive_json()
        assert state_msg == {"type": "state", "state": "listening"}

        ws.send_bytes(b"\x00\x01\x02\x03" * 64)
        ws.send_json({"type": "end_of_speech"})

        partial = ws.receive_json()
        assert partial["type"] == "transcript"
        assert partial["is_final"] is False

        final = ws.receive_json()
        assert final["type"] == "transcript"
        assert final["is_final"] is True
        assert "book" in final["text"].lower()

        assert ws.receive_json() == {"type": "state", "state": "thinking"}
        assert ws.receive_json() == {"type": "state", "state": "speaking"}

        audio_frames: list[bytes] = []
        reply = None
        while True:
            msg = ws.receive()
            if "bytes" in msg and msg["bytes"] is not None:
                audio_frames.append(msg["bytes"])
            elif "text" in msg and msg["text"] is not None:
                import json

                data = json.loads(msg["text"])
                if data["type"] == "assistant_text":
                    reply = data
                    break

        assert len(audio_frames) >= 1
        assert all(frame.startswith(b"RIFF") for frame in audio_frames)
        assert reply is not None
        assert "appointment" in reply["text"].lower()
        assert reply["latency_ms"] >= 0

        metrics = ws.receive_json()
        assert metrics["type"] == "metrics"
        assert metrics["turn_cost_usd"] >= 0

        assert ws.receive_json()["type"] == "audio_end"
        assert ws.receive_json() == {"type": "state", "state": "listening"}


def test_ws_voice_multi_turn_text_input(mock_voice_settings: None) -> None:
    client = TestClient(create_app())
    with client.websocket_connect("/ws/voice") as ws:
        ws.receive_json()  # session
        ws.receive_json()  # listening

        ws.send_json({"type": "text_input", "text": "What are your hours?"})
        assert ws.receive_json()["type"] == "transcript"
        assert ws.receive_json() == {"type": "state", "state": "thinking"}
        assert ws.receive_json() == {"type": "state", "state": "speaking"}
        assert ws.receive_bytes().startswith(b"RIFF")
        reply = ws.receive_json()
        assert "9 am to 6 pm" in reply["text"].lower()
        assert ws.receive_json()["type"] == "metrics"
        assert ws.receive_json()["type"] == "audio_end"
        assert ws.receive_json() == {"type": "state", "state": "listening"}


def test_create_tts_provider_auto_selects_deepgram_when_matching_stt_key() -> None:
    settings = Settings(
        _env_file=None,
        stt_api_key="dg-test-key",
        tts_api_key="dg-test-key",
        tts_provider="auto",
    )
    provider = create_tts_provider(settings)
    assert isinstance(provider, DeepgramTTSProvider)
