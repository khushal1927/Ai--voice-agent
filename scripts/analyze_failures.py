"""CLI for the human-gated Self-Improving Voice Agent loop (Phase 8)."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
for path in (BACKEND, ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.agent.self_improve import (  # noqa: E402
    DEFAULT_PROPOSALS_DIR,
    approve_proposal,
    draft_proposal,
    rollback_from_snapshot,
)
from app.core.config import get_settings  # noqa: E402
from app.db.store import create_booking_store  # noqa: E402
from app.tools.faq import DEFAULT_FAQ_FILE  # noqa: E402

DEFAULT_SAMPLE_INPUT = ROOT / "data" / "sample_failed_calls.json"


async def _load_calls(input_path: Path | None) -> list[dict[str, Any]]:
    if input_path is not None:
        data = json.loads(input_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []

    store = await create_booking_store(get_settings(), allow_memory_fallback=True)
    calls = await store.list_calls(limit=100)
    if calls:
        return calls
    if DEFAULT_SAMPLE_INPUT.exists():
        data = json.loads(DEFAULT_SAMPLE_INPUT.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    return []


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze failed/escalated calls and manage human-gated KB proposals."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional JSON file containing recorded call traces.",
    )
    parser.add_argument(
        "--approve",
        type=Path,
        default=None,
        help="Explicitly approve and apply a validated proposal JSON file.",
    )
    parser.add_argument(
        "--rollback",
        type=Path,
        default=None,
        help="Rollback data/faq.json from a rollback snapshot JSON file.",
    )
    parser.add_argument(
        "--faq-path",
        type=Path,
        default=DEFAULT_FAQ_FILE,
        help="Target FAQ JSON path (default: data/faq.json).",
    )
    parser.add_argument(
        "--proposals-dir",
        type=Path,
        default=DEFAULT_PROPOSALS_DIR,
        help="Directory for proposal and rollback artifacts.",
    )
    parser.add_argument("--json", action="store_true", help="Output JSON.")
    args = parser.parse_args()

    if args.rollback is not None:
        result = rollback_from_snapshot(args.rollback, faq_path=args.faq_path)
        print(json.dumps(result, indent=2))
        return 0

    if args.approve is not None:
        approved = approve_proposal(
            args.approve,
            faq_path=args.faq_path,
            proposals_dir=args.proposals_dir,
        )
        print(
            json.dumps(
                {
                    "status": approved["status"],
                    "proposal_id": approved["proposal_id"],
                    "applied_entries": approved["applied_entries"],
                    "rollback_file": approved["rollback_file"],
                },
                indent=2,
            )
        )
        return 0

    calls = asyncio.run(_load_calls(args.input))
    proposal = asyncio.run(
        draft_proposal(
            calls,
            faq_path=args.faq_path,
            proposals_dir=args.proposals_dir,
        )
    )
    if args.json:
        print(json.dumps(proposal, indent=2))
    else:
        val = proposal["validation"]
        print(f"Proposal ID : {proposal['proposal_id']} (status={proposal['status']})")
        print(f"Saved To    : {proposal['proposal_file']}")
        print(
            f"Analyzed    : {proposal['analysis']['total_calls_analyzed']} calls "
            f"({proposal['analysis']['failed_or_escalated_calls']} failed/escalated)"
        )
        print(f"Themes      : {len(proposal['analysis']['themes'])}")
        for th in proposal["analysis"]["themes"]:
            print(f"  - [{th['category']}] {th['theme_id']} (count={th['count']})")
        print(
            f"Validation  : passed={val['passed']} "
            f"(10-scenarios={val['existing_scenarios_passed']}/{val['existing_scenarios_total']}, "
            f"regression={val['regression_tests_passed']}/{val['regression_tests_total']})"
        )
        print("Next Step   : Review proposal and run with --approve <proposal_file> to apply.")
    return 0 if proposal["validation"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
