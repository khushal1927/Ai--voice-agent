"""Human handoff module generating structured call summaries and unavailable fallbacks."""

import logging
import uuid
from typing import Any

from app.db.models import HandoffTicketRecord
from app.db.store import BookingStore

logger = logging.getLogger(__name__)


class HandoffManager:
    """Produces call context summaries and logs escalation/callback tickets."""

    def __init__(self, store: BookingStore, *, human_available: bool = True) -> None:
        self.store = store
        self.human_available = human_available

    async def escalate(
        self,
        *,
        call_id: str,
        intent: str,
        slots: dict[str, Any],
        reason: str,
        human_available: bool | None = None,
    ) -> dict[str, Any]:
        """Create a structured handoff summary and persist an escalation/callback ticket."""
        available = self.human_available if human_available is None else human_available
        ticket_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        summary_slots = {
            k: v
            for k, v in slots.items()
            if k in {"service", "date", "time", "name", "phone", "booking_id", "verified"} and v
        }
        ticket = HandoffTicketRecord(
            ticket_id=ticket_id,
            call_id=call_id,
            intent=intent or "general_assistance",
            reason=reason or "caller_requested_human",
            slots=summary_slots,
            human_available=available,
            status="transferred" if available else "callback_queued",
        )
        saved = await self.store.save_handoff_ticket(ticket)
        logger.info(
            "Handoff ticket %s created (call_id=%s, human_available=%s, reason=%s)",
            ticket_id,
            call_id,
            available,
            reason,
        )

        if available:
            spoken_message = (
                "I am connecting you to a human receptionist now and have shared your call summary."
            )
        else:
            spoken_message = (
                f"No human receptionist is available right now, so I have logged callback ticket "
                f"{ticket_id} and our team will call you back shortly."
            )

        return {
            "status": "ok",
            "ticket_id": ticket_id,
            "human_available": available,
            "summary": {
                "intent": saved["intent"],
                "slots": saved["slots"],
                "reason": saved["reason"],
            },
            "message": spoken_message,
        }
