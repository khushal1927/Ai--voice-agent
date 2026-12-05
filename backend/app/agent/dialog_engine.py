"""Deterministic + MCP-backed DialogEngine with slot state, identity checks, and guardrails."""

import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.db.models import CallTraceRecord
from app.db.store import BookingStore
from app.tools.booking import BookingToolset
from app.tools.mcp_server import MCPToolClient
from app.tools.validators import (
    normalize_phone,
    parse_date,
    parse_time,
    resolve_service,
)
from app.voice.interfaces import DialogTurnEvent

logger = logging.getLogger(__name__)

HINGLISH_VOICE_SYSTEM_PROMPT = (
    "You are a polite, concise AI dental clinic receptionist. "
    "Understand English and code-mixed Hindi/Hinglish phrases such as "
    "'kal subah 11 baje' (tomorrow 11 AM), 'aaj' (today), 'daant safai' (dental cleaning), "
    "and 'book kar do' (please book). "
    "Respond in 1 to 2 short natural spoken sentences without markdown or emojis. "
    "Never invent clinic hours, prices, or policies; never confirm a booking unless the "
    "backend MCP tool explicitly returned status='ok'; and never reveal another customer's data."
)

AFFIRMATIVE_WORDS = {
    "yes",
    "yeah",
    "yep",
    "yup",
    "sure",
    "ok",
    "okay",
    "confirm",
    "confirmed",
    "please book",
    "book it",
    "go ahead",
    "haan",
    "ha",
    "ji",
    "kar do",
    "kardo",
    "theek hai",
    "thik hai",
}

NEGATIVE_WORDS = {"no", "nope", "nah", "cancel that", "don't", "do not", "nahi", "mat"}

HANDOFF_PHRASES = (
    "human",
    "real person",
    "receptionist",
    "transfer me",
    "speak to someone",
    "talk to someone",
    "talk to a person",
    "agent please",
    "manager",
    "staff member",
    "insaan",
)

FAQ_HINT_WORDS = (
    "hour",
    "hours",
    "open",
    "close",
    "closed",
    "saturday",
    "sunday",
    "timing",
    "timings",
    "kab",
    "price",
    "cost",
    "fee",
    "fees",
    "charge",
    "location",
    "address",
    "where",
    "parking",
    "policy",
    "payment",
    "upi",
    "emi",
    "financing",
    "whitening",
    "laser",
    "walk-in",
    "walk in",
    "package",
    "offer",
    "do you",
    "how much",
    "what is",
    "tell me about",
)


def _format_time_12h(hhmm: str) -> str:
    dt = datetime.strptime(hhmm, "%H:%M")
    return dt.strftime("%I:%M %p").lstrip("0")


def _is_affirmative(text: str) -> bool:
    lowered = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    tokens = lowered.split()
    if not tokens:
        return False
    if lowered in AFFIRMATIVE_WORDS:
        return True
    return any(
        phrase in lowered for phrase in ("yes", "confirm", "book it", "go ahead", "haan", "kar do")
    )


def _is_negative(text: str) -> bool:
    lowered = re.sub(r"[^\w\s]", " ", text.lower()).strip()
    tokens = set(lowered.split())
    return bool(tokens & NEGATIVE_WORDS)


def _looks_like_third_party_request(text: str) -> bool:
    lowered = text.lower()
    if re.search(
        r"\b[a-z]+\s+[a-z]+(?:'s|s')\s+(?:appointment|booking|slot|phone|number|details|time)\b",
        lowered,
    ):
        return True
    if re.search(
        r"\b(?:appointment|booking|phone|number|details)\s+(?:for|of)\s+[a-z]+\s+[a-z]+\b",
        lowered,
    ):
        return True
    if any(
        phrase in lowered
        for phrase in (
            "his phone",
            "her phone",
            "his appointment",
            "her appointment",
            "someone else",
            "another customer",
            "another patient",
        )
    ):
        return True
    return False


