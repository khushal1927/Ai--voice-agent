"""Domain models for services, slots, customers, appointments, handoffs, and calls."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(UTC).isoformat()


@dataclass(slots=True)
class ServiceRecord:
    """Bookable clinic service definition."""

    service_id: str
    name: str
    duration_minutes: int
    price_inr: int
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "service_id": self.service_id,
            "name": self.name,
            "duration_minutes": self.duration_minutes,
            "price_inr": self.price_inr,
            "aliases": list(self.aliases),
        }


@dataclass(slots=True)
class SlotRecord:
    """Individual bookable time slot for a service and date."""

    slot_id: str
    service_id: str
    date: str
    time: str
    status: str = "available"  # available | booked

    def to_dict(self) -> dict[str, Any]:
        return {
            "slot_id": self.slot_id,
            "service_id": self.service_id,
            "date": self.date,
            "time": self.time,
            "status": self.status,
        }


@dataclass(slots=True)
class CustomerRecord:
    """Registered caller identity record."""

    phone: str
    name: str
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "phone": self.phone,
            "name": self.name,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class AppointmentRecord:
    """Confirmed, rescheduled, or cancelled appointment."""

    booking_id: str
    slot_id: str
    service_id: str
    service: str
    date: str
    time: str
    name: str
    phone: str
    status: str  # confirmed | rescheduled | cancelled
    idempotency_key: str
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "booking_id": self.booking_id,
            "slot_id": self.slot_id,
            "service_id": self.service_id,
            "service": self.service,
            "date": self.date,
            "time": self.time,
            "name": self.name,
            "phone": self.phone,
            "status": self.status,
            "idempotency_key": self.idempotency_key,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(slots=True)
class HandoffTicketRecord:
    """Escalation / callback ticket created on human handoff."""

    ticket_id: str
    call_id: str
    intent: str
    reason: str
    slots: dict[str, Any] = field(default_factory=dict)
    human_available: bool = False
    status: str = "queued"
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticket_id": self.ticket_id,
            "call_id": self.call_id,
            "intent": self.intent,
            "reason": self.reason,
            "slots": dict(self.slots),
            "human_available": self.human_available,
            "status": self.status,
            "created_at": self.created_at,
        }


@dataclass(slots=True)
class CallTraceRecord:
    """Persisted transcript and tool trace for past-call inspection."""

    call_id: str
    transcript: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    slots: dict[str, Any] = field(default_factory=dict)
    resolved: bool = False
    escalated: bool = False
    handoff_summary: dict[str, Any] | None = None
    updated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "call_id": self.call_id,
            "transcript": list(self.transcript),
            "tool_calls": list(self.tool_calls),
            "slots": dict(self.slots),
            "resolved": self.resolved,
            "escalated": self.escalated,
            "handoff_summary": self.handoff_summary,
            "updated_at": self.updated_at,
        }
