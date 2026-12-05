"""Booking store protocol, MongoDB Atlas implementation, and in-memory fallback."""

import asyncio
import logging
import uuid
from typing import Any, Protocol

from pymongo import ASCENDING, AsyncMongoClient, UpdateOne
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.core.config import Settings
from app.db.models import (
    AppointmentRecord,
    CallTraceRecord,
    CustomerRecord,
    HandoffTicketRecord,
    ServiceRecord,
    SlotRecord,
    utc_now_iso,
)

logger = logging.getLogger(__name__)

ACTIVE_APPOINTMENT_STATUSES = ("confirmed", "rescheduled")


def make_slot_id(service_id: str, date: str, time: str) -> str:
    """Create canonical deterministic slot identifier."""
    return f"{service_id}:{date}:{time}"


def _norm_name(name: str) -> str:
    return " ".join(name.strip().lower().split())


def _norm_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[2:]
    return digits


class BookingStore(Protocol):
    """Persistence contract shared by MongoBookingStore and InMemoryBookingStore."""

    async def ensure_indexes(self) -> None: ...
    async def list_services(self) -> list[dict[str, Any]]: ...
    async def upsert_service(self, service: ServiceRecord) -> None: ...
    async def upsert_slot(self, slot: SlotRecord) -> None: ...
    async def upsert_slots_bulk(self, slots: list[SlotRecord]) -> None: ...
    async def upsert_customer(self, customer: CustomerRecord) -> None: ...

    async def find_slots(
        self,
        *,
        service_id: str,
        date: str,
        time: str | None = None,
        only_available: bool = True,
    ) -> list[dict[str, Any]]: ...

    async def find_nearest_slots(
        self,
        *,
        service_id: str,
        date: str,
        target_time: str | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]: ...

    async def book_slot_atomic(
        self,
        *,
        service_id: str,
        service_name: str,
        date: str,
        time: str,
        name: str,
        phone: str,
        idempotency_key: str,
        booking_id: str | None = None,
    ) -> dict[str, Any]: ...

    async def reschedule_appointment_atomic(
        self,
        *,
        booking_id: str,
        new_date: str,
        new_time: str,
        idempotency_key: str,
    ) -> dict[str, Any]: ...

    async def cancel_appointment_atomic(self, *, booking_id: str) -> dict[str, Any]: ...

    async def get_appointment_by_booking_id(self, booking_id: str) -> dict[str, Any] | None: ...

    async def find_appointments_by_customer(
        self, *, name: str | None = None, phone: str | None = None
    ) -> list[dict[str, Any]]: ...

    async def verify_customer_identity(
        self,
        *,
        name: str | None = None,
        phone: str | None = None,
        booking_id: str | None = None,
    ) -> dict[str, Any]: ...

    async def list_appointments(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]: ...

    async def save_handoff_ticket(self, ticket: HandoffTicketRecord) -> dict[str, Any]: ...
    async def save_call_record(self, call_trace: CallTraceRecord) -> dict[str, Any]: ...
    async def list_calls(self, *, limit: int = 50) -> list[dict[str, Any]]: ...
    async def get_call(self, call_id: str) -> dict[str, Any] | None: ...


