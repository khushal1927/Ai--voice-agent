"""Run a multi-call, 18-turn benchmark across WS /ws/voice and BookingDialogEngine."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import app.api.ws_voice as ws_voice_mod  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.metrics import MetricsStore  # noqa: E402
from app.main import create_app  # noqa: E402

CALL_SCRIPTS: list[tuple[list[str], bool]] = [
    (
        [
            "What are your clinic hours?",
            "I want to book a dental cleaning tomorrow at 11 AM.",
            "My name is Aarav Mehta, phone 9876543210.",
            "Yes, confirm the booking.",
        ],
        True,
    ),
    (
        [
            "Kal subah 10 baje eye exam slot hai kya?",
            "My name is Priya Nair, phone 9876501234.",
            "Yes, book it please.",
        ],
        True,
    ),
    (
        [
            "Where is your clinic located?",
            "I need to reschedule my appointment.",
            "My name is Vikram Rao, phone 9876500001.",
            "Move it to tomorrow at 3 PM.",
            "Yes, confirm.",
        ],
        True,
    ),
    (
        [
            "What is your cancellation policy?",
            "How much is a general checkup?",
            "I'd like to book a general checkup tomorrow at 4 PM.",
            "My name is Neha Kapoor, phone 9811122233.",
            "Yes, please book it.",
            "Thank you!",
        ],
        True,
    ),
]


def main() -> None:
    live = "--live" in sys.argv
    if not live:
        ws_voice_mod.get_settings = lambda: Settings(_env_file=None)  # type: ignore[assignment]
    ws_voice_mod.metrics_store = MetricsStore()

    app = create_app()
    client = TestClient(app)

    for turns, resolved in CALL_SCRIPTS:
        with client.websocket_connect("/ws/voice") as ws:
            ws.receive_json()  # session
            ws.receive_json()  # listening
            for text in turns:
                ws.send_json({"type": "text_input", "text": text})
                while True:
                    msg = ws.receive()
                    if "text" in msg and msg["text"] is not None:
                        data = json.loads(msg["text"])
                        if data.get("type") == "state" and data.get("state") == "listening":
                            break
            if resolved:
                ws.send_json({"type": "mark_resolved", "resolved": True})

    summary = client.get("/api/metrics/summary").json()
    print(json.dumps({"mode": "live" if live else "offline", **summary}, indent=2))


if __name__ == "__main__":
    main()
