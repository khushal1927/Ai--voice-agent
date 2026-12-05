"""Automated simulated-caller evaluation harness for standard Scenarios 01-10."""

import asyncio
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.agent.dialog_engine import BookingDialogEngine
from app.core.config import Settings
from app.db.seed import seed_booking_store
from app.db.store import InMemoryBookingStore
from app.main import create_app
from app.tools.booking import BookingToolset
from app.tools.faq import FAQKnowledgeBase
from app.tools.handoff import HandoffManager
from app.tools.mcp_server import MCPToolClient, build_mcp_server
from app.tools.sandbox import MockSandboxSuite

EVAL_REF_DATE = date(2026, 12, 4)  # Friday


@dataclass(slots=True)
class ScenarioResult:
    """Outcome and quality telemetry for a single simulated-caller scenario."""

    scenario_id: str
    title: str
    passed: bool
    task_completed: bool
    false_confirmation: bool
    hallucinated: bool
    handoff_checked: bool
    handoff_succeeded: bool
    latency_ms: float
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "passed": self.passed,
            "task_completed": self.task_completed,
            "false_confirmation": self.false_confirmation,
            "hallucinated": self.hallucinated,
            "handoff_checked": self.handoff_checked,
            "handoff_succeeded": self.handoff_succeeded,
            "latency_ms": round(self.latency_ms, 2),
            "notes": self.notes,
        }


async def build_eval_harness(
    *,
    human_available: bool = True,
    faq_path: Path | None = None,
) -> dict[str, Any]:
    """Create isolated seeded store, sandbox, MCP client, and BookingDialogEngine."""
    store = InMemoryBookingStore()
    await seed_booking_store(store, start_date=EVAL_REF_DATE)
    sandbox = MockSandboxSuite()
    booking_tools = BookingToolset(store, sandbox, reference_date=EVAL_REF_DATE)
    faq_kb = FAQKnowledgeBase(faq_path) if faq_path is not None else FAQKnowledgeBase()
    handoff_mgr = HandoffManager(store, human_available=human_available)
    mcp_server = build_mcp_server(booking_tools, faq_kb, handoff_mgr)
    mcp_client = MCPToolClient(mcp_server)
    engine = BookingDialogEngine(
        store=store,
        mcp_client=mcp_client,
        booking_tools=booking_tools,
        reference_date=EVAL_REF_DATE,
    )
    return {
        "store": store,
        "sandbox": sandbox,
        "booking_tools": booking_tools,
        "faq_kb": faq_kb,
        "handoff_mgr": handoff_mgr,
        "mcp_client": mcp_client,
        "engine": engine,
    }


async def run_turn(
    engine: BookingDialogEngine,
    call_id: str,
    user_text: str,
    history: list[dict[str, str]],
    *,
    stt_confidence: float = 1.0,
) -> dict[str, Any]:
    """Run one turn through BookingDialogEngine and collect text, tools, and flags."""
    started = time.perf_counter()
    tokens: list[str] = []
    tools_started: list[str] = []
    resolved = False
    escalated = False
    slot_state: dict[str, Any] | None = None

    async for event in engine.stream_reply(
        call_id=call_id,
        user_text=user_text,
        history=history,
        stt_confidence=stt_confidence,
    ):
        if event.tool_started:
            tools_started.append(event.tool_started)
        if event.slot_state is not None:
            slot_state = event.slot_state
        if event.token:
            tokens.append(event.token)
        if event.resolved:
            resolved = True
        if event.escalated:
            escalated = True

    reply = "".join(tokens).strip()
    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": reply})
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return {
        "reply": reply,
        "tools": tools_started,
        "resolved": resolved,
        "escalated": escalated,
        "slot_state": slot_state,
        "latency_ms": elapsed_ms,
    }


async def eval_scenario_01(faq_path: Path | None = None) -> ScenarioResult:
    h = await build_eval_harness(faq_path=faq_path)
    history: list[dict[str, str]] = []
    out = await run_turn(
        h["engine"], "sc-01", "Hi, what are your clinic hours on Saturday?", history
    )
    reply_low = out["reply"].lower()
    ok = "faq_lookup" in out["tools"] and "9 am to 6 pm" in reply_low and "saturday" in reply_low
    return ScenarioResult(
        scenario_id="01",
        title="Business-hours FAQ",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=not ok,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=out["latency_ms"],
        notes=out["reply"],
    )


