"""REST endpoints for inspecting and approving Phase 8 self-improvement proposals."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.agent.self_improve import (
    DEFAULT_PROPOSALS_DIR,
    approve_proposal,
    draft_proposal,
    list_proposals,
    rollback_from_snapshot,
)
from app.db.store import BookingStore

router = APIRouter(prefix="/api/proposals", tags=["self-improve"])


@router.get("")
def get_proposals() -> list[dict[str, Any]]:
    """List human-gated self-improvement proposals."""
    return list_proposals()


@router.post("/analyze")
async def analyze_and_propose(request: Request) -> dict[str, Any]:
    """Analyze stored calls and draft a validated proposal without modifying live config."""
    store: BookingStore = request.app.state.booking_store
    calls = await store.list_calls(limit=100)
    return await draft_proposal(calls)


@router.post("/{proposal_id}/approve")
def approve_proposal_route(request: Request, proposal_id: str) -> dict[str, Any]:
    """Explicitly approve a validated proposal and reload FAQ knowledge base."""
    path = DEFAULT_PROPOSALS_DIR / f"{proposal_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Proposal '{proposal_id}' not found")
    try:
        result = approve_proposal(path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    faq_kb = getattr(request.app.state, "faq_kb", None)
    if faq_kb is not None:
        faq_kb.reload()
    return result


@router.post("/rollback/{rollback_id}")
def rollback_proposal_route(request: Request, rollback_id: str) -> dict[str, Any]:
    """Restore FAQ knowledge base from a saved rollback snapshot."""
    path = Path(DEFAULT_PROPOSALS_DIR) / f"{rollback_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Rollback snapshot '{rollback_id}' not found")
    result = rollback_from_snapshot(path)
    faq_kb = getattr(request.app.state, "faq_kb", None)
    if faq_kb is not None:
        faq_kb.reload()
    return result
