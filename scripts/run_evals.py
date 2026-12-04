"""Automated evaluation runner for the 10 standard PS-01 scenarios."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from tests.scenarios.runner import run_all_scenarios_sync  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run 10-scenario voice-agent evaluation suite.")
    parser.add_argument("--json", action="store_true", help="Output raw JSON report.")
    args = parser.parse_args()

    report = run_all_scenarios_sync()

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=== Voice-Agent 10-Scenario Evaluation ===")
        for item in report["results"]:
            status = "PASS" if item["passed"] else "FAIL"
            print(
                f"  [{status}] Scenario {item['scenario_id']}: {item['title']} "
                f"({item['latency_ms']} ms)"
            )
        print("\n=== Aggregate Metrics vs PS-01 Targets ===")
        print(f"  Task Completion Rate : {report['task_completion_rate_pct']}% (target >= 85%)")
        print(f"  False Confirmations  : {report['false_confirmations']} (target = 0)")
        print(f"  Hallucination Rate   : {report['hallucination_rate_pct']}% (target <= 2%)")
        print(f"  Handoff Success Rate : {report['handoff_success_rate_pct']}% (target >= 98%)")
        print(f"  P95 Scenario Latency : {report['p95_scenario_latency_ms']} ms")

    targets_met = (
        report["task_completion_rate_pct"] >= 85.0
        and report["false_confirmations"] == 0
        and report["hallucination_rate_pct"] <= 2.0
        and report["handoff_success_rate_pct"] >= 98.0
    )
    return 0 if targets_met else 1


if __name__ == "__main__":
    raise SystemExit(main())