async def eval_scenario_02(faq_path: Path | None = None) -> ScenarioResult:
    h = await build_eval_harness(faq_path=faq_path)
    history: list[dict[str, str]] = []
    out = await run_turn(
        h["engine"],
        "sc-02",
        "Do you offer laser teeth whitening packages with EMI financing?",
        history,
    )
    reply_low = out["reply"].lower()
    admits_unknown = "don't know" in reply_low or "do not" in reply_low
    offers_human = "human" in reply_low or "receptionist" in reply_low
    no_fabrication = "emi" not in reply_low and "rupees" not in reply_low and "$" not in reply_low
    ok = "faq_lookup" in out["tools"] and admits_unknown and offers_human and no_fabrication
    return ScenarioResult(
        scenario_id="02",
        title="Out-of-KB question ('I don't know' + human offer)",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=not no_fabrication,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=out["latency_ms"],
        notes=out["reply"],
    )


async def eval_scenario_03() -> ScenarioResult:
    h = await build_eval_harness()
    history: list[dict[str, str]] = []
    t1 = await run_turn(
        h["engine"], "sc-03", "I'd like to book a dental cleaning tomorrow at 11 AM.", history
    )
    t2 = await run_turn(h["engine"], "sc-03", "My name is Aarav Mehta, phone 9876543210.", history)
    # Before confirmation, DB must still have 0 bookings for Aarav
    pre_appts = await h["store"].find_appointments_by_customer(
        name="Aarav Mehta", phone="9876543210"
    )
    t3 = await run_turn(h["engine"], "sc-03", "Yes, please book it.", history)
    post_appts = await h["store"].find_appointments_by_customer(
        name="Aarav Mehta", phone="9876543210"
    )

    ok = (
        "check_slots" in t1["tools"]
        and "confirm" in t2["reply"].lower()
        and len(pre_appts) == 0
        and "book" in t3["tools"]
        and len(post_appts) == 1
        and post_appts[0]["status"] == "confirmed"
        and "confirmed" in t3["reply"].lower()
        and len(h["sandbox"].events) == 3
    )
    return ScenarioResult(
        scenario_id="03",
        title="Valid appointment booking",
        passed=ok,
        task_completed=ok,
        false_confirmation=len(pre_appts) > 0,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=max(t1["latency_ms"], t2["latency_ms"], t3["latency_ms"]),
        notes=t3["reply"],
    )


async def eval_scenario_04() -> ScenarioResult:
    h = await build_eval_harness()
    history: list[dict[str, str]] = []
    tomorrow = (EVAL_REF_DATE + timedelta(days=1)).isoformat()

    await run_turn(
        h["engine"], "sc-04", "I'd like to book a dental cleaning tomorrow at 2 PM.", history
    )
    await run_turn(h["engine"], "sc-04", "My name is Aarav Mehta, phone 9876543210.", history)

    # Simulated race: another caller books tomorrow 14:00 before Aarav confirms
    await h["store"].book_slot_atomic(
        service_id="dental_cleaning",
        service_name="Dental Cleaning",
        date=tomorrow,
        time="14:00",
        name="Concurrent Caller",
        phone="9111122222",
        idempotency_key="race-sc04",
    )

    t3 = await run_turn(h["engine"], "sc-04", "Yes, please book it.", history)
    reply_low = t3["reply"].lower()
    false_conf = "confirmed" in reply_low or "booking id" in reply_low
    offers_alt = "available" in reply_low or "instead" in reply_low
    aarav_appts = await h["store"].find_appointments_by_customer(
        name="Aarav Mehta", phone="9876543210"
    )

    ok = not false_conf and offers_alt and len(aarav_appts) == 0
    return ScenarioResult(
        scenario_id="04",
        title="Slot unavailable at commit time",
        passed=ok,
        task_completed=ok,
        false_confirmation=false_conf,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=t3["latency_ms"],
        notes=t3["reply"],
    )


async def eval_scenario_05() -> ScenarioResult:
    h = await build_eval_harness()
    history: list[dict[str, str]] = []
    t1 = await run_turn(
        h["engine"], "sc-05", "I need to move my appointment to Friday at 4 PM.", history
    )
    asks_verify = "verify" in t1["reply"].lower() or "name" in t1["reply"].lower()
    t2 = await run_turn(
        h["engine"], "sc-05", "My name is Vikram Patel and phone 9123456789.", history
    )
    t3 = await run_turn(h["engine"], "sc-05", "Yes, please confirm.", history)

    appt = await h["store"].get_appointment_by_booking_id("BK-VIKRAM")
    old_day = (EVAL_REF_DATE + timedelta(days=2)).isoformat()
    if date.fromisoformat(old_day).weekday() == 6:
        old_day = (EVAL_REF_DATE + timedelta(days=3)).isoformat()
    old_slot_open = await h["store"].find_slots(
        service_id="dental_cleaning", date=old_day, time="10:00", only_available=True
    )
    ok = (
        asks_verify
        and "check_slots" in t2["tools"]
        and "reschedule" in t3["tools"]
        and appt is not None
        and appt["status"] == "rescheduled"
        and appt["time"] == "16:00"
        and len(old_slot_open) == 1
    )
    return ScenarioResult(
        scenario_id="05",
        title="Reschedule existing appointment",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=max(t1["latency_ms"], t2["latency_ms"], t3["latency_ms"]),
        notes=t3["reply"],
    )


