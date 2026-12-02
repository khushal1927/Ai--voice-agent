import contextvars
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

_call_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("call_id", default=None)
_turn_id_ctx: contextvars.ContextVar[str | None] = contextvars.ContextVar("turn_id", default=None)


def set_log_context(*, call_id: str | None = None, turn_id: str | None = None) -> None:
    """Bind call and turn correlation IDs for the current async context."""
    if call_id is not None:
        _call_id_ctx.set(call_id)
    if turn_id is not None:
        _turn_id_ctx.set(turn_id)


def clear_log_context() -> None:
    """Reset call and turn correlation IDs."""
    _call_id_ctx.set(None)
    _turn_id_ctx.set(None)


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with optional call/turn context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        call_id = _call_id_ctx.get()
        turn_id = _turn_id_ctx.get()
        if call_id is not None:
            payload["call_id"] = call_id
        if turn_id is not None:
            payload["turn_id"] = turn_id
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