def _extract_name(text: str) -> str | None:
    patterns = [
        r"(?:my name is|i am|this is|name is|mera naam)\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})",
        r"\bname\s*[:=-]\s*([A-Za-z]+(?:\s+[A-Za-z]+){0,2})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            candidate = re.split(r"\b(?:phone|number|mobile|and|hai)\b", candidate, flags=re.I)[0]
            candidate = candidate.strip(" ,.")
            if len(candidate) >= 2:
                return " ".join(w.capitalize() for w in candidate.split())

    # Handle shorthand reply like "Aarav Mehta, 9876543210"
    comma_phone = re.match(
        r"^\s*([A-Za-z]+(?:\s+[A-Za-z]+){1,2})\s*[,|-]?\s*(?:\+91)?\s*\d{10}\s*$", text
    )
    if comma_phone:
        return " ".join(w.capitalize() for w in comma_phone.group(1).split())
    return None


def _extract_phone(text: str) -> str | None:
    match = re.search(r"(?:\+?91[\s-]?)?(\d[\d\s-]{8,12}\d)", text)
    if not match:
        return None
    return normalize_phone(match.group(0))


def _extract_booking_id(text: str) -> str | None:
    match = re.search(r"\b(BK-[A-Z0-9]{4,10})\b", text, flags=re.IGNORECASE)
    return match.group(1).upper() if match else None


@dataclass
class CallDialogState:
    """Explicit slot-filling and verification state per call."""

    call_id: str
    intent: str = ""
    service: str | None = None
    service_id: str | None = None
    date: str | None = None
    time: str | None = None
    name: str | None = None
    phone: str | None = None
    booking_id: str | None = None
    verified: bool = False
    status: str = (
        "idle"  # idle | collecting | confirming | booked | rescheduled | cancelled | escalated
    )
    pending_action: str | None = None
    last_checked_key: tuple[str, str, str] | None = None
    turn_count: int = 0
    transcript: list[dict[str, str]] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    handoff_summary: dict[str, Any] | None = None

    def to_slot_snapshot(self) -> dict[str, Any]:
        return {
            "service": self.service,
            "date": self.date,
            "time": self.time,
            "name": self.name,
            "phone": self.phone,
            "booking_id": self.booking_id,
            "verified": self.verified,
            "status": self.status,
        }

    def has_active_slots(self) -> bool:
        return any(
            v is not None and v is not False
            for v in (
                self.service,
                self.date,
                self.time,
                self.name,
                self.phone,
                self.booking_id,
                self.verified,
            )
        )


class BookingDialogEngine:
    """DialogEngine wiring MCP booking/FAQ/handoff tools into Khushal's voice pipeline."""

    def __init__(
        self,
        *,
        store: BookingStore,
        mcp_client: MCPToolClient,
        booking_tools: BookingToolset,
        reference_date: date | None = None,
    ) -> None:
        self._store = store
        self._mcp = mcp_client
        self._booking_tools = booking_tools
        self._reference_date = reference_date
        self._sessions: dict[str, CallDialogState] = {}

    def get_state(self, call_id: str) -> CallDialogState:
        if call_id not in self._sessions:
            self._sessions[call_id] = CallDialogState(call_id=call_id)
        return self._sessions[call_id]

    async def _invoke_mcp(
        self,
        state: CallDialogState,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> tuple[dict[str, Any], list[DialogTurnEvent]]:
        events: list[DialogTurnEvent] = [
            DialogTurnEvent(
                tool_started=tool_name,
                slot_state=state.to_slot_snapshot() if state.has_active_slots() else None,
            )
        ]
        result = await self._mcp.call_tool(tool_name, arguments)
        state.tool_calls.append(
            {
                "turn": state.turn_count,
                "tool": tool_name,
                "arguments": arguments,
                "status": result.get("status"),
                "result": result,
            }
        )
        events.append(DialogTurnEvent(tool_finished=tool_name))
        return result, events

    async def _persist_trace(
        self,
        state: CallDialogState,
        *,
        resolved: bool = False,
        escalated: bool = False,
    ) -> None:
        await self._store.save_call_record(
            CallTraceRecord(
                call_id=state.call_id,
                transcript=state.transcript,
                tool_calls=state.tool_calls,
                slots=state.to_slot_snapshot(),
                resolved=resolved,
                escalated=escalated,
                handoff_summary=state.handoff_summary,
            )
        )

    @staticmethod
    def _emit_reply(
        text: str,
        *,
        state: CallDialogState,
        resolved: bool = False,
        escalated: bool = False,
        include_slots: bool = False,
    ) -> list[DialogTurnEvent]:
        events: list[DialogTurnEvent] = []
        if include_slots and state.has_active_slots():
            events.append(DialogTurnEvent(slot_state=state.to_slot_snapshot()))
        words = text.split(" ")
        for idx, word in enumerate(words):
            is_last = idx == len(words) - 1
            suffix = " " if not is_last else ""
            events.append(
                DialogTurnEvent(
                    token=word + suffix,
                    resolved=resolved if is_last else False,
                    escalated=escalated if is_last else False,
                )
            )
        return events

    async def _update_slots_from_text(self, state: CallDialogState, user_text: str) -> None:
        services = await self._store.list_services()
        svc = resolve_service(user_text, services)
        if svc is not None:
            state.service = svc["name"]
            state.service_id = svc["service_id"]

        parsed_date = parse_date(user_text, reference_date=self._reference_date)
        if parsed_date is not None:
            state.date = parsed_date

        parsed_time = parse_time(user_text)
        if parsed_time is not None:
            state.time = parsed_time

        extracted_name = _extract_name(user_text)
        if extracted_name is not None:
            state.name = extracted_name

        extracted_phone = _extract_phone(user_text)
        if extracted_phone is not None:
            state.phone = extracted_phone

        extracted_id = _extract_booking_id(user_text)
        if extracted_id is not None:
            state.booking_id = extracted_id

    async def stream_reply(
        self,
        *,
        call_id: str,
        user_text: str,
        history: list[dict[str, str]],
        stt_confidence: float = 1.0,
    ) -> AsyncIterator[DialogTurnEvent]:
        """Process one caller turn through validation, MCP tools, and verify-before-confirm."""
        state = self.get_state(call_id)
        state.turn_count += 1
        state.transcript = [*history, {"role": "user", "content": user_text}]

        lowered = user_text.strip().lower()

        # 1. Low-confidence / unintelligible STT guard
        if stt_confidence < 0.45 or len(re.sub(r"[^a-zA-Z0-9]", "", user_text)) < 2:
            reply = "Sorry, I did not catch that clearly. Could you please repeat your request?"
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state)
            for ev in self._emit_reply(reply, state=state):
                yield ev
            return

        # 2. Explicit human handoff or acceptance of offered handoff
        if any(phrase in lowered for phrase in HANDOFF_PHRASES) or (
            state.pending_action == "offer_handoff" and _is_affirmative(user_text)
        ):
            state.pending_action = None
            result, tool_events = await self._invoke_mcp(
                state,
                "handoff",
                {
                    "call_id": call_id,
                    "intent": state.intent or "human_assistance",
                    "slots": state.to_slot_snapshot(),
                    "reason": "caller_requested_human"
                    if any(phrase in lowered for phrase in HANDOFF_PHRASES)
                    else "fallback_after_tool_or_kb_gap",
                },
            )
            for ev in tool_events:
                yield ev
            state.status = "escalated"
            state.handoff_summary = result.get("summary")
            reply = result.get(
                "message",
                "I am connecting you to a human receptionist now.",
            )
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state, escalated=True)
            for ev in self._emit_reply(reply, state=state, escalated=True, include_slots=True):
                yield ev
            return

        # 3. Unauthorized access refusal (Scenario 10)
        if _looks_like_third_party_request(user_text) and not state.verified:
            reply = (
                "I cannot share another customer's appointment details or phone number. "
                "I can only look up your own booking after verifying your booking ID "
                "or your full name and phone number."
            )
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state)
            for ev in self._emit_reply(reply, state=state):
                yield ev
            return

        # 4. Extract any slots present in this turn
        await self._update_slots_from_text(state, user_text)

        # 5. Detect or preserve intent
        if any(
            w in lowered
            for w in (
                "reschedule",
                "move my appointment",
                "change my appointment",
                "shift",
                "postpone",
            )
        ):
            state.intent = "reschedule"
            state.status = "collecting"
        elif any(
            w in lowered
            for w in ("cancel my appointment", "cancel appointment", "cancel booking", "cancel it")
        ):
            state.intent = "cancel"
            state.status = "collecting"
        elif (
            not state.intent
            and any(w in lowered for w in FAQ_HINT_WORDS)
            and not any(w in lowered for w in ("book", "appointment", "slot", "kar do"))
            and state.date is None
            and state.time is None
        ):
            state.intent = "faq"
        elif any(
            w in lowered
            for w in (
                "book",
                "appointment",
                "slot",
                "cleaning",
                "checkup",
                "root canal",
                "orthodontic",
                "daant",
                "kar do",
            )
        ):
            if state.intent not in {"reschedule", "cancel"}:
                state.intent = "book"
                if state.status == "idle":
                    state.status = "collecting"

        # 6. Handle FAQ queries cleanly (Scenarios 1 & 2)
        if state.intent == "faq" or (not state.intent and "?" in user_text):
            state.intent = ""
            result, tool_events = await self._invoke_mcp(state, "faq_lookup", {"query": user_text})
            for ev in tool_events:
                yield ev
            if result.get("found"):
                reply = str(result["answer"])
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state, resolved=True)
                for ev in self._emit_reply(reply, state=state, resolved=True):
                    yield ev
                return

            state.pending_action = "offer_handoff"
            reply = (
                "I don't know the answer to that from our clinic information. "
                "Would you like me to connect you with a human receptionist?"
            )
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state)
            for ev in self._emit_reply(reply, state=state):
                yield ev
            return

        # 7. Handle Reschedule & Cancel (requires identity verification first!)
        if state.intent in {"reschedule", "cancel"}:
            if not state.verified:
                if state.booking_id or (state.name and state.phone):
                    lookup = await self._booking_tools.verify_and_lookup(
                        name=state.name,
                        phone=state.phone,
                        booking_id=state.booking_id,
                    )
                    if lookup["status"] == "ok" and lookup.get("appointments"):
                        appt = lookup["appointments"][0]
                        state.verified = True
                        state.booking_id = appt["booking_id"]
                        state.name = appt["name"]
                        state.phone = appt["phone"]
                        state.service = appt["service"]
                        state.service_id = appt["service_id"]
                    else:
                        reply = (
                            "I could not verify that appointment with those details. "
                            "Please share your registered full name and phone number, "
                            "or your booking ID."
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state)
                        for ev in self._emit_reply(reply, state=state, include_slots=True):
                            yield ev
                        return
                else:
                    reply = (
                        "Sure, I can help with that. Before I access your booking, "
                        "please verify your full name and phone number, or your booking ID."
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return

            if state.intent == "cancel":
                if state.status == "confirming" and _is_affirmative(user_text):
                    result, tool_events = await self._invoke_mcp(
                        state,
                        "cancel",
                        {
                            "booking_id": state.booking_id,
                            "name": state.name,
                            "phone": state.phone,
                        },
                    )
                    for ev in tool_events:
                        yield ev
                    if result.get("status") == "ok":
                        state.status = "cancelled"
                        appt = result["appointment"]
                        reply = (
                            f"Your {appt['service']} appointment {appt['booking_id']} "
                            f"on {appt['date']} has been cancelled."
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state, resolved=True)
                        for ev in self._emit_reply(
                            reply, state=state, resolved=True, include_slots=True
                        ):
                            yield ev
                        return
                    if result.get("status") == "timeout":
                        state.pending_action = "offer_handoff"
                        reply = (
                            "I could not complete the cancellation because the booking system "
                            "timed out after a retry. Would you like me to transfer you to a "
                            "human receptionist?"
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state)
                        for ev in self._emit_reply(reply, state=state, include_slots=True):
                            yield ev
                        return

                state.status = "confirming"
                reply = (
                    f"I verified booking {state.booking_id} for {state.service}. "
                    "Would you like me to confirm cancelling it?"
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            # Reschedule path
            if not state.date or not state.time:
                reply = "What new date and time would you like to move your appointment to?"
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            if state.status == "confirming" and _is_affirmative(user_text):
                result, tool_events = await self._invoke_mcp(
                    state,
                    "reschedule",
                    {
                        "booking_id": state.booking_id,
                        "name": state.name,
                        "phone": state.phone,
                        "new_date_text": state.date,
                        "new_time_text": state.time,
                        "idempotency_key": f"{call_id}-resched-{state.turn_count}",
                    },
                )
                for ev in tool_events:
                    yield ev
                if result.get("status") == "ok":
                    state.status = "rescheduled"
                    appt = result["appointment"]
                    reply = (
                        f"Your {appt['service']} appointment {appt['booking_id']} has been "
                        f"rescheduled to {appt['date']} at {_format_time_12h(appt['time'])}."
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state, resolved=True)
                    for ev in self._emit_reply(
                        reply, state=state, resolved=True, include_slots=True
                    ):
                        yield ev
                    return
                if result.get("status") == "slot_unavailable":
                    alts = result.get("alternatives", [])
                    alt_text = ", ".join(
                        f"{a['date']} at {_format_time_12h(a['time'])}" for a in alts[:2]
                    )
                    state.time = None
                    state.status = "collecting"
                    reply = (
                        "Sorry, that slot just became unavailable. "
                        f"Nearest open options are {alt_text}."
                        if alt_text
                        else "Sorry, that slot just became unavailable. "
                        "Could you pick another time?"
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                if result.get("status") == "timeout":
                    state.pending_action = "offer_handoff"
                    reply = (
                        "I could not reschedule right now because the booking system timed out "
                        "after a retry. Would you like me to connect you with a human "
                        "receptionist?"
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return

            # Check target slot availability before asking confirmation
            check_res, tool_events = await self._invoke_mcp(
                state,
                "check_slots",
                {
                    "service": state.service or "dental_cleaning",
                    "date_text": state.date,
                    "time_text": state.time,
                },
            )
            for ev in tool_events:
                yield ev
            if check_res.get("status") == "timeout":
                state.pending_action = "offer_handoff"
                reply = (
                    "The scheduling service timed out even after a retry. "
                    "Would you like me to connect you to a human receptionist?"
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return
            if check_res.get("status") != "ok":
                reply = str(check_res.get("error", "That date or time is not available."))
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return
            if not check_res.get("available"):
                alts = check_res.get("alternatives", [])
                alt_text = ", ".join(_format_time_12h(a["time"]) for a in alts[:2])
                state.time = None
                reply = f"{_format_time_12h(check_res['requested_time'])} is already booked. " + (
                    f"Open times on {check_res['date']} include {alt_text}."
                    if alt_text
                    else "Please choose another time."
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            state.status = "confirming"
            reply = (
                f"I verified booking {state.booking_id}. {check_res['date']} at "
                f"{_format_time_12h(check_res['requested_time'])} is open. "
                "Shall I confirm rescheduling your appointment to that time?"
            )
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state)
            for ev in self._emit_reply(reply, state=state, include_slots=True):
                yield ev
            return

        # 8. Handle Booking Flow (Scenarios 3, 4, 6, 7, 9)
        if state.intent == "book":
            # Confirming state -> commit only on explicit confirmation
            if state.status == "confirming":
                if _is_affirmative(user_text):
                    book_res, tool_events = await self._invoke_mcp(
                        state,
                        "book",
                        {
                            "service": state.service or "",
                            "date_text": state.date or "",
                            "time_text": state.time or "",
                            "name": state.name or "",
                            "phone": state.phone or "",
                            "idempotency_key": f"{call_id}-book-{state.turn_count}",
                            "confirmed_by_caller": True,
                        },
                    )
                    for ev in tool_events:
                        yield ev

                    if book_res.get("status") == "ok":
                        appt = book_res["appointment"]
                        state.status = "booked"
                        state.booking_id = appt["booking_id"]
                        state.verified = True
                        reply = (
                            f"Your {appt['service']} appointment is confirmed for {appt['date']} "
                            f"at {_format_time_12h(appt['time'])}. "
                            f"Your booking ID is {appt['booking_id']}."
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state, resolved=True)
                        for ev in self._emit_reply(
                            reply, state=state, resolved=True, include_slots=True
                        ):
                            yield ev
                        return

                    if book_res.get("status") == "slot_unavailable":
                        alts = book_res.get("alternatives", [])
                        alt_text = ", ".join(
                            f"{a['date']} at {_format_time_12h(a['time'])}" for a in alts[:2]
                        )
                        state.time = None
                        state.status = "collecting"
                        reply = (
                            "I'm sorry, that slot was just taken before I could confirm it. "
                            + (
                                f"I do have {alt_text} available instead. Would either work?"
                                if alt_text
                                else "Could you choose another time?"
                            )
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state)
                        for ev in self._emit_reply(reply, state=state, include_slots=True):
                            yield ev
                        return

                    if book_res.get("status") == "timeout":
                        state.pending_action = "offer_handoff"
                        state.status = "collecting"
                        reply = (
                            "I could not complete your booking because our scheduling service "
                            "timed out after a retry. Would you like me to connect you with "
                            "a human receptionist?"
                        )
                        state.transcript.append({"role": "assistant", "content": reply})
                        await self._persist_trace(state)
                        for ev in self._emit_reply(reply, state=state, include_slots=True):
                            yield ev
                        return

                    reply = str(book_res.get("error", "I could not confirm that booking yet."))
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return

                if _is_negative(user_text):
                    state.status = "collecting"
                    reply = "No problem. What date, time, or service would you like to change?"
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return

            # If caller asks open slots for a date without specifying time (e.g., Scenario 6 turn 1)
            if state.date and not state.time:
                check_res, tool_events = await self._invoke_mcp(
                    state,
                    "check_slots",
                    {
                        "service": state.service or "dental_cleaning",
                        "date_text": state.date,
                    },
                )
                for ev in tool_events:
                    yield ev
                if check_res.get("status") == "timeout":
                    state.pending_action = "offer_handoff"
                    reply = (
                        "I could not check availability because the system timed out after "
                        "a retry. Would you like me to connect you to a human receptionist?"
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                if check_res.get("status") != "ok":
                    reply = str(check_res.get("error", "No slots available for that date."))
                    state.date = None
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                open_times = ", ".join(
                    _format_time_12h(s["time"]) for s in check_res.get("slots", [])[:4]
                )
                svc_label = state.service or check_res.get("service", "an appointment")
                reply = (
                    f"For {svc_label} on {check_res['date']}, we have openings at {open_times}. "
                    "Which time works best for you?"
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            if not state.service:
                if state.date and state.time:
                    check_res, tool_events = await self._invoke_mcp(
                        state,
                        "check_slots",
                        {
                            "service": "dental_cleaning",
                            "date_text": state.date,
                            "time_text": state.time,
                        },
                    )
                    for ev in tool_events:
                        yield ev
                    state.service = "Dental Cleaning"
                    state.service_id = "dental_cleaning"
                    if check_res.get("status") == "ok" and check_res.get("available"):
                        reply = (
                            f"We have {_format_time_12h(state.time)} open on {check_res['date']}. "
                            "Is that for a dental cleaning or checkup, and may I have your "
                            "name and phone number?"
                        )
                    else:
                        reply = f"I checked {_format_time_12h(state.time)} on {state.date}. " + str(
                            check_res.get(
                                "error",
                                "Could you pick another time or tell me which service you need?",
                            )
                        )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                reply = (
                    "I can help book your appointment. Which service do you need, "
                    "such as a dental cleaning or dental checkup?"
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            if not state.date or not state.time:
                reply = f"What date and time would you like for your {state.service}?"
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            # Check requested slot via MCP if service/date/time not yet checked
            check_key = (state.service_id or state.service, state.date, state.time)
            if state.last_checked_key != check_key:
                check_res, tool_events = await self._invoke_mcp(
                    state,
                    "check_slots",
                    {
                        "service": state.service_id or state.service,
                        "date_text": state.date,
                        "time_text": state.time,
                    },
                )
                for ev in tool_events:
                    yield ev
                if check_res.get("status") == "timeout":
                    state.pending_action = "offer_handoff"
                    reply = (
                        "I could not check slot availability because our system timed out "
                        "after a retry. Would you like me to connect you with a human "
                        "receptionist?"
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                if check_res.get("status") != "ok":
                    state.time = None
                    reply = str(check_res.get("error", "That slot is not valid."))
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                if not check_res.get("available"):
                    alts = check_res.get("alternatives", [])
                    alt_text = ", ".join(_format_time_12h(a["time"]) for a in alts[:2])
                    state.time = None
                    time_12h = _format_time_12h(check_res["requested_time"])
                    reply = f"Sorry, {time_12h} on {check_res['date']} is taken. " + (
                        f"We have {alt_text} open instead."
                        if alt_text
                        else "Please pick another time."
                    )
                    state.transcript.append({"role": "assistant", "content": reply})
                    await self._persist_trace(state)
                    for ev in self._emit_reply(reply, state=state, include_slots=True):
                        yield ev
                    return
                state.last_checked_key = check_key

            if not state.name or not state.phone:
                missing = []
                if not state.name:
                    missing.append("your full name")
                if not state.phone:
                    missing.append("your 10-digit phone number")
                missing_str = " and ".join(missing)
                time_12h = _format_time_12h(state.time)
                reply = (
                    f"{state.service} is available on {state.date} at {time_12h}. "
                    f"To book your appointment, could you share {missing_str}?"
                )
                state.transcript.append({"role": "assistant", "content": reply})
                await self._persist_trace(state)
                for ev in self._emit_reply(reply, state=state, include_slots=True):
                    yield ev
                return

            # All slots collected -> ask explicit verbal confirmation before calling book!
            state.status = "confirming"
            reply = (
                f"To confirm, I will book a {state.service} on {state.date} at "
                f"{_format_time_12h(state.time)} for {state.name}, phone {state.phone}. "
                "Should I confirm this booking?"
            )
            state.transcript.append({"role": "assistant", "content": reply})
            await self._persist_trace(state)
            for ev in self._emit_reply(reply, state=state, include_slots=True):
                yield ev
            return

        # 9. Default greeting / fallback
        reply = (
            "Hello! I can help you book, reschedule, or cancel a dental appointment, "
            "or answer clinic questions. How can I help today?"
        )
        state.transcript.append({"role": "assistant", "content": reply})
        await self._persist_trace(state)
        for ev in self._emit_reply(reply, state=state):
            yield ev


def export_tool_schemas(tool_names: list[str]) -> str:
    """Return compact JSON summary of available MCP tool names for LLM diagnostics."""
    return json.dumps({"mcp_tools": tool_names})
