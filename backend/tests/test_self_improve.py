"""Phase 8 tests for human-gated self-improvement, dry-run validation, and rollback."""

import asyncio
import json
from pathlib import Path

from app.agent.self_improve import (
    analyze_call_records,
    approve_proposal,
    draft_proposal,
    rollback_from_snapshot,
)
from app.tools.faq import DEFAULT_FAQ_FILE, FAQKnowledgeBase

SAMPLE_FAILED_CALLS = Path(__file__).resolve().parents[2] / "data" / "sample_failed_calls.json"


def test_analyze_failures_groups_recurring_themes() -> None:
    calls = json.loads(SAMPLE_FAILED_CALLS.read_text(encoding="utf-8"))
    analysis = analyze_call_records(calls)

    assert analysis["total_calls_analyzed"] == 3
    assert analysis["failed_or_escalated_calls"] == 3
    categories = {t["category"] for t in analysis["themes"]}
    assert "missing_kb_topic" in categories
    assert "api_timeout_escalation" in categories


def test_human_gated_proposal_dry_run_approve_and_rollback(tmp_path: Path) -> None:
    calls = json.loads(SAMPLE_FAILED_CALLS.read_text(encoding="utf-8"))
    temp_faq = tmp_path / "faq.json"
    original_text = DEFAULT_FAQ_FILE.read_text(encoding="utf-8")
    temp_faq.write_text(original_text, encoding="utf-8")
    proposals_dir = tmp_path / "proposals"

    # 1. Draft proposal in isolated dry-run -> must NOT modify temp_faq yet
    proposal = asyncio.run(draft_proposal(calls, faq_path=temp_faq, proposals_dir=proposals_dir))
    assert proposal["status"] == "pending_approval"
    assert proposal["requires_operator_approval"] is True
    assert proposal["validation"]["passed"] is True
    assert proposal["validation"]["existing_scenarios_passed"] == 10
    assert proposal["validation"]["regression_tests_passed"] >= 1
    assert temp_faq.read_text(encoding="utf-8") == original_text

    # Before approval, pediatric query is still unknown
    kb_before = FAQKnowledgeBase(temp_faq)
    assert kb_before.lookup("Do you offer pediatric kids dental checkups?")["found"] is False

    # 2. Explicit approval -> creates rollback snapshot & updates FAQ
    proposal_file = Path(proposal["proposal_file"])
    approved = approve_proposal(proposal_file, faq_path=temp_faq, proposals_dir=proposals_dir)
    assert approved["status"] == "approved"
    assert approved["applied_entries"] >= 1
    rollback_file = Path(approved["rollback_file"])
    assert rollback_file.exists()

    kb_after = FAQKnowledgeBase(temp_faq)
    assert kb_after.lookup("Do you offer pediatric kids dental checkups?")["found"] is True

    # 3. Rollback -> restores exact prior FAQ state
    rollback_res = rollback_from_snapshot(rollback_file, faq_path=temp_faq)
    assert rollback_res["status"] == "rolled_back"
    assert json.loads(temp_faq.read_text(encoding="utf-8")) == json.loads(original_text)


def test_proposals_and_past_calls_ui_routes() -> None:
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    client = TestClient(create_app(Settings(_env_file=None)))
    html = client.get("/")
    assert html.status_code == 200
    assert "Past Calls" in html.text

    proposals = client.get("/api/proposals")
    assert proposals.status_code == 200
    assert isinstance(proposals.json(), list)
