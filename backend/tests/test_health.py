import json
import logging

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import JsonFormatter, clear_log_context, set_log_context
from app.main import create_app


def test_health_endpoint_returns_ok() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "voice-agent"
    assert body["env"] in {"development", "staging", "production"}
    assert "timestamp" in body


def test_settings_detects_missing_voice_keys() -> None:
    settings = Settings(
        _env_file=None,
        stt_api_key="your_stt_api_key_here",
        llm_api_key="",
        tts_api_key="live-key-placeholder-check",
    )
    assert settings.missing_voice_keys() == ["STT_API_KEY", "LLM_API_KEY"]


def test_json_formatter_includes_call_and_turn_context() -> None:
    formatter = JsonFormatter()
    set_log_context(call_id="call-123", turn_id="turn-4")
    try:
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello %s",
            args=("world",),
            exc_info=None,
        )
        parsed = json.loads(formatter.format(record))
    finally:
        clear_log_context()

    assert parsed["level"] == "INFO"
    assert parsed["message"] == "hello world"
    assert parsed["call_id"] == "call-123"
    assert parsed["turn_id"] == "turn-4"
