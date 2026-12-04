"""LLM provider implementations for concise, voice-friendly replies."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.agent.interfaces import LLMChunk, LLMProvider
from app.core.config import Settings

logger = logging.getLogger(__name__)

VOICE_SYSTEM_PROMPT = (
    "You are a helpful, polite AI appointment receptionist. "
    "Understand English and code-mixed Hindi/Hinglish phrases such as "
    "'kal subah 11 baje' (tomorrow 11 AM), 'aaj' (today), 'daant safai' (dental cleaning), "
    "and 'book kar do' (please book). "
    "Respond in 1 to 2 short, natural spoken sentences. "
    "Never use markdown, bullet points, asterisks, or emojis."
)


class MockLLMProvider:
    """Deterministic local LLM adapter for testing the voice loop without API keys."""

    async def stream_turn(
        self,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[LLMChunk]:
        last_user = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last_user = msg.get("content", "").lower()
                break

        if "book" in last_user or "appointment" in last_user:
            reply = (
                "I can help you book that appointment. Could you share your name and phone number?"
            )
        elif "reschedule" in last_user or "move" in last_user:
            reply = "Sure, I can help reschedule. Please share your name and phone number first."
        elif "cancel" in last_user:
            reply = "I can help cancel your appointment. May I have your name and phone number?"
        elif "hour" in last_user or "open" in last_user:
            reply = "We are open Monday through Saturday from 9 AM to 6 PM."
        else:
            reply = "Hello! How can I help you with an appointment today?"

        words = reply.split(" ")
        for idx, word in enumerate(words):
            suffix = " " if idx < len(words) - 1 else ""
            yield LLMChunk(text=word + suffix, is_final=(idx == len(words) - 1))


class OpenAICompatibleLLMProvider:
    """Streaming chat completion adapter via OpenAI-compatible SSE endpoint."""

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model

    async def stream_turn(
        self,
        messages: list[dict[str, str]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[LLMChunk]:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "system", "content": VOICE_SYSTEM_PROMPT}, *messages],
            "stream": True,
            "max_tokens": 120,
            "temperature": 0.3,
        }
        if tools:
            payload["tools"] = tools

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            for attempt in range(2):
                async with client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                ) as resp:
                    if resp.status_code in {429, 503} and attempt == 0:
                        logger.warning("LLM returned %s; retrying once...", resp.status_code)
                        await asyncio.sleep(0.4)
                        continue
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw = line[6:].strip()
                        if raw == "[DONE]":
                            yield LLMChunk(text="", is_final=True)
                            return
                        chunk_json = json.loads(raw)
                        delta = chunk_json.get("choices", [{}])[0].get("delta", {}).get("content")
                        if delta:
                            yield LLMChunk(text=delta, is_final=False)
                    return


def _is_configured(key: str) -> bool:
    return bool(key) and not key.startswith("your_") and not key.startswith("replace_with_")


def create_llm_provider(settings: Settings) -> LLMProvider:
    """Select live LLM provider when configured, otherwise return MockLLMProvider."""
    if _is_configured(settings.llm_api_key):
        logger.info("Using OpenAICompatibleLLMProvider (model=%s)", settings.llm_model)
        return OpenAICompatibleLLMProvider(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            model=settings.llm_model,
        )
    logger.info("LLM_API_KEY not configured; using MockLLMProvider")
    return MockLLMProvider()
