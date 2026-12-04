"""Phase 2 integration tests for booking tools, MCP server, identity checks, and slot locks."""

import asyncio
from datetime import date, timedelta

from app.db.seed import seed_booking_store
from app.db.store import InMemoryBookingStore
from app.tools.booking import BookingToolset
from app.tools.faq import FAQKnowledgeBase
from app.tools.handoff import HandoffManager
from app.tools.mcp_server import MCPToolClient, build_mcp_server

REF_DATE = date(2026, 12, 4)  # Friday


async def _setup_mcp() -> tuple[InMemoryBookingStore, BookingToolset, MCPToolClient]:
    store = InMemoryBookingStore()
    await seed_booking_store(store, start_date=REF_DATE)
    tools = BookingToolset(store, reference_date=REF_DATE)
    server = build_mcp_server(tools, FAQKnowledgeBase(), HandoffManager(store))
    client = MCPToolClient(server)
    return store, tools, client


def test_mcp_server_registers_all_six_tools() -> None:
    async def _run() -> None:
        _, _, client = await _setup_mcp()
        names = set(await client.list_tool_names())
        assert names == {"check_slots", "book", "reschedule", "cancel", "faq_lookup", "handoff"}

    asyncio.run(_run())


def test_book_idempotency_and_double_booking_prevention() -> None:
    async def _run() -> None:
        store, _, client = await _setup_mcp()
        tomorrow = (REF_DATE + timedelta(days=1)).isoformat()

        # First booking succeeds
        res1 = await client.call_tool(
            "book",
            {
                "service": "dental cleaning",
                "date_text": tomorrow,
                "time_text": "11 AM",
                "name": "Aarav Mehta",
                "phone": "9876543210",
                "idempotency_key": "idem-1",
                "confirmed_by_caller": True,
            },
        )
        assert res1["status"] == "ok"
        assert res1["idempotent_replay"] is False
        booking_id = res1["appointment"]["booking_id"]

        # Same idempotency_key replays without error or duplicate
        res_replay = await client.call_tool(
            "book",
            {
                "service": "dental cleaning",
                "date_text": tomorrow,
                "time_text": "11 AM",
                "name": "Aarav Mehta",
                "phone": "9876543210",
                "idempotency_key": "idem-1",
                "confirmed_by_caller": True,
            },
        )
        assert res_replay["status"] == "ok"
        assert res_replay["idempotent_replay"] is True
        assert res_replay["appointment"]["booking_id"] == booking_id

        # Second caller trying same slot with new idempotency_key gets slot_unavailable
        res_conflict = await client.call_tool(
            "book",
            {
                "service": "dental cleaning",
                "date_text": tomorrow,
                "time_text": "11 AM",
                "name": "Priya Nair",
                "phone": "9811122233",
                "idempotency_key": "idem-2",
                "confirmed_by_caller": True,
            },
        )
        assert res_conflict["status"] == "slot_unavailable"
        assert len(res_conflict["alternatives"]) >= 1

        appts = await store.list_appointments()
        matching = [a for a in appts if a["date"] == tomorrow and a["time"] == "11:00"]
        assert len(matching) == 1

    asyncio.run(_run())


def test_commit_time_slot_conflict_race() -> None:
    async def _run() -> None:
        _, _, client = await _setup_mcp()
        tomorrow = (REF_DATE + timedelta(days=1)).isoformat()

        # Slot is initially available during check_slots
        check = await client.call_tool(
            "check_slots",
            {"service": "dental cleaning", "date_text": "tomorrow", "time_text": "2 PM"},
        )
        assert check["status"] == "ok"
        assert check["available"] is True

        # Concurrent caller grabs 2 PM before first caller confirms
        winner = await client.call_tool(
            "book",
            {
                "service": "dental cleaning",
                "date_text": tomorrow,
                "time_text": "14:00",
                "name": "Fast Caller",
                "phone": "9000011111",
                "idempotency_key": "race-winner",
                "confirmed_by_caller": True,
            },
        )
        assert winner["status"] == "ok"

        # Original caller commits -> atomic commit-time re-check rejects cleanly
        loser = await client.call_tool(
            "book",
            {
                "service": "dental cleaning",
                "date_text": tomorrow,
                "time_text": "14:00",
                "name": "Aarav Mehta",
                "phone": "9876543210",
                "idempotency_key": "race-loser",
                "confirmed_by_caller": True,
            },
        )
        assert loser["status"] == "slot_unavailable"
        assert all(
            alt["time"] != "14:00" or alt["date"] != tomorrow for alt in loser["alternatives"]
        )

    asyncio.run(_run())


def test_identity_verification_and_refusal() -> None:
    async def _run() -> None:
        _, tools, client = await _setup_mcp()

        # Name alone for Rahul Sharma (seeded) must fail verification
        denied = await tools.verify_and_lookup(name="Rahul Sharma")
        assert denied["status"] == "verification_failed"

        # Wrong phone for Rahul Sharma must fail verification
        denied_wrong_phone = await tools.verify_and_lookup(name="Rahul Sharma", phone="9000000000")
        assert denied_wrong_phone["status"] == "verification_failed"

        # Reschedule with mismatched phone must fail
        resched_denied = await client.call_tool(
            "reschedule",
            {
                "name": "Rahul Sharma",
                "phone": "9000000000",
                "new_date_text": "2026-12-11",
                "new_time_text": "4 PM",
                "idempotency_key": "unauth-resched",
            },
        )
        assert resched_denied["status"] == "verification_failed"

        # Matching name + phone succeeds
        allowed = await tools.verify_and_lookup(name="Rahul Sharma", phone="9998887776")
        assert allowed["status"] == "ok"
        assert allowed["appointments"][0]["booking_id"] == "BK-RAHUL1"

    asyncio.run(_run())


def test_reschedule_and_cancel_release_slots_atomically() -> None:
    async def _run() -> None:
        store, _, client = await _setup_mcp()
        old_day = (REF_DATE + timedelta(days=2)).isoformat()
        if date.fromisoformat(old_day).weekday() == 6:
            old_day = (REF_DATE + timedelta(days=3)).isoformat()
        new_day = "2026-12-11"  # Friday

        # Vikram Patel is seeded at BK-VIKRAM (dental_cleaning, old_day, 10:00)
        resched = await client.call_tool(
            "reschedule",
            {
                "name": "Vikram Patel",
                "phone": "9123456789",
                "new_date_text": new_day,
                "new_time_text": "4 PM",
                "idempotency_key": "resched-vikram-1",
            },
        )
        assert resched["status"] == "ok"
        assert resched["appointment"]["status"] == "rescheduled"
        assert resched["appointment"]["date"] == new_day
        assert resched["appointment"]["time"] == "16:00"

        # Old slot is back to available, new slot is booked
        old_slots = await store.find_slots(
            service_id="dental_cleaning", date=old_day, time="10:00", only_available=True
        )
        assert len(old_slots) == 1
        new_slots = await store.find_slots(
            service_id="dental_cleaning", date=new_day, time="16:00", only_available=True
        )
        assert len(new_slots) == 0

        # Cancel frees the new slot too
        cancelled = await client.call_tool(
            "cancel",
            {"booking_id": "BK-VIKRAM"},
        )
        assert cancelled["status"] == "ok"
        assert cancelled["appointment"]["status"] == "cancelled"
        freed_slots = await store.find_slots(
            service_id="dental_cleaning", date=new_day, time="16:00", only_available=True
        )
        assert len(freed_slots) == 1

    asyncio.run(_run())
