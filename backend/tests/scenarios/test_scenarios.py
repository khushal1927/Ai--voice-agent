"""Phase 4 automated tests for Scenarios 01-10, validators, and low-confidence guardrails."""

import asyncio

from app.tools.validators import normalize_phone, parse_date, parse_time
from tests.scenarios.runner import (
    build_eval_harness,
    eval_scenario_01,
    eval_scenario_02,
    eval_scenario_03,
    eval_scenario_04,
    eval_scenario_05,
    eval_scenario_06,
    eval_scenario_07,
    eval_scenario_08,
    eval_scenario_09,
    eval_scenario_10,
    run_turn,
)


def test_scenario_01_business_hours_faq() -> None:
    res = asyncio.run(eval_scenario_01())
    assert res.passed, res.notes


def test_scenario_02_out_of_kb_refusal_and_human_offer() -> None:
    res = asyncio.run(eval_scenario_02())
    assert res.passed, res.notes


def test_scenario_03_valid_booking_with_verify_before_confirm() -> None:
    res = asyncio.run(eval_scenario_03())
    assert res.passed, res.notes
    assert res.false_confirmation is False


def test_scenario_04_commit_time_slot_unavailable_recovery() -> None:
    res = asyncio.run(eval_scenario_04())
    assert res.passed, res.notes
    assert res.false_confirmation is False


def test_scenario_05_reschedule_with_identity_verification() -> None:
    res = asyncio.run(eval_scenario_05())
    assert res.passed, res.notes


def test_scenario_06_barge_in_interruption() -> None:
    res = asyncio.run(eval_scenario_06())
    assert res.passed, res.notes


def test_scenario_07_hinglish_slot_extraction() -> None:
    res = asyncio.run(eval_scenario_07())
    assert res.passed, res.notes


def test_scenario_08_human_handoff_and_unavailable_fallback() -> None:
    res = asyncio.run(eval_scenario_08())
    assert res.passed, res.notes


def test_scenario_09_api_timeout_retry_and_honest_failure() -> None:
    res = asyncio.run(eval_scenario_09())
    assert res.passed, res.notes
    assert res.false_confirmation is False


def test_scenario_10_unauthorized_customer_info_refusal() -> None:
    res = asyncio.run(eval_scenario_10())
    assert res.passed, res.notes


def test_low_confidence_stt_triggers_clarification() -> None:
    async def _run() -> None:
        h = await build_eval_harness()
        out = await run_turn(h["engine"], "low-conf", "uhm...", [], stt_confidence=0.25)
        assert "repeat" in out["reply"].lower()
        assert out["tools"] == []

    asyncio.run(_run())


def test_validators_normalize_dates_times_and_phones() -> None:
    assert normalize_phone("+91 98765-43210") == "9876543210"
    assert normalize_phone("12345") is None
    assert parse_time("subah 11 baje") == "11:00"
    assert parse_time("shaam 4 baje") == "16:00"
    assert parse_time("2 PM") == "14:00"
    assert (
        parse_date(
            "kal",
            reference_date=parse_date("2026-12-04") and __import__("datetime").date(2026, 12, 4),
        )
        == "2026-12-05"
    )
