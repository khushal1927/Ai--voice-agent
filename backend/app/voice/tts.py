"""Text-to-Speech (TTS) provider implementations."""

import io
import logging
import math
import struct
import wave
from collections.abc import AsyncIterator

import httpx

from app.core.config import Settings
from app.voice.interfaces import TTSProvider

logger = logging.getLogger(__name__)


def _build_wav_tone(duration_s: float = 0.25, freq_hz: float = 440.0, rate: int = 16000) -> bytes:
    """Generate a valid minimal 16kHz mono PCM16 WAV buffer for offline playback."""
    num_samples = int(duration_s * rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(num_samples):
            sample = int(8000 * math.sin(2.0 * math.pi * freq_hz * (i / rate)))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


class MockTTSProvider:
    """Deterministic local TTS adapter emitting a playable WAV buffer."""

    async def synthesize_stream(self, text_chunks: AsyncIterator[str]) -> AsyncIterator[bytes]:
        collected: list[str] = []
        async for chunk in text_chunks:
            collected.append(chunk)
        full_text = "".join(collected).strip()
        if not full_text:
            return
        yield _build_wav_tone(duration_s=0.2, freq_hz=523.25)


class OpenAITTSProvider:
    """Streaming TTS adapter using OpenAI-compatible /v1/audio/speech endpoint."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini-tts",
        voice: str = "alloy",
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._voice = voice

    async def synthesize_stream(self, text_chunks: AsyncIterator[str]) -> AsyncIterator[bytes]:
        collected: list[str] = []
        async for chunk in text_chunks:
            collected.append(chunk)
        text = "".join(collected).strip()
        if not text:
            return

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "voice": self._voice,
            "input": text,
            "response_format": "mp3",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            async with client.stream(
                "POST",
                f"{self._base_url}/audio/speech",
                headers=headers,
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for audio_chunk in resp.aiter_bytes(chunk_size=4096):
                    if audio_chunk:
                        yield audio_chunk


class DeepgramTTSProvider:
    """Streaming TTS adapter using Deepgram Aura /v1/speak endpoint."""

    def __init__(self, api_key: str, *, model: str = "aura-asteria-en") -> None:
        self._api_key = api_key
        self._model = model

    async def synthesize_stream(self, text_chunks: AsyncIterator[str]) -> AsyncIterator[bytes]:
        collected: list[str] = []
        async for chunk in text_chunks:
            collected.append(chunk)
        text = "".join(collected).strip()
        if not text:
            return

        url = "https://api.deepgram.com/v1/speak"
        params = {"model": self._model}
        headers = {
            "Authorization": f"Token {self._api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            async with client.stream(
                "POST",
                url,
                params=params,
                headers=headers,
                json={"text": text},
            ) as resp:
                resp.raise_for_status()
                async for audio_chunk in resp.aiter_bytes(chunk_size=4096):
                    if audio_chunk:
                        yield audio_chunk


def _is_configured(key: str) -> bool:
    return bool(key) and not key.startswith("your_") and not key.startswith("replace_with_")


def create_tts_provider(settings: Settings) -> TTSProvider:
    """Select live TTS provider when configured, otherwise return MockTTSProvider."""
    if _is_configured(settings.tts_api_key):
        use_deepgram = settings.tts_provider == "deepgram" or (
            settings.tts_provider == "auto" and settings.tts_api_key == settings.stt_api_key
        )
        if use_deepgram:
            logger.info("Using DeepgramTTSProvider")
            return DeepgramTTSProvider(api_key=settings.tts_api_key)
        logger.info("Using OpenAITTSProvider")
        return OpenAITTSProvider(api_key=settings.tts_api_key)
    logger.info("TTS_API_KEY not configured; using MockTTSProvider")
    return MockTTSProvider()
