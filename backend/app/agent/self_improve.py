"""Human-gated Self-Improving Voice Agent loop (Phase 8 Innovation Track)."""

from __future__ import annotations

import json
import re
import tempfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.agent.dialog_engine import BookingDialogEngine
from app.db.seed import seed_booking_store
from app.db.store import InMemoryBookingStore
from app.tools.booking import BookingToolset
from app.tools.faq import DEFAULT_FAQ_FILE, FAQKnowledgeBase
from app.tools.handoff import HandoffManager
from app.tools.mcp_server import MCPToolClient, build_mcp_server
from app.tools.sandbox import MockSandboxSuite

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROPOSALS_DIR = PROJECT_ROOT / "data" / "proposals"

STOPWORDS = {
    "a",
    "an",
    "accept",
    "and",
    "appointment",
    "are",
    "available",
    "book",
    "can",
    "checkup",
    "checkups",
    "cleaning",
    "dental",
    "dentist",
    "do",
    "does",
    "for",
    "have",
    "how",
    "i",
    "in",
    "is",
    "me",
    "my",
    "of",
    "offer",
    "on",
    "or",
    "please",
    "provide",
    "tell",
    "the",
    "there",
    "to",
    "what",
    "when",
    "where",
    "with",
    "you",
    "your",
}


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _extract_keywords(query: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9-]+", query.lower())
    keywords: list[str] = []
    for tok in tokens:
        if len(tok) >= 3 and tok not in STOPWORDS and tok not in keywords:
            keywords.append(tok)
    return keywords[:6]


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:32] or "custom-topic"


