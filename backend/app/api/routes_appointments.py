"""REST endpoints for live appointments, services, and slot availability (Phase 5)."""

from typing import Any

from fastapi import APIRouter, Query, Request

from app.db.store import BookingStore

router = APIRouter(prefix="/api", tags=["appointments"])


def _get_store(request: Request) -> BookingStore:
    return request.app.state.booking_store


@router.get("/appointments")
async def list_appointments(
    request: Request,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    """Return confirmed, rescheduled, and cancelled appointments for the dashboard."""
    store = _get_store(request)
    return await store.list_appointments(status=status, limit=limit)


@router.get("/services")
async def list_services(request: Request) -> list[dict[str, Any]]:
    """Return clinic services configured in the booking store."""
    store = _get_store(request)
    return await store.list_services()
