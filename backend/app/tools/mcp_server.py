"""MCP server exposing booking, FAQ, and handoff tools plus resilient client wrapper."""

import json
import logging
from typing import Any

from mcp.server.mcpserver import MCPServer

from app.tools.booking import BookingToolset
from app.tools.faq import FAQKnowledgeBase
from app.tools.handoff import HandoffManager

logger = logging.getLogger(__name__)


def build_mcp_server(
    booking_tools: BookingToolset,
    faq_kb: FAQKnowledgeBase,
    handoff_mgr: HandoffManager,
) -> MCPServer:
    """Register all 6 PS-01 tools on an official MCPServer instance."""
    mcp = MCPServer("voice-agent-tools")

    @mcp.tool()
    async def check_slots(
        service: str,
        date_text: str,
        time_text: str | None = None,
    ) -> dict[str, Any]:
        """Check available clinic appointment slots for a service and date."""
        return await booking_tools.check_slots(
            service=service,
            date_text=date_text,
            time_text=time_text,
        )

    @mcp.tool()
    async def book(
        service: str,
        date_text: str,
        time_text: str,
        name: str,
        phone: str,
        idempotency_key: str,
        confirmed_by_caller: bool = True,
    ) -> dict[str, Any]:
        """Book an appointment after verbal confirmation with commit-time slot re-check."""
        return await booking_tools.book(
            service=service,
            date_text=date_text,
            time_text=time_text,
            name=name,
            phone=phone,
            idempotency_key=idempotency_key,
            confirmed_by_caller=confirmed_by_caller,
        )

    @mcp.tool()
    async def reschedule(
        new_date_text: str,
        new_time_text: str,
        idempotency_key: str,
        booking_id: str | None = None,
        name: str | None = None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        """Verify caller identity and atomically reschedule an existing appointment."""
        return await booking_tools.reschedule(
            new_date_text=new_date_text,
            new_time_text=new_time_text,
            idempotency_key=idempotency_key,
            booking_id=booking_id,
            name=name,
            phone=phone,
        )

    @mcp.tool()
    async def cancel(
        booking_id: str | None = None,
        name: str | None = None,
        phone: str | None = None,
    ) -> dict[str, Any]:
        """Verify caller identity and cancel an existing appointment."""
        return await booking_tools.cancel(
            booking_id=booking_id,
            name=name,
            phone=phone,
        )

    @mcp.tool()
    async def faq_lookup(query: str) -> dict[str, Any]:
        """Look up grounded clinic hours, pricing, location, and policy answers."""
        return faq_kb.lookup(query)

    @mcp.tool()
    async def handoff(
        call_id: str,
        intent: str,
        slots: dict[str, Any],
        reason: str,
        human_available: bool | None = None,
    ) -> dict[str, Any]:
        """Transfer caller to a human receptionist with a structured call summary."""
        return await handoff_mgr.escalate(
            call_id=call_id,
            intent=intent,
            slots=slots,
            reason=reason,
            human_available=human_available,
        )

    return mcp


class MCPToolClient:
    """Invokes tools via MCPServer with automatic single-retry timeout recovery."""

    def __init__(self, server: MCPServer) -> None:
        self._server = server

    async def list_tool_names(self) -> list[str]:
        tools = await self._server.list_tools()
        return [t.name for t in tools]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Execute an MCP tool call with 1 automatic retry on TimeoutError."""
        attempts = 0
        last_error: str | None = None
        for attempt in range(2):
            attempts = attempt + 1
            try:
                result = await self._server.call_tool(name, arguments)
                return self._parse_result(result)
            except TimeoutError as exc:
                last_error = str(exc)
                logger.warning("MCP tool '%s' timed out on attempt %d: %s", name, attempts, exc)
                if attempt == 0:
                    continue
            except Exception as exc:
                if isinstance(exc.__cause__, TimeoutError) or "timeout" in str(exc).lower():
                    last_error = str(exc.__cause__ or exc)
                    logger.warning(
                        "MCP tool '%s' timed out on attempt %d: %s",
                        name,
                        attempts,
                        last_error,
                    )
                    continue
                logger.exception("MCP tool '%s' failed unexpectedly", name)
                return {
                    "status": "error",
                    "error": str(exc),
                    "attempts": attempts,
                    "suggest_handoff": True,
                }

        return {
            "status": "timeout",
            "error": last_error or "Upstream service timed out.",
            "attempts": attempts,
            "retried": True,
            "suggest_handoff": True,
        }

    @staticmethod
    def _parse_result(result: Any) -> dict[str, Any]:
        if getattr(result, "is_error", False):
            text = ""
            for item in getattr(result, "content", []) or []:
                text += getattr(item, "text", str(item))
            if "timeout" in text.lower():
                raise TimeoutError(text)
            return {"status": "error", "error": text}

        structured = getattr(result, "structured_content", None)
        if isinstance(structured, dict):
            return structured

        for item in getattr(result, "content", []) or []:
            raw = getattr(item, "text", None)
            if raw:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {"status": "ok", "text": raw}
        return {"status": "error", "error": "Empty MCP tool response"}
