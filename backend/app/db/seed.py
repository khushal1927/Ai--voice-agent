"""Deterministic seed loader for clinic services, 14-day slots, and sample bookings."""

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.db.models import ServiceRecord, SlotRecord
from app.db.store import BookingStore, make_slot_id

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SEED_FILE = PROJECT_ROOT / "data" / "seed_services.json"


def load_seed_payload(seed_path: Path = DEFAULT_SEED_FILE) -> dict[str, Any]:
    """Load clinic service/slot seed definition JSON."""
    with seed_path.open("r", encoding="utf-8") as f:
        return json.load(f)


async def seed_booking_store(
    store: BookingStore,
    *,
    seed_path: Path = DEFAULT_SEED_FILE,
    start_date: date | None = None,
) -> dict[str, int]:
    """Populate services, 14 days of bookable slots, and sample appointments idempotently."""
    payload = load_seed_payload(seed_path)
    base_date = start_date or date.today()
    open_days = set(payload.get("open_days", [0, 1, 2, 3, 4, 5]))
    slot_times: list[str] = payload.get("slot_times", [])
    days_ahead = int(payload.get("days_ahead", 14))
    services_data: list[dict[str, Any]] = payload.get("services", [])

    await store.ensure_indexes()

    service_names: dict[str, str] = {}
    for svc in services_data:
        record = ServiceRecord(
            service_id=svc["service_id"],
            name=svc["name"],
            duration_minutes=int(svc["duration_minutes"]),
            price_inr=int(svc["price_inr"]),
            aliases=list(svc.get("aliases", [])),
        )
        await store.upsert_service(record)
        service_names[record.service_id] = record.name

    slots_batch: list[SlotRecord] = []
    for offset in range(days_ahead):
        target_day = base_date + timedelta(days=offset)
        if target_day.weekday() not in open_days:
            continue
        day_iso = target_day.isoformat()
        for svc in services_data:
            svc_id = svc["service_id"]
            for slot_time in slot_times:
                slots_batch.append(
                    SlotRecord(
                        slot_id=make_slot_id(svc_id, day_iso, slot_time),
                        service_id=svc_id,
                        date=day_iso,
                        time=slot_time,
                        status="available",
                    )
                )
    await store.upsert_slots_bulk(slots_batch)
    slot_count = len(slots_batch)

    sample_count = 0
    for sample in payload.get("sample_appointments", []):
        target_day = base_date + timedelta(days=int(sample.get("day_offset", 1)))
        while target_day.weekday() not in open_days:
            target_day += timedelta(days=1)
        svc_id = sample["service_id"]
        result = await store.book_slot_atomic(
            service_id=svc_id,
            service_name=service_names.get(svc_id, svc_id),
            date=target_day.isoformat(),
            time=sample["time"],
            name=sample["name"],
            phone=sample["phone"],
            idempotency_key=sample["idempotency_key"],
            booking_id=sample["booking_id"],
        )
        if result["status"] == "ok":
            sample_count += 1

    logger.info(
        "Seeded booking store (services=%d, slots=%d, sample_appointments=%d)",
        len(services_data),
        slot_count,
        sample_count,
    )
    return {
        "services": len(services_data),
        "slots": slot_count,
        "sample_appointments": sample_count,
    }
