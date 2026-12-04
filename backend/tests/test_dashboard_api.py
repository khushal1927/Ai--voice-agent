"""Phase 5 API tests for /api/appointments, /api/services, /api/calls, and full WS booking flow."""

import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_appointments_and_services_endpoints() -> None:
    app = create_app(Settings(_env_file=None))
    client = TestClient(app)

    services_resp = client.get("/api/services")
    assert services_resp.status_code == 200
    services = services_resp.json()
    assert len(services) == 4

    appts_resp = client.get("/api/appointments")
    assert appts_resp.status_code == 200
    rows = appts_resp.json()
    assert isinstance(rows, list)
    assert len(rows) >= 2
    assert {"service", "date", "time", "name", "status"}.issubset(rows[0].keys())


def test_ws_booking_updates_appointments_and_calls_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.ws_voice.get_settings", lambda: Settings(_env_file=None))
    app = create_app(Settings(_env_file=None))
    client = TestClient(app)

    call_id = ""
    with client.websocket_connect("/ws/voice") as ws:
        session = ws.receive_json()
        call_id = session["call_id"]
        ws.receive_json()  # listening

        for turn_text in (
            "I'd like to book a dental cleaning tomorrow at 11 AM.",
            "My name is Neha Kapoor, phone 9822233344.",
            "Yes, please book it.",
        ):
            ws.send_json({"type": "text_input", "text": turn_text})
            while True:
                msg = ws.receive()
                if "text" in msg and msg["text"]:
                    data = json.loads(msg["text"])
                    if data.get("type") == "state" and data.get("state") == "listening":
                        break

    appts = client.get("/api/appointments").json()
    neha_rows = [r for r in appts if r["name"] == "Neha Kapoor"]
    assert len(neha_rows) == 1
    assert neha_rows[0]["status"] == "confirmed"

    calls = client.get("/api/calls").json()
    assert any(c["call_id"] == call_id for c in calls)

    detail = client.get(f"/api/calls/{call_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["resolved"] is True
    assert len(body["tool_calls"]) >= 2
