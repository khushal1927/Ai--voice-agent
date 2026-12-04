"""REST endpoints for historical call transcripts, tool traces, and handoff summaries."""

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from app.db.store import BookingStore

router = APIRouter(prefix="/api", tags=["calls"])


def _get_store(request: Request) -> BookingStore:
    return request.app.state.booking_store


@router.get("/calls")
async def list_calls(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    """Return persisted call transcripts, slot snapshots, and tool traces."""
    store = _get_store(request)
    return await store.list_calls(limit=limit)


@router.get("/calls/{call_id}")
async def get_call_detail(request: Request, call_id: str) -> dict[str, Any]:
    """Return full transcript and tool-call trace for a single call."""
    store = _get_store(request)
    call_doc = await store.get_call(call_id)
    if call_doc is None:
        raise HTTPException(status_code=404, detail=f"Call '{call_id}' not found")
    return call_doc
