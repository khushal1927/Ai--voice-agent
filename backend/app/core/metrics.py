"""Metrics stub for per-turn latency, cost, and resolution tracking (Phase 3)."""

from dataclasses import dataclass, field


@dataclass(slots=True)
class PriceTable:
    """Configurable unit prices for STT, LLM, and TTS cost calculation."""

    stt_per_second_usd: float = 0.0001
    llm_input_per_1k_tokens_usd: float = 0.00015
    llm_output_per_1k_tokens_usd: float = 0.0006
    tts_per_1k_chars_usd: float = 0.015


@dataclass(slots=True)
class TurnMetrics:
    """Per-turn latency and usage measurements."""

    call_id: str
    turn_id: str
    stt_ms: float = 0.0
    llm_ttft_ms: float = 0.0
    tts_ttfb_ms: float = 0.0
    e2e_first_audio_ms: float = 0.0
    turn_total_ms: float = 0.0
    stt_seconds: float = 0.0
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    tts_chars: int = 0


@dataclass(slots=True)
class CallSummary:
    """Aggregated call-level resolution, latency, and cost summary."""

    call_id: str
    resolved: bool = False
    escalated: bool = False
    turns: list[TurnMetrics] = field(default_factory=list)
    total_cost_usd: float = 0.0


def record_turn_latency(
    call_id: str,
    turn_id: str,
    *,
    stt_ms: float,
    llm_ttft_ms: float,
    tts_ttfb_ms: float,
    e2e_first_audio_ms: float,
    turn_total_ms: float,
) -> TurnMetrics:
    """Record latency breakdown for a single conversational turn."""
    raise NotImplementedError("Implemented in Phase 3")


def compute_turn_cost(turn: TurnMetrics, prices: PriceTable) -> float:
    """Compute USD cost for a single turn from STT, LLM, and TTS usage."""
    raise NotImplementedError("Implemented in Phase 3")


def mark_call_resolution(call_id: str, *, resolved: bool, escalated: bool = False) -> CallSummary:
    """Mark whether a call was successfully resolved or escalated to a human."""
    raise NotImplementedError("Implemented in Phase 3")


def compute_p95_latency_ms(turns: list[TurnMetrics]) -> float:
    """Compute P95 turn latency in milliseconds across recorded turns."""
    raise NotImplementedError("Implemented in Phase 3")


def compute_cost_per_resolved_call(calls: list[CallSummary]) -> float:
    """Compute headline metric: total cost divided by successfully resolved calls."""
    raise NotImplementedError("Implemented in Phase 3")
