"""Speech-to-Text (STT) provider implementations."""

import logging
from collections.abc import AsyncIterator

import httpx

from app.core.config import Settings
from app.voice.interfaces import STTProvider, TranscriptEvent

logger = logging.getLogger(__name__)


class MockSTTProvider:
    """Deterministic local STT adapter for testing and offline development."""

    async def transcribe_stream(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        language: str = "en-IN",
    ) -> AsyncIterator[TranscriptEvent]:
        total_bytes = 0
        async for chunk in audio_chunks:
            total_bytes += len(chunk)
        if total_bytes == 0:
            return
        yield TranscriptEvent(text="I'd like to book", is_final=False, confidence=0.85)
        yield TranscriptEvent(
            text="I'd like to book a dental cleaning tomorrow at 11 AM.",
            is_final=True,
            confidence=0.96,
        )


class DeepgramSTTProvider:
    """Deepgram REST/streaming-ready STT adapter using httpx with Hinglish/en-IN support."""

    def __init__(
        self,
        api_key: str,
        *,
        model: str = "nova-2",
        default_language: str = "en-IN",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._default_language = default_language
        self._client = httpx.AsyncClient(timeout=15.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def transcribe_stream(
        self,
        audio_chunks: AsyncIterator[bytes],
        *,
        language: str | None = None,
    ) -> AsyncIterator[TranscriptEvent]:
        buffer = bytearray()
        async for chunk in audio_chunks:
            buffer.extend(chunk)
        if not buffer:
            return

        url = "https://api.deepgram.com/v1/listen"
        params = {
            "model": self._model,
            "language": language or self._default_language,
            "smart_format": "true",
            "filler_words": "false",
        }
        headers = {
            "Authorization": f"Token {self._api_key}",
            "Content-Type": "audio/webm",
        }
        resp = await self._client.post(url, params=params, headers=headers, content=bytes(buffer))
        resp.raise_for_status()
        data = resp.json()

        alt = data.get("results", {}).get("channels", [{}])[0].get("alternatives", [{}])[0]
        transcript = alt.get("transcript", "").strip()
        confidence = float(alt.get("confidence", 0.0))
        logger.info(
            "Deepgram STT response (bytes=%d, confidence=%.2f, chars=%d)",
            len(buffer),
            confidence,
            len(transcript),
        )
        if transcript:
            yield TranscriptEvent(text=transcript, is_final=True, confidence=confidence)


def _is_configured(key: str) -> bool:
    return bool(key) and not key.startswith("your_") and not key.startswith("replace_with_")


def create_stt_provider(settings: Settings) -> STTProvider:
    """Select live STT provider when configured, otherwise return MockSTTProvider."""
    if _is_configured(settings.stt_api_key):
        logger.info(
            "Using DeepgramSTTProvider (model=%s, language=%s)",
            settings.stt_model,
            settings.stt_language,
        )
        return DeepgramSTTProvider(
            api_key=settings.stt_api_key,
            model=settings.stt_model,
            default_language=settings.stt_language,
        )
    logger.info("STT_API_KEY not configured; using MockSTTProvider")
    return MockSTTProvider()
