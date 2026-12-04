"""Phase 6 tests for Hinglish code-mixed samples and non-blocking mock sandbox payloads."""

import asyncio
import json
from datetime import date, timedelta
from pathlib import Path

from tests.scenarios.runner import build_eval_harness, run_turn

SAMPLES_FILE = Path(__file__).resolve().parents[2] / "data" / "hinglish_samples.json"


def test_hinglish_samples_extract_expected_slots() -> None:
    samples = json.loads(SAMPLES_FILE.read_text(encoding="utf-8"))

    async def _run() -> None:
        ref = date(2026, 12, 4)
        for sample in samples:
            h = await build_eval_harness()
            out = await run_turn(h["engine"], f"h-{sample['id']}", sample["transcript"], [])
            slots = out["slot_state"] or {}
            expected_date = (ref + timedelta(days=int(sample["expected_day_offset"]))).isoformat()
            assert slots.get("service") == sample["expected_service"], sample
            assert slots.get("date") == expected_date, sample
            assert slots.get("time") == sample["expected_time"], sample

    asyncio.run(_run())


def test_hinglish_end_to_end_booking_logs_clean_sandbox_payloads() -> None:
    async def _run() -> None:
        h = await build_eval_harness()
        history: list[dict[str, str]] = []

        t1 = await run_turn(
            h["engine"],
            "hinglish-book",
            "Kal subah 11 baje dental cleaning book kar do",
            history,
        )
        assert "11:00 am" in t1["reply"].lower()

        t2 = await run_turn(
            h["engine"],
            "hinglish-book",
            "Mera naam Rohan Verma hai, phone 9812345678",
            history,
        )
        assert "confirm" in t2["reply"].lower()

        t3 = await run_turn(h["engine"], "hinglish-book", "Haan, book kar do", history)
        assert t3["resolved"] is True
        assert "confirmed" in t3["reply"].lower()

        adapters = [ev.adapter for ev in h["sandbox"].events]
        assert adapters == ["calendar", "crm", "messaging"]
        assert h["sandbox"].events[0].payload["action"] == "created"
        assert h["sandbox"].events[1].payload["phone"] == "9812345678"
        assert "Confirmed:" in h["sandbox"].events[2].payload["message"]

    asyncio.run(_run())
