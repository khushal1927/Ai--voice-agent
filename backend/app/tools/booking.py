"""Deterministic backend booking tools with identity verification and atomic slot locks."""

import logging
from datetime import date
from typing import Any

from app.db.store import BookingStore
from app.tools.sandbox import MockSandboxSuite
from app.tools.validators import (
    normalize_phone,
    parse_date,
    parse_time,
    resolve_service,
    validate_business_hours,
)

logger = logging.getLogger(__name__)


class BookingToolset:
    """Backend-validated booking, reschedule, cancel, and identity lookup operations."""

    def __init__(
        self,
        store: BookingStore,
        sandbox: MockSandboxSuite | None = None,
        *,
        reference_date: date | None = None,
    ) -> None:
        self.store = store
        self.sandbox = sandbox or MockSandboxSuite()
        self.reference_date = reference_date

    async def check_slots(
        self,
        *,
        service: str,
        date_text: str,
        time_text: str | None = None,
    ) -> dict[str, Any]:
        """Validate service/date/time and check live available slots in the DB."""
        self.sandbox._maybe_raise_timeout("check_slots")

        services = await self.store.list_services()
        resolved_svc = resolve_service(service, services)
        if resolved_svc is None:
            return {
                "status": "validation_error",
                "error": f"Unknown service '{service}'. Available: "
                + ", ".join(s["name"] for s in services),
            }

        resolved_date = parse_date(date_text, reference_date=self.reference_date)
        if resolved_date is None:
            return {
                "status": "validation_error",
                "error": f"Could not understand the date '{date_text}'.",
            }

        resolved_time = parse_time(time_text) if time_text else None
        if time_text and resolved_time is None:
            return {
                "status": "validation_error",
                "error": f"Could not understand the time '{time_text}'.",
            }

        valid, reason = validate_business_hours(
            resolved_date,
            resolved_time,
            reference_date=self.reference_date,
        )
        if not valid:
            return {"status": "validation_error", "error": reason}

        if resolved_time is not None:
            exact = await self.store.find_slots(
                service_id=resolved_svc["service_id"],
                date=resolved_date,
                time=resolved_time,
                only_available=True,
            )
            alternatives = await self.store.find_nearest_slots(
                service_id=resolved_svc["service_id"],
                date=resolved_date,
                target_time=resolved_time,
                limit=3,
            )
            return {
                "status": "ok",
                "service_id": resolved_svc["service_id"],
                "service": resolved_svc["name"],
                "date": resolved_date,
                "requested_time": resolved_time,
                "available": len(exact) > 0,
                "slots": exact,
                "alternatives": [a for a in alternatives if a["time"] != resolved_time],
            }

        slots = await self.store.find_slots(
            service_id=resolved_svc["service_id"],
            date=resolved_date,
            only_available=True,
        )
        return {
            "status": "ok",
            "service_id": resolved_svc["service_id"],
            "service": resolved_svc["name"],
            "date": resolved_date,
            "available": len(slots) > 0,
            "slots": slots[:6],
        }

    async def book(
        self,
        *,
        service: str,
        date_text: str,
        time_text: str,
        name: str,
        phone: str,
        idempotency_key: str,
        confirmed_by_caller: bool = True,
    ) -> dict[str, Any]:
        """Atomically re-check slot availability and persist a confirmed booking."""
        if not confirmed_by_caller:
            return {
                "status": "confirmation_required",
                "error": "Caller must explicitly confirm booking details before committing.",
            }

        self.sandbox._maybe_raise_timeout("book")

        services = await self.store.list_services()
        resolved_svc = resolve_service(service, services)
        if resolved_svc is None:
            return {"status": "validation_error", "error": f"Unknown service '{service}'."}

        resolved_date = parse_date(date_text, reference_date=self.reference_date)
        resolved_time = parse_time(time_text)
        clean_phone = normalize_phone(phone)
        clean_name = name.strip()

        if not resolved_date:
            return {"status": "validation_error", "error": f"Invalid date '{date_text}'."}
        if not resolved_time:
            return {"status": "validation_error", "error": f"Invalid time '{time_text}'."}
        if not clean_phone:
            return {
                "status": "validation_error",
                "error": "Please provide a valid 10-digit phone number.",
            }
        if len(clean_name) < 2:
            return {"status": "validation_error", "error": "Please provide your full name."}

        valid, reason = validate_business_hours(
            resolved_date,
            resolved_time,
            reference_date=self.reference_date,
        )
        if not valid:
            return {"status": "validation_error", "error": reason}

        result = await self.store.book_slot_atomic(
            service_id=resolved_svc["service_id"],
            service_name=resolved_svc["name"],
            date=resolved_date,
            time=resolved_time,
            name=clean_name,
            phone=clean_phone,
            idempotency_key=idempotency_key,
        )
        if result["status"] != "ok":
            return result

        appt = result["appointment"]
        if not result.get("idempotent_replay"):
            self.sandbox.sync_calendar_event(appt, action="created")
            self.sandbox.upsert_crm_contact(clean_name, clean_phone, booking_id=appt["booking_id"])
            self.sandbox.send_confirmation_message(
                clean_phone,
                booking_id=appt["booking_id"],
                message=(
                    f"Confirmed: {appt['service']} on {appt['date']} at {appt['time']} "
                    f"(Ref: {appt['booking_id']})."
                ),
            )
        return result

    async def verify_and_lookup(
        self,
        *,
        name: str | None = None,
        phone: str | None = None,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        """Verify caller identity before reading any appointment details."""
        clean_phone = normalize_phone(phone) if phone else None
        verification = await self.store.verify_customer_identity(
            name=name,
            phone=clean_phone,
            booking_id=booking_id,
        )
        if not verification["verified"]:
            return {
                "status": "verification_failed",
                "reason": verification["reason"],
            }
        return {
            "status": "ok",
            "verified": True,
            "name": verification["name"],
            "phone": verification["phone"],
            "appointments": verification["appointments"],
        }

    async def reschedule(
        self,
        *,
        new_date_text: str,
        new_time_text: str,
        idempotency_key: str,
        booking_id: str | None = None,
        name: str | None = None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        """Verify caller identity and atomically move appointment to a new open slot."""
        self.sandbox._maybe_raise_timeout("reschedule")

        lookup = await self.verify_and_lookup(name=name, phone=phone, booking_id=booking_id)
        if lookup["status"] != "ok":
            return lookup

        appointments = lookup["appointments"]
        if not appointments:
            return {"status": "not_found", "error": "No active appointment found for this caller."}

        target_appt = appointments[0]
        resolved_date = parse_date(new_date_text, reference_date=self.reference_date)
        resolved_time = parse_time(new_time_text)
        if not resolved_date or not resolved_time:
            return {
                "status": "validation_error",
                "error": "Could not parse the new appointment date or time.",
            }

        valid, reason = validate_business_hours(
            resolved_date,
            resolved_time,
            reference_date=self.reference_date,
        )
        if not valid:
            return {"status": "validation_error", "error": reason}

        result = await self.store.reschedule_appointment_atomic(
            booking_id=target_appt["booking_id"],
            new_date=resolved_date,
            new_time=resolved_time,
            idempotency_key=idempotency_key,
        )
        if result["status"] == "ok" and not result.get("idempotent_replay"):
            appt = result["appointment"]
            self.sandbox.sync_calendar_event(appt, action="rescheduled")
            self.sandbox.send_confirmation_message(
                appt["phone"],
                booking_id=appt["booking_id"],
                message=(
                    f"Rescheduled: {appt['service']} moved to {appt['date']} at {appt['time']} "
                    f"(Ref: {appt['booking_id']})."
                ),
            )
        return result

    async def cancel(
        self,
        *,
        booking_id: str | None = None,
        name: str | None = None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        """Verify caller identity and cancel an active appointment, freeing its slot."""
        self.sandbox._maybe_raise_timeout("cancel")

        lookup = await self.verify_and_lookup(name=name, phone=phone, booking_id=booking_id)
        if lookup["status"] != "ok":
            return lookup

        appointments = lookup["appointments"]
        if not appointments:
            return {"status": "not_found", "error": "No active appointment found to cancel."}

        target_appt = appointments[0]
        result = await self.store.cancel_appointment_atomic(booking_id=target_appt["booking_id"])
        if result["status"] == "ok" and not result.get("already_cancelled"):
            appt = result["appointment"]
            self.sandbox.sync_calendar_event(appt, action="cancelled")
            self.sandbox.send_confirmation_message(
                appt["phone"],
                booking_id=appt["booking_id"],
                message=(
                    f"Cancelled: {appt['service']} on {appt['date']} at {appt['time']} "
                    f"(Ref: {appt['booking_id']})."
                ),
            )
        return result
