"""Provider-agnostic Speech-to-Text, Text-to-Speech, and DialogEngine interfaces."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(slots=True)
class TranscriptEvent:
    """Represents a partial or final speech recognition result."""

    text: str
    is_final: bool
    confidence: float = 1.0


@dataclass(slots=True)
class DialogTurnEvent:
    """Event emitted by a DialogEngine during a streaming turn.

    Allows Manthan's Phase 2 booking engine to plug into Khushal's voice pipeline
    with zero merge conflicts: emit ``token`` chunks as text streams, ``tool_name``
    when a slow MCP tool starts/finishes, and ``slot_state`` snapshots for the UI.
    """

    token: str = ""
    slot_state: dict[str, Any] | None = None
    tool_started: str | None = None
    tool_finished: str | None = None
    resolved: bool = False
    escalated: bool = False


class DialogEngine(Protocol):
    """Pluggable conversational/booking engine boundary."""

    def stream_reply(
        self,
        *,
        call_id: str,
        user_text: str,
        history: list[dict[str, str]],
    ) -> AsyncIterator[DialogTurnEvent]:
        """Yield tokens, tool lifecycle signals, and slot state updates."""
        ...


class STTProvider(Protocol):
    """Streaming Speech-to-Text provider interface."""

    def transcribe_stream(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        language: str = "en-IN",
    ) -> AsyncIterator[TranscriptEvent]:
        """Consume audio byte chunks and yield partial/final transcript events."""
        ...


class TTSProvider(Protocol):
    """Streaming Text-to-Speech provider interface."""

    def synthesize_stream(self, text_chunks: AsyncIterator[str]) -> AsyncIterator[bytes]:
        """Consume text chunks and yield playable audio byte frames."""
        ...
