"""Provider-agnostic Speech-to-Text and Text-to-Speech interfaces."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class TranscriptEvent:
    """Represents a partial or final speech recognition result."""

    text: str
    is_final: bool
    confidence: float = 1.0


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