def analyze_call_records(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Scan call traces for failures, timeouts, out-of-KB gaps, and escalations."""
    themes: dict[str, dict[str, Any]] = {}
    failed_or_escalated = 0

    def _add_theme(
        theme_id: str,
        category: str,
        query: str,
        call_id: str,
        recommendation: str,
    ) -> None:
        if theme_id not in themes:
            themes[theme_id] = {
                "theme_id": theme_id,
                "category": category,
                "count": 0,
                "sample_queries": [],
                "affected_call_ids": [],
                "recommended_action": recommendation,
            }
        entry = themes[theme_id]
        entry["count"] += 1
        if query and query not in entry["sample_queries"]:
            entry["sample_queries"].append(query)
        if call_id and call_id not in entry["affected_call_ids"]:
            entry["affected_call_ids"].append(call_id)

    for call in calls:
        call_id = str(call.get("call_id", "unknown"))
        transcript = call.get("transcript", []) or []
        tool_calls = call.get("tool_calls", []) or []
        escalated = bool(call.get("escalated", False))
        resolved = bool(call.get("resolved", False))

        had_gap = escalated or not resolved
        out_of_kb_queries: list[str] = []
        timeout_tools: list[str] = []

        for tc in tool_calls:
            tool_name = str(tc.get("tool", ""))
            result = tc.get("result", {}) or {}
            status = str(tc.get("status") or result.get("status") or "")
            if tool_name == "faq_lookup" and result.get("found") is False:
                q = str((tc.get("arguments") or {}).get("query", "")).strip()
                if q:
                    out_of_kb_queries.append(q)
                    had_gap = True
            if status == "timeout":
                timeout_tools.append(tool_name)
                had_gap = True

        # Also detect unresolved "I don't know" replies even if tool log omitted it
        if not out_of_kb_queries:
            for idx, msg in enumerate(transcript):
                if (
                    msg.get("role") == "assistant"
                    and "don't know" in str(msg.get("content", "")).lower()
                    and idx > 0
                ):
                    prev_user = str(transcript[idx - 1].get("content", "")).strip()
                    if prev_user:
                        out_of_kb_queries.append(prev_user)
                        had_gap = True

        if not had_gap:
            continue
        failed_or_escalated += 1

        for q in out_of_kb_queries:
            kws = _extract_keywords(q)
            topic_key = kws[0] if kws else _slugify(q)
            _add_theme(
                f"kb-gap-{topic_key}",
                "missing_kb_topic",
                q,
                call_id,
                f"Add approved clinic FAQ entry covering: {', '.join(kws[:4])}",
            )

        for tool_name in timeout_tools:
            _add_theme(
                f"timeout-{tool_name}",
                "api_timeout_escalation",
                tool_name,
                call_id,
                f"Review upstream latency/timeout budget for '{tool_name}' MCP tool.",
            )

        if escalated and not out_of_kb_queries and not timeout_tools:
            summary = call.get("handoff_summary") or {}
            reason = str(summary.get("reason", "caller_requested_human"))
            last_user = next(
                (
                    str(m.get("content", ""))
                    for m in reversed(transcript)
                    if m.get("role") == "user"
                ),
                "",
            )
            _add_theme(
                f"escalation-{_slugify(reason)}",
                "human_escalation",
                last_user,
                call_id,
                f"Inspect escalated transcripts for reason '{reason}'.",
            )

    grouped = sorted(themes.values(), key=lambda t: t["count"], reverse=True)
    return {
        "total_calls_analyzed": len(calls),
        "failed_or_escalated_calls": failed_or_escalated,
        "themes": grouped,
    }


def _synthesize_kb_and_regression(
    analysis: dict[str, Any],
    existing_faq: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    existing_ids = {item.get("id") for item in existing_faq}
    proposed_entries: list[dict[str, Any]] = []
    regression_tests: list[dict[str, Any]] = []
    prompt_notes: list[str] = []

    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for theme in analysis.get("themes", []):
        by_category[theme["category"]].append(theme)

    for theme in by_category.get("missing_kb_topic", []):
        queries = theme.get("sample_queries", [])
        if not queries:
            continue
        rep_query = queries[0]
        keywords = _extract_keywords(rep_query)
        if not keywords:
            continue
        faq_id = f"faq-auto-{_slugify('-'.join(keywords[:3]))}"
        if faq_id in existing_ids:
            continue
        existing_ids.add(faq_id)

        topic_label = " ".join(keywords[:4])
        answer = (
            f"Regarding {topic_label}, please note our clinic handles standard requests at "
            "the desk and our receptionist can confirm specific eligibility during booking."
        )
        proposed_entries.append(
            {
                "id": faq_id,
                "category": "auto_proposed",
                "question": rep_query,
                "keywords": keywords,
                "answer": answer,
            }
        )
        test_name = f"test_regression_{_slugify('_'.join(keywords[:3])).replace('-', '_')}"
        regression_tests.append(
            {
                "name": test_name,
                "user_query": rep_query,
                "expected_tool": "faq_lookup",
                "expected_answer_substring": topic_label,
                "pytest_snippet": (
                    f"def {test_name}(tmp_path):\n"
                    f"    # Verify {faq_id} answers '{rep_query}' via faq_lookup\n"
                    f"    assert faq_kb.lookup({rep_query!r})['found'] is True\n"
                ),
            }
        )

    for theme in by_category.get("api_timeout_escalation", []):
        prompt_notes.append(
            f"Keep retry-once + honest-timeout fallback enabled for '{theme['theme_id']}'."
        )

    if by_category.get("human_escalation"):
        prompt_notes.append(
            "Preserve concise call summary handoff context for escalated caller intents."
        )

    return proposed_entries, regression_tests, prompt_notes


async def _validate_draft_isolated(
    *,
    proposed_entries: list[dict[str, Any]],
    regression_tests: list[dict[str, Any]],
    faq_path: Path,
) -> dict[str, Any]:
    """Validate candidate KB against all 10 scenarios + new regression tests in a temp dir."""
    from tests.scenarios.runner import EVAL_REF_DATE, run_all_scenarios, run_turn

    base_faq: list[dict[str, Any]] = []
    if faq_path.exists():
        base_faq = json.loads(faq_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as tmpdir:
        draft_faq_path = Path(tmpdir) / "faq.json"
        merged = [*base_faq, *proposed_entries]
        draft_faq_path.write_text(json.dumps(merged, indent=2), encoding="utf-8")

        scenario_report = await run_all_scenarios(faq_path=draft_faq_path)

        # Verify each generated regression test against an isolated DialogEngine with draft FAQ
        reg_passed = 0
        reg_details: list[dict[str, Any]] = []
        for reg in regression_tests:
            store = InMemoryBookingStore()
            await seed_booking_store(store, start_date=EVAL_REF_DATE)
            tools = BookingToolset(store, MockSandboxSuite(), reference_date=EVAL_REF_DATE)
            kb = FAQKnowledgeBase(draft_faq_path)
            mcp = build_mcp_server(tools, kb, HandoffManager(store))
            engine = BookingDialogEngine(
                store=store,
                mcp_client=MCPToolClient(mcp),
                booking_tools=tools,
                reference_date=EVAL_REF_DATE,
            )
            out = await run_turn(engine, f"reg-{reg['name']}", reg["user_query"], [])
            ok = (
                reg["expected_tool"] in out["tools"]
                and reg["expected_answer_substring"].lower() in out["reply"].lower()
                and "don't know" not in out["reply"].lower()
            )
            if ok:
                reg_passed += 1
            reg_details.append({"name": reg["name"], "passed": ok, "reply": out["reply"]})

    all_scenarios_ok = (
        scenario_report["passed_scenarios"] == scenario_report["total_scenarios"]
        and scenario_report["false_confirmations"] == 0
    )
    all_reg_ok = reg_passed == len(regression_tests)
    return {
        "passed": all_scenarios_ok and all_reg_ok,
        "existing_scenarios_passed": scenario_report["passed_scenarios"],
        "existing_scenarios_total": scenario_report["total_scenarios"],
        "false_confirmations": scenario_report["false_confirmations"],
        "regression_tests_passed": reg_passed,
        "regression_tests_total": len(regression_tests),
        "regression_details": reg_details,
    }


async def draft_proposal(
    calls: list[dict[str, Any]],
    *,
    faq_path: Path = DEFAULT_FAQ_FILE,
    proposals_dir: Path = DEFAULT_PROPOSALS_DIR,
) -> dict[str, Any]:
    """Analyze failures, run isolated dry-run validation, and save a human-gated proposal."""
    existing_faq: list[dict[str, Any]] = []
    if faq_path.exists():
        existing_faq = json.loads(faq_path.read_text(encoding="utf-8"))

    analysis = analyze_call_records(calls)
    proposed_entries, regression_tests, prompt_notes = _synthesize_kb_and_regression(
        analysis, existing_faq
    )
    validation = await _validate_draft_isolated(
        proposed_entries=proposed_entries,
        regression_tests=regression_tests,
        faq_path=faq_path,
    )

    stamp = _utc_stamp()
    proposal_id = f"proposal_{stamp}"
    proposals_dir.mkdir(parents=True, exist_ok=True)
    proposal_path = proposals_dir / f"{proposal_id}.json"

    proposal: dict[str, Any] = {
        "proposal_id": proposal_id,
        "status": "pending_approval",
        "created_at": datetime.now(UTC).isoformat(),
        "requires_operator_approval": True,
        "analysis": analysis,
        "proposed_faq_entries": proposed_entries,
        "proposed_prompt_notes": prompt_notes,
        "regression_tests": regression_tests,
        "validation": validation,
        "rollback_file": None,
        "proposal_file": str(proposal_path),
    }
    proposal_path.write_text(json.dumps(proposal, indent=2), encoding="utf-8")
    return proposal


def approve_proposal(
    proposal_path: Path,
    *,
    faq_path: Path = DEFAULT_FAQ_FILE,
    proposals_dir: Path | None = None,
) -> dict[str, Any]:
    """Save rollback snapshot and apply validated KB updates only on explicit approval."""
    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    if proposal.get("status") == "approved":
        raise ValueError(f"Proposal {proposal.get('proposal_id')} is already approved.")
    if not proposal.get("validation", {}).get("passed", False):
        raise ValueError("Cannot approve proposal because isolated dry-run validation failed.")

    target_dir = proposals_dir or proposal_path.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    current_faq: list[dict[str, Any]] = []
    if faq_path.exists():
        current_faq = json.loads(faq_path.read_text(encoding="utf-8"))

    stamp = _utc_stamp()
    rollback_path = target_dir / f"rollback_{stamp}.json"
    rollback_snapshot = {
        "rollback_id": f"rollback_{stamp}",
        "created_at": datetime.now(UTC).isoformat(),
        "proposal_id": proposal.get("proposal_id"),
        "faq_path": str(faq_path),
        "faq_entries": current_faq,
    }
    rollback_path.write_text(json.dumps(rollback_snapshot, indent=2), encoding="utf-8")

    existing_ids = {item.get("id") for item in current_faq}
    updated_faq = list(current_faq)
    applied_count = 0
    for entry in proposal.get("proposed_faq_entries", []):
        if entry.get("id") not in existing_ids:
            updated_faq.append(entry)
            existing_ids.add(entry.get("id"))
            applied_count += 1

    faq_path.write_text(json.dumps(updated_faq, indent=2) + "\n", encoding="utf-8")

    proposal["status"] = "approved"
    proposal["approved_at"] = datetime.now(UTC).isoformat()
    proposal["rollback_file"] = str(rollback_path)
    proposal["applied_entries"] = applied_count
    proposal_path.write_text(json.dumps(proposal, indent=2), encoding="utf-8")
    return proposal


def rollback_from_snapshot(
    rollback_path: Path,
    *,
    faq_path: Path = DEFAULT_FAQ_FILE,
) -> dict[str, Any]:
    """Restore prior FAQ knowledge base state cleanly from a rollback snapshot."""
    snapshot = json.loads(rollback_path.read_text(encoding="utf-8"))
    restored_entries = snapshot.get("faq_entries", [])
    faq_path.write_text(json.dumps(restored_entries, indent=2) + "\n", encoding="utf-8")
    return {
        "status": "rolled_back",
        "rollback_id": snapshot.get("rollback_id"),
        "restored_count": len(restored_entries),
        "faq_path": str(faq_path),
    }


def list_proposals(proposals_dir: Path = DEFAULT_PROPOSALS_DIR) -> list[dict[str, Any]]:
    """Return saved improvement proposals ordered newest first."""
    if not proposals_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for file in sorted(proposals_dir.glob("proposal_*.json"), reverse=True):
        items.append(json.loads(file.read_text(encoding="utf-8")))
    return items