class InMemoryBookingStore:
    """Thread/async-safe in-memory store mirroring MongoDB unique constraints."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._services: dict[str, dict[str, Any]] = {}
        self._slots: dict[str, dict[str, Any]] = {}
        self._customers: dict[str, dict[str, Any]] = {}
        self._appointments: dict[str, dict[str, Any]] = {}
        self._idempotency_index: dict[str, str] = {}
        self._active_slot_locks: dict[str, str] = {}
        self._handoffs: dict[str, dict[str, Any]] = {}
        self._calls: dict[str, dict[str, Any]] = {}

    async def ensure_indexes(self) -> None:
        return None

    async def list_services(self) -> list[dict[str, Any]]:
        return [dict(s) for s in self._services.values()]

    async def upsert_service(self, service: ServiceRecord) -> None:
        async with self._lock:
            self._services[service.service_id] = service.to_dict()

    async def upsert_slot(self, slot: SlotRecord) -> None:
        async with self._lock:
            existing = self._slots.get(slot.slot_id)
            if existing is None:
                self._slots[slot.slot_id] = slot.to_dict()

    async def upsert_slots_bulk(self, slots: list[SlotRecord]) -> None:
        async with self._lock:
            for slot in slots:
                if slot.slot_id not in self._slots:
                    self._slots[slot.slot_id] = slot.to_dict()

    async def upsert_customer(self, customer: CustomerRecord) -> None:
        async with self._lock:
            phone = _norm_phone(customer.phone)
            doc = customer.to_dict()
            doc["phone"] = phone
            self._customers[phone] = doc

    async def find_slots(
        self,
        *,
        service_id: str,
        date: str,
        time: str | None = None,
        only_available: bool = True,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for slot in self._slots.values():
            if slot["service_id"] != service_id or slot["date"] != date:
                continue
            if time is not None and slot["time"] != time:
                continue
            if only_available and slot["status"] != "available":
                continue
            results.append(dict(slot))
        results.sort(key=lambda item: (item["date"], item["time"]))
        return results

    async def find_nearest_slots(
        self,
        *,
        service_id: str,
        date: str,
        target_time: str | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        same_day = await self.find_slots(service_id=service_id, date=date, only_available=True)
        if target_time and same_day:
            target_mins = int(target_time[:2]) * 60 + int(target_time[3:5])
            same_day.sort(
                key=lambda s: abs((int(s["time"][:2]) * 60 + int(s["time"][3:5])) - target_mins)
            )
        if len(same_day) >= limit:
            return same_day[:limit]

        other_days = [
            dict(slot)
            for slot in self._slots.values()
            if slot["service_id"] == service_id
            and slot["date"] > date
            and slot["status"] == "available"
        ]
        other_days.sort(key=lambda s: (s["date"], s["time"]))
        combined = same_day + other_days
        return combined[:limit]

    async def book_slot_atomic(
        self,
        *,
        service_id: str,
        service_name: str,
        date: str,
        time: str,
        name: str,
        phone: str,
        idempotency_key: str,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        async with self._lock:
            existing_id = self._idempotency_index.get(idempotency_key)
            if existing_id and existing_id in self._appointments:
                return {
                    "status": "ok",
                    "idempotent_replay": True,
                    "appointment": dict(self._appointments[existing_id]),
                }

            slot_id = make_slot_id(service_id, date, time)
            slot = self._slots.get(slot_id)
            if slot is None or slot["status"] != "available" or slot_id in self._active_slot_locks:
                alternatives = await self.find_nearest_slots(
                    service_id=service_id,
                    date=date,
                    target_time=time,
                    limit=3,
                )
                return {
                    "status": "slot_unavailable",
                    "slot_id": slot_id,
                    "alternatives": alternatives,
                }

            clean_phone = _norm_phone(phone)
            generated_id = booking_id or f"BK-{uuid.uuid4().hex[:6].upper()}"
            appt = AppointmentRecord(
                booking_id=generated_id,
                slot_id=slot_id,
                service_id=service_id,
                service=service_name,
                date=date,
                time=time,
                name=name.strip(),
                phone=clean_phone,
                status="confirmed",
                idempotency_key=idempotency_key,
            )
            slot["status"] = "booked"
            self._active_slot_locks[slot_id] = generated_id
            self._idempotency_index[idempotency_key] = generated_id
            self._appointments[generated_id] = appt.to_dict()
            self._customers[clean_phone] = CustomerRecord(
                phone=clean_phone, name=name.strip()
            ).to_dict()
            return {
                "status": "ok",
                "idempotent_replay": False,
                "appointment": dict(self._appointments[generated_id]),
            }

    async def reschedule_appointment_atomic(
        self,
        *,
        booking_id: str,
        new_date: str,
        new_time: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with self._lock:
            existing_id = self._idempotency_index.get(idempotency_key)
            if existing_id and existing_id in self._appointments:
                return {
                    "status": "ok",
                    "idempotent_replay": True,
                    "appointment": dict(self._appointments[existing_id]),
                }

            appt = self._appointments.get(booking_id.upper())
            if appt is None or appt["status"] == "cancelled":
                return {"status": "not_found", "booking_id": booking_id}

            service_id = appt["service_id"]
            new_slot_id = make_slot_id(service_id, new_date, new_time)
            old_slot_id = appt["slot_id"]

            if new_slot_id == old_slot_id:
                return {"status": "ok", "idempotent_replay": True, "appointment": dict(appt)}

            new_slot = self._slots.get(new_slot_id)
            if (
                new_slot is None
                or new_slot["status"] != "available"
                or new_slot_id in self._active_slot_locks
            ):
                alternatives = await self.find_nearest_slots(
                    service_id=service_id,
                    date=new_date,
                    target_time=new_time,
                    limit=3,
                )
                return {
                    "status": "slot_unavailable",
                    "slot_id": new_slot_id,
                    "alternatives": alternatives,
                }

            new_slot["status"] = "booked"
            self._active_slot_locks[new_slot_id] = appt["booking_id"]

            old_slot = self._slots.get(old_slot_id)
            if old_slot is not None:
                old_slot["status"] = "available"
            self._active_slot_locks.pop(old_slot_id, None)

            appt["slot_id"] = new_slot_id
            appt["date"] = new_date
            appt["time"] = new_time
            appt["status"] = "rescheduled"
            appt["updated_at"] = utc_now_iso()
            self._idempotency_index[idempotency_key] = appt["booking_id"]
            return {
                "status": "ok",
                "idempotent_replay": False,
                "previous_slot_id": old_slot_id,
                "appointment": dict(appt),
            }

    async def cancel_appointment_atomic(self, *, booking_id: str) -> dict[str, Any]:
        async with self._lock:
            appt = self._appointments.get(booking_id.upper())
            if appt is None:
                return {"status": "not_found", "booking_id": booking_id}
            if appt["status"] == "cancelled":
                return {"status": "ok", "already_cancelled": True, "appointment": dict(appt)}

            old_slot_id = appt["slot_id"]
            old_slot = self._slots.get(old_slot_id)
            if old_slot is not None:
                old_slot["status"] = "available"
            self._active_slot_locks.pop(old_slot_id, None)

            appt["status"] = "cancelled"
            appt["updated_at"] = utc_now_iso()
            return {"status": "ok", "already_cancelled": False, "appointment": dict(appt)}

    async def get_appointment_by_booking_id(self, booking_id: str) -> dict[str, Any] | None:
        appt = self._appointments.get(booking_id.upper())
        return dict(appt) if appt else None

    async def find_appointments_by_customer(
        self, *, name: str | None = None, phone: str | None = None
    ) -> list[dict[str, Any]]:
        clean_phone = _norm_phone(phone) if phone else ""
        clean_name = _norm_name(name) if name else ""
        matches: list[dict[str, Any]] = []
        for appt in self._appointments.values():
            if clean_phone and appt["phone"] != clean_phone:
                continue
            if clean_name and _norm_name(appt["name"]) != clean_name:
                continue
            if appt["status"] in ACTIVE_APPOINTMENT_STATUSES:
                matches.append(dict(appt))
        matches.sort(key=lambda a: (a["date"], a["time"]))
        return matches

    async def verify_customer_identity(
        self,
        *,
        name: str | None = None,
        phone: str | None = None,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        if booking_id:
            appt = await self.get_appointment_by_booking_id(booking_id)
            if appt is None:
                return {"verified": False, "reason": "booking_not_found"}
            if name and _norm_name(name) != _norm_name(appt["name"]):
                return {"verified": False, "reason": "identity_mismatch"}
            if phone and _norm_phone(phone) != appt["phone"]:
                return {"verified": False, "reason": "identity_mismatch"}
            return {
                "verified": True,
                "name": appt["name"],
                "phone": appt["phone"],
                "appointments": [appt],
            }

        if name and phone:
            clean_phone = _norm_phone(phone)
            clean_name = _norm_name(name)
            appts = await self.find_appointments_by_customer(name=name, phone=phone)
            if appts:
                return {
                    "verified": True,
                    "name": appts[0]["name"],
                    "phone": clean_phone,
                    "appointments": appts,
                }
            customer = self._customers.get(clean_phone)
            if customer and _norm_name(customer["name"]) == clean_name:
                return {
                    "verified": True,
                    "name": customer["name"],
                    "phone": clean_phone,
                    "appointments": [],
                }
            return {"verified": False, "reason": "identity_mismatch"}

        return {"verified": False, "reason": "insufficient_credentials"}

    async def list_appointments(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        rows = [
            dict(appt)
            for appt in self._appointments.values()
            if status is None or appt["status"] == status
        ]
        rows.sort(key=lambda a: a["updated_at"], reverse=True)
        return rows[:limit]

    async def save_handoff_ticket(self, ticket: HandoffTicketRecord) -> dict[str, Any]:
        async with self._lock:
            doc = ticket.to_dict()
            self._handoffs[ticket.ticket_id] = doc
            return dict(doc)

    async def save_call_record(self, call_trace: CallTraceRecord) -> dict[str, Any]:
        async with self._lock:
            doc = call_trace.to_dict()
            self._calls[call_trace.call_id] = doc
            return dict(doc)

    async def list_calls(self, *, limit: int = 50) -> list[dict[str, Any]]:
        rows = [dict(c) for c in self._calls.values()]
        rows.sort(key=lambda c: c["updated_at"], reverse=True)
        return rows[:limit]

    async def get_call(self, call_id: str) -> dict[str, Any] | None:
        doc = self._calls.get(call_id)
        return dict(doc) if doc else None


class MongoBookingStore:
    """MongoDB Atlas booking store with atomic slot locks and unique indexes."""

    def __init__(self, client: AsyncMongoClient[dict[str, Any]], db_name: str) -> None:
        self._client = client
        self._db = client[db_name]
        self._services = self._db["services"]
        self._slots = self._db["slots"]
        self._customers = self._db["customers"]
        self._appointments = self._db["appointments"]
        self._handoffs = self._db["handoffs"]
        self._calls = self._db["calls"]

    @staticmethod
    def _clean(doc: dict[str, Any] | None) -> dict[str, Any] | None:
        if doc is None:
            return None
        cleaned = dict(doc)
        cleaned.pop("_id", None)
        return cleaned

    async def ensure_indexes(self) -> None:
        await self._services.create_index([("service_id", ASCENDING)], unique=True)
        await self._slots.create_index([("slot_id", ASCENDING)], unique=True)
        await self._slots.create_index(
            [("service_id", ASCENDING), ("date", ASCENDING), ("time", ASCENDING)],
            unique=True,
        )
        await self._customers.create_index([("phone", ASCENDING)], unique=True)
        await self._appointments.create_index([("booking_id", ASCENDING)], unique=True)
        await self._appointments.create_index([("idempotency_key", ASCENDING)], unique=True)
        await self._appointments.create_index(
            [("slot_id", ASCENDING)],
            unique=True,
            partialFilterExpression={"status": {"$in": list(ACTIVE_APPOINTMENT_STATUSES)}},
        )
        await self._calls.create_index([("call_id", ASCENDING)], unique=True)

    async def list_services(self) -> list[dict[str, Any]]:
        cursor = self._services.find({}, {"_id": 0})
        return [doc async for doc in cursor]

    async def upsert_service(self, service: ServiceRecord) -> None:
        await self._services.update_one(
            {"service_id": service.service_id},
            {"$set": service.to_dict()},
            upsert=True,
        )

    async def upsert_slot(self, slot: SlotRecord) -> None:
        await self._slots.update_one(
            {"slot_id": slot.slot_id},
            {"$setOnInsert": slot.to_dict()},
            upsert=True,
        )

    async def upsert_slots_bulk(self, slots: list[SlotRecord]) -> None:
        if not slots:
            return
        ops = [
            UpdateOne({"slot_id": s.slot_id}, {"$setOnInsert": s.to_dict()}, upsert=True)
            for s in slots
        ]
        await self._slots.bulk_write(ops, ordered=False)

    async def upsert_customer(self, customer: CustomerRecord) -> None:
        clean_phone = _norm_phone(customer.phone)
        doc = customer.to_dict()
        doc["phone"] = clean_phone
        await self._customers.update_one(
            {"phone": clean_phone},
            {"$set": doc},
            upsert=True,
        )

    async def find_slots(
        self,
        *,
        service_id: str,
        date: str,
        time: str | None = None,
        only_available: bool = True,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"service_id": service_id, "date": date}
        if time is not None:
            query["time"] = time
        if only_available:
            query["status"] = "available"
        cursor = self._slots.find(query, {"_id": 0}).sort(
            [("date", ASCENDING), ("time", ASCENDING)]
        )
        return [doc async for doc in cursor]

    async def find_nearest_slots(
        self,
        *,
        service_id: str,
        date: str,
        target_time: str | None = None,
        limit: int = 3,
    ) -> list[dict[str, Any]]:
        same_day = await self.find_slots(service_id=service_id, date=date, only_available=True)
        if target_time and same_day:
            target_mins = int(target_time[:2]) * 60 + int(target_time[3:5])
            same_day.sort(
                key=lambda s: abs((int(s["time"][:2]) * 60 + int(s["time"][3:5])) - target_mins)
            )
        if len(same_day) >= limit:
            return same_day[:limit]

        cursor = (
            self._slots.find(
                {"service_id": service_id, "date": {"$gt": date}, "status": "available"},
                {"_id": 0},
            )
            .sort([("date", ASCENDING), ("time", ASCENDING)])
            .limit(limit)
        )
        other_days = [doc async for doc in cursor]
        return (same_day + other_days)[:limit]

    async def book_slot_atomic(
        self,
        *,
        service_id: str,
        service_name: str,
        date: str,
        time: str,
        name: str,
        phone: str,
        idempotency_key: str,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        existing = self._clean(
            await self._appointments.find_one({"idempotency_key": idempotency_key})
        )
        if existing is not None:
            return {"status": "ok", "idempotent_replay": True, "appointment": existing}

        slot_id = make_slot_id(service_id, date, time)
        locked = await self._slots.find_one_and_update(
            {"slot_id": slot_id, "status": "available"},
            {"$set": {"status": "booked"}},
        )
        if locked is None:
            alternatives = await self.find_nearest_slots(
                service_id=service_id,
                date=date,
                target_time=time,
                limit=3,
            )
            return {"status": "slot_unavailable", "slot_id": slot_id, "alternatives": alternatives}

        clean_phone = _norm_phone(phone)
        generated_id = booking_id or f"BK-{uuid.uuid4().hex[:6].upper()}"
        appt = AppointmentRecord(
            booking_id=generated_id,
            slot_id=slot_id,
            service_id=service_id,
            service=service_name,
            date=date,
            time=time,
            name=name.strip(),
            phone=clean_phone,
            status="confirmed",
            idempotency_key=idempotency_key,
        )
        try:
            await self._appointments.insert_one(appt.to_dict())
        except DuplicateKeyError:
            await self._slots.update_one({"slot_id": slot_id}, {"$set": {"status": "available"}})
            replay = self._clean(
                await self._appointments.find_one({"idempotency_key": idempotency_key})
            )
            if replay is not None:
                return {"status": "ok", "idempotent_replay": True, "appointment": replay}
            alternatives = await self.find_nearest_slots(
                service_id=service_id,
                date=date,
                target_time=time,
                limit=3,
            )
            return {"status": "slot_unavailable", "slot_id": slot_id, "alternatives": alternatives}

        await self.upsert_customer(CustomerRecord(phone=clean_phone, name=name.strip()))
        return {"status": "ok", "idempotent_replay": False, "appointment": appt.to_dict()}

    async def reschedule_appointment_atomic(
        self,
        *,
        booking_id: str,
        new_date: str,
        new_time: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        existing = self._clean(
            await self._appointments.find_one({"idempotency_key": idempotency_key})
        )
        if existing is not None:
            return {"status": "ok", "idempotent_replay": True, "appointment": existing}

        appt = self._clean(await self._appointments.find_one({"booking_id": booking_id.upper()}))
        if appt is None or appt["status"] == "cancelled":
            return {"status": "not_found", "booking_id": booking_id}

        service_id = appt["service_id"]
        old_slot_id = appt["slot_id"]
        new_slot_id = make_slot_id(service_id, new_date, new_time)
        if new_slot_id == old_slot_id:
            return {"status": "ok", "idempotent_replay": True, "appointment": appt}

        locked = await self._slots.find_one_and_update(
            {"slot_id": new_slot_id, "status": "available"},
            {"$set": {"status": "booked"}},
        )
        if locked is None:
            alternatives = await self.find_nearest_slots(
                service_id=service_id,
                date=new_date,
                target_time=new_time,
                limit=3,
            )
            return {
                "status": "slot_unavailable",
                "slot_id": new_slot_id,
                "alternatives": alternatives,
            }

        now = utc_now_iso()
        await self._appointments.update_one(
            {"booking_id": appt["booking_id"]},
            {
                "$set": {
                    "slot_id": new_slot_id,
                    "date": new_date,
                    "time": new_time,
                    "status": "rescheduled",
                    "idempotency_key": idempotency_key,
                    "updated_at": now,
                }
            },
        )
        await self._slots.update_one({"slot_id": old_slot_id}, {"$set": {"status": "available"}})
        updated = self._clean(await self._appointments.find_one({"booking_id": appt["booking_id"]}))
        return {
            "status": "ok",
            "idempotent_replay": False,
            "previous_slot_id": old_slot_id,
            "appointment": updated,
        }

    async def cancel_appointment_atomic(self, *, booking_id: str) -> dict[str, Any]:
        appt = self._clean(await self._appointments.find_one({"booking_id": booking_id.upper()}))
        if appt is None:
            return {"status": "not_found", "booking_id": booking_id}
        if appt["status"] == "cancelled":
            return {"status": "ok", "already_cancelled": True, "appointment": appt}

        await self._appointments.update_one(
            {"booking_id": appt["booking_id"]},
            {"$set": {"status": "cancelled", "updated_at": utc_now_iso()}},
        )
        await self._slots.update_one(
            {"slot_id": appt["slot_id"]},
            {"$set": {"status": "available"}},
        )
        updated = self._clean(await self._appointments.find_one({"booking_id": appt["booking_id"]}))
        return {"status": "ok", "already_cancelled": False, "appointment": updated}

    async def get_appointment_by_booking_id(self, booking_id: str) -> dict[str, Any] | None:
        return self._clean(await self._appointments.find_one({"booking_id": booking_id.upper()}))

    async def find_appointments_by_customer(
        self, *, name: str | None = None, phone: str | None = None
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {"status": {"$in": list(ACTIVE_APPOINTMENT_STATUSES)}}
        if phone:
            query["phone"] = _norm_phone(phone)
        cursor = self._appointments.find(query, {"_id": 0}).sort(
            [("date", ASCENDING), ("time", ASCENDING)]
        )
        rows = [doc async for doc in cursor]
        if name:
            target = _norm_name(name)
            rows = [r for r in rows if _norm_name(r["name"]) == target]
        return rows

    async def verify_customer_identity(
        self,
        *,
        name: str | None = None,
        phone: str | None = None,
        booking_id: str | None = None,
    ) -> dict[str, Any]:
        if booking_id:
            appt = await self.get_appointment_by_booking_id(booking_id)
            if appt is None:
                return {"verified": False, "reason": "booking_not_found"}
            if name and _norm_name(name) != _norm_name(appt["name"]):
                return {"verified": False, "reason": "identity_mismatch"}
            if phone and _norm_phone(phone) != appt["phone"]:
                return {"verified": False, "reason": "identity_mismatch"}
            return {
                "verified": True,
                "name": appt["name"],
                "phone": appt["phone"],
                "appointments": [appt],
            }

        if name and phone:
            clean_phone = _norm_phone(phone)
            clean_name = _norm_name(name)
            appts = await self.find_appointments_by_customer(name=name, phone=phone)
            if appts:
                return {
                    "verified": True,
                    "name": appts[0]["name"],
                    "phone": clean_phone,
                    "appointments": appts,
                }
            customer = self._clean(await self._customers.find_one({"phone": clean_phone}))
            if customer and _norm_name(customer["name"]) == clean_name:
                return {
                    "verified": True,
                    "name": customer["name"],
                    "phone": clean_phone,
                    "appointments": [],
                }
            return {"verified": False, "reason": "identity_mismatch"}

        return {"verified": False, "reason": "insufficient_credentials"}

    async def list_appointments(
        self, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {}
        if status is not None:
            query["status"] = status
        cursor = self._appointments.find(query, {"_id": 0}).sort("updated_at", -1).limit(limit)
        return [doc async for doc in cursor]

    async def save_handoff_ticket(self, ticket: HandoffTicketRecord) -> dict[str, Any]:
        doc = ticket.to_dict()
        await self._handoffs.insert_one(dict(doc))
        return doc

    async def save_call_record(self, call_trace: CallTraceRecord) -> dict[str, Any]:
        doc = call_trace.to_dict()
        await self._calls.update_one(
            {"call_id": call_trace.call_id},
            {"$set": doc},
            upsert=True,
        )
        return doc

    async def list_calls(self, *, limit: int = 50) -> list[dict[str, Any]]:
        cursor = self._calls.find({}, {"_id": 0}).sort("updated_at", -1).limit(limit)
        return [doc async for doc in cursor]

    async def get_call(self, call_id: str) -> dict[str, Any] | None:
        return self._clean(await self._calls.find_one({"call_id": call_id}))


async def create_booking_store(
    settings: Settings, *, allow_memory_fallback: bool = True
) -> BookingStore:
    """Connect to MongoDB Atlas when reachable, or fall back to InMemoryBookingStore in dev/CI."""
    url = settings.database_url.strip()
    if not url or url.startswith("memory://") or "<username>" in url:
        logger.info("Using InMemoryBookingStore (DATABASE_URL not configured for MongoDB)")
        return InMemoryBookingStore()

    client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(
        url,
        serverSelectionTimeoutMS=1500,
        connectTimeoutMS=1500,
    )
    try:
        await client.admin.command("ping")
        store = MongoBookingStore(client, settings.mongodb_db_name)
        await store.ensure_indexes()
        logger.info("Connected to MongoDB store (db=%s)", settings.mongodb_db_name)
        return store
    except PyMongoError as exc:
        await client.close()
        if not allow_memory_fallback:
            raise
        logger.warning(
            "MongoDB unreachable (%s); falling back to InMemoryBookingStore",
            exc,
        )
        return InMemoryBookingStore()
