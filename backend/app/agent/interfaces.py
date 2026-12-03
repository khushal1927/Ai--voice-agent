"""Provider-agnostic LLM interface for conversational turns."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(slots=True)
class LLMChunk:
    """Represents a streamed token/text chunk from the LLM."""

    text: str
    is_final: bool = False


class LLMProvider(Protocol):
    """Streaming LLM provider interface."""

    def stream_turn(
        self,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[LLMChunk]:
        """Stream assistant text chunks for the given conversation history."""
        ...