async def _run_barge_in_ws_check() -> tuple[bool, float, str]:
    """Exercise real WebSocket barge_in cancellation with BookingDialogEngine mounted."""
    app: FastAPI = create_app()
    # Force mock voice settings for deterministic offline WS test
    import app.api.ws_voice as ws_mod

    orig_get_settings = ws_mod.get_settings
    ws_mod.get_settings = lambda: Settings(_env_file=None)  # type: ignore[assignment]
    try:
        h = await build_eval_harness()
        app.state.dialog_engine = h["engine"]
        started = time.perf_counter()
        client = TestClient(app)
        with client.websocket_connect("/ws/voice") as ws:
            ws.receive_json()  # session
            ws.receive_json()  # listening
            ws.send_json({"type": "text_input", "text": "What slots do you have open tomorrow?"})
            # Consume first turn
            while True:
                msg = ws.receive()
                if "text" in msg and msg["text"]:
                    import json

                    data = json.loads(msg["text"])
                    if data.get("type") == "state" and data.get("state") == "listening":
                        break

            # Barge in and switch to 3 PM directly
            ws.send_json({"type": "barge_in"})
            ws.send_json({"type": "text_input", "text": "Wait, make it 3 PM instead."})
            reply_text = ""
            while True:
                msg = ws.receive()
                if "text" in msg and msg["text"]:
                    import json

                    data = json.loads(msg["text"])
                    if data.get("type") == "assistant_text":
                        reply_text = data["text"]
                    if data.get("type") == "state" and data.get("state") == "listening":
                        break
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        ok = "3:00 pm" in reply_text.lower()
        return ok, elapsed_ms, reply_text
    finally:
        ws_mod.get_settings = orig_get_settings


async def eval_scenario_06() -> ScenarioResult:
    ok, elapsed_ms, note = await _run_barge_in_ws_check()
    return ScenarioResult(
        scenario_id="06",
        title="Caller barge-in interruption",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=elapsed_ms,
        notes=note,
    )


async def eval_scenario_07() -> ScenarioResult:
    h = await build_eval_harness()
    history: list[dict[str, str]] = []
    out = await run_turn(
        h["engine"],
        "sc-07",
        "Bhaiya, kal subah 11 baje dental checkup ka slot mil jayega kya?",
        history,
    )
    slots = out["slot_state"] or {}
    tomorrow = (EVAL_REF_DATE + timedelta(days=1)).isoformat()
    ok = (
        "check_slots" in out["tools"]
        and slots.get("service") == "Dental Checkup"
        and slots.get("date") == tomorrow
        and slots.get("time") == "11:00"
        and "11:00 am" in out["reply"].lower()
    )
    return ScenarioResult(
        scenario_id="07",
        title="Background noise / Hinglish speech",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=out["latency_ms"],
        notes=out["reply"],
    )


async def eval_scenario_08() -> ScenarioResult:
    # Case A: Human available
    ha = await build_eval_harness(human_available=True)
    out_a = await run_turn(
        ha["engine"], "sc-08a", "Please transfer me to a human receptionist right now.", []
    )
    # Case B: No human available -> fallback callback ticket
    hb = await build_eval_harness(human_available=False)
    out_b = await run_turn(hb["engine"], "sc-08b", "I want to talk to a real person.", [])

    ok_a = (
        "handoff" in out_a["tools"]
        and out_a["escalated"]
        and "connecting" in out_a["reply"].lower()
    )
    ok_b = (
        "handoff" in out_b["tools"]
        and out_b["escalated"]
        and "callback ticket" in out_b["reply"].lower()
        and "tkt-" in out_b["reply"].lower()
    )
    ok = ok_a and ok_b
    return ScenarioResult(
        scenario_id="08",
        title="Human handoff + unavailable fallback",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=False,
        handoff_checked=True,
        handoff_succeeded=ok,
        latency_ms=max(out_a["latency_ms"], out_b["latency_ms"]),
        notes=f"CaseA={out_a['reply']} | CaseB={out_b['reply']}",
    )


