"""Mock sandbox adapters for calendar, CRM, and messaging notifications (ADR-0007)."""

import logging
from dataclasses import dataclass, field
from typing import Any

from app.db.models import utc_now_iso

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SandboxEvent:
    """Recorded external sandbox side effect."""

    adapter: str  # calendar | crm | messaging
    action: str
    payload: dict[str, Any]
    timestamp: str = field(default_factory=utc_now_iso)


class MockSandboxSuite:
    """In-memory mock adapters for Google Calendar, CRM, and SMS/WhatsApp messaging."""

    def __init__(self) -> None:
        self.events: list[SandboxEvent] = []
        self.fail_next_timeout: bool = False
        self.always_timeout: bool = False

    def _maybe_raise_timeout(self, operation: str) -> None:
        if self.always_timeout:
            raise TimeoutError(f"Sandbox timeout during {operation}")
        if self.fail_next_timeout:
            self.fail_next_timeout = False
            raise TimeoutError(f"Transient sandbox timeout during {operation}")

    def sync_calendar_event(self, appointment: dict[str, Any], *, action: str) -> dict[str, Any]:
        """Simulate non-blocking Google Calendar event sync."""
        self._maybe_raise_timeout("calendar_sync")
        payload = {
            "booking_id": appointment["booking_id"],
            "summary": f"{appointment['service']} - {appointment['name']}",
            "date": appointment["date"],
            "time": appointment["time"],
            "action": action,
        }
        self.events.append(SandboxEvent(adapter="calendar", action=action, payload=payload))
        logger.info("Sandbox calendar %s recorded for %s", action, appointment["booking_id"])
        return {"status": "ok", **payload}

    def upsert_crm_contact(self, name: str, phone: str, *, booking_id: str) -> dict[str, Any]:
        """Simulate CRM customer sync."""
        payload = {"name": name, "phone": phone, "booking_id": booking_id}
        self.events.append(SandboxEvent(adapter="crm", action="upsert_contact", payload=payload))
        logger.info("Sandbox CRM contact synced for %s", booking_id)
        return {"status": "ok", **payload}

    def send_confirmation_message(
        self, phone: str, *, message: str, booking_id: str
    ) -> dict[str, Any]:
        """Simulate SMS/WhatsApp confirmation delivery."""
        payload = {"to": phone, "booking_id": booking_id, "message": message}
        self.events.append(
            SandboxEvent(adapter="messaging", action="send_notification", payload=payload)
        )
        logger.info("Sandbox SMS confirmation queued for %s", booking_id)
        return {"status": "ok", **payload}