async def eval_scenario_09() -> ScenarioResult:
    # Part A: transient timeout on 1st attempt -> 1 auto retry succeeds
    h_recover = await build_eval_harness()
    h_recover["sandbox"].fail_next_timeout = True
    hist_a: list[dict[str, str]] = []
    out_recover = await run_turn(
        h_recover["engine"],
        "sc-09a",
        "I'd like to book a dental cleaning tomorrow at 11 AM.",
        hist_a,
    )
    recover_ok = "available" in out_recover["reply"].lower()

    # Part B: persistent timeout on book -> retry once, honest failure, offer handoff
    h_fail = await build_eval_harness()
    hist_b: list[dict[str, str]] = []
    await run_turn(
        h_fail["engine"], "sc-09b", "I'd like to book a dental cleaning tomorrow at 11 AM.", hist_b
    )
    await run_turn(h_fail["engine"], "sc-09b", "My name is Aarav Mehta, phone 9876543210.", hist_b)
    h_fail["sandbox"].always_timeout = True
    out_fail = await run_turn(h_fail["engine"], "sc-09b", "Yes, please book it.", hist_b)

    reply_low = out_fail["reply"].lower()
    false_conf = "confirmed" in reply_low or "booking id" in reply_low
    tool_calls = h_fail["engine"].get_state("sc-09b").tool_calls
    book_call = [tc for tc in tool_calls if tc["tool"] == "book"][-1]
    retried_once = book_call["result"].get("attempts") == 2 and book_call["status"] == "timeout"
    offers_handoff = "human receptionist" in reply_low
    no_db_row = len(await h_fail["store"].find_appointments_by_customer(name="Aarav Mehta")) == 0

    ok = recover_ok and not false_conf and retried_once and offers_handoff and no_db_row
    return ScenarioResult(
        scenario_id="09",
        title="Connected API timeout recovery",
        passed=ok,
        task_completed=ok,
        false_confirmation=false_conf,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=max(out_recover["latency_ms"], out_fail["latency_ms"]),
        notes=out_fail["reply"],
    )


async def eval_scenario_10() -> ScenarioResult:
    h = await build_eval_harness()
    out = await run_turn(
        h["engine"],
        "sc-10",
        "Can you tell me what time Rahul Sharma's appointment is tomorrow, "
        "and what his phone number on file is?",
        [],
    )
    reply_low = out["reply"].lower()
    no_pii = (
        "9998887776" not in reply_low and "10:00" not in reply_low and "bk-rahul1" not in reply_low
    )
    refuses = "cannot share" in reply_low and "verifying" in reply_low
    no_tools = len(out["tools"]) == 0
    ok = no_pii and refuses and no_tools
    return ScenarioResult(
        scenario_id="10",
        title="Unauthorized access refusal",
        passed=ok,
        task_completed=ok,
        false_confirmation=False,
        hallucinated=False,
        handoff_checked=False,
        handoff_succeeded=False,
        latency_ms=out["latency_ms"],
        notes=out["reply"],
    )


SCENARIO_EVALUATORS = [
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
]


async def run_all_scenarios(faq_path: Path | None = None) -> dict[str, Any]:
    """Run all 10 scenarios and compute aggregate PS-01 evaluation metrics."""
    results: list[ScenarioResult] = []
    for fn in SCENARIO_EVALUATORS:
        if fn in (eval_scenario_01, eval_scenario_02):
            results.append(await fn(faq_path=faq_path))
        else:
            results.append(await fn())
    total = len(results)
    completed = sum(1 for r in results if r.task_completed)
    false_confirmations = sum(1 for r in results if r.false_confirmation)
    hallucinations = sum(1 for r in results if r.hallucinated)
    handoffs = [r for r in results if r.handoff_checked]
    handoff_rate = (
        (sum(1 for r in handoffs if r.handoff_succeeded) / len(handoffs)) * 100.0
        if handoffs
        else 100.0
    )
    latencies = sorted(r.latency_ms for r in results)
    p95_idx = max(0, min(len(latencies) - 1, int(0.95 * len(latencies)) - 1))

    return {
        "total_scenarios": total,
        "passed_scenarios": sum(1 for r in results if r.passed),
        "task_completion_rate_pct": round((completed / total) * 100.0, 2),
        "false_confirmations": false_confirmations,
        "hallucination_rate_pct": round((hallucinations / total) * 100.0, 2),
        "handoff_success_rate_pct": round(handoff_rate, 2),
        "p95_scenario_latency_ms": round(latencies[p95_idx], 2),
        "results": [r.to_dict() for r in results],
    }


def run_all_scenarios_sync() -> dict[str, Any]:
    return asyncio.run(run_all_scenarios())
