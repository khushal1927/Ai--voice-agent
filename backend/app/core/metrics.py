"""Per-turn latency, cost, and resolution tracking for voice calls."""

import math
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings


@dataclass(slots=True)
class PriceTable:
    """Configurable unit prices for STT, LLM, and TTS cost calculation."""

    stt_per_second_usd: float = 0.000072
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
    cost_usd: float = 0.0


@dataclass(slots=True)
class CallSummary:
    """Aggregated call-level resolution, latency, and cost summary."""

    call_id: str
    resolved: bool = False
    escalated: bool = False
    turns: list[TurnMetrics] = field(default_factory=list)
    total_cost_usd: float = 0.0


def price_table_from_settings(settings: Settings) -> PriceTable:
    """Construct a PriceTable from runtime application settings."""
    return PriceTable(
        stt_per_second_usd=settings.stt_cost_per_second_usd,
        llm_input_per_1k_tokens_usd=settings.llm_input_cost_per_1k_usd,
        llm_output_per_1k_tokens_usd=settings.llm_output_cost_per_1k_usd,
        tts_per_1k_chars_usd=settings.tts_cost_per_1k_chars_usd,
    )


def estimate_tokens(text: str) -> int:
    """Estimate token count (~4 chars/token) when streaming APIs omit usage metadata."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, math.ceil(len(stripped) / 4))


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
    return TurnMetrics(
        call_id=call_id,
        turn_id=turn_id,
        stt_ms=round(stt_ms, 2),
        llm_ttft_ms=round(llm_ttft_ms, 2),
        tts_ttfb_ms=round(tts_ttfb_ms, 2),
        e2e_first_audio_ms=round(e2e_first_audio_ms, 2),
        turn_total_ms=round(turn_total_ms, 2),
    )


def compute_turn_cost(turn: TurnMetrics, prices: PriceTable) -> float:
    """Compute USD cost for a single turn from STT, LLM, and TTS usage."""
    stt_cost = turn.stt_seconds * prices.stt_per_second_usd
    llm_in_cost = (turn.llm_input_tokens / 1000.0) * prices.llm_input_per_1k_tokens_usd
    llm_out_cost = (turn.llm_output_tokens / 1000.0) * prices.llm_output_per_1k_tokens_usd
    tts_cost = (turn.tts_chars / 1000.0) * prices.tts_per_1k_chars_usd
    total = round(stt_cost + llm_in_cost + llm_out_cost + tts_cost, 6)
    turn.cost_usd = total
    return total


def mark_call_resolution(call_id: str, *, resolved: bool, escalated: bool = False) -> CallSummary:
    """Create a CallSummary marking whether a call was resolved or escalated."""
    return CallSummary(call_id=call_id, resolved=resolved, escalated=escalated)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


def compute_p95_latency_ms(turns: list[TurnMetrics]) -> float:
    """Compute P95 turn latency in milliseconds across recorded turns."""
    return _percentile([t.turn_total_ms for t in turns], 95.0)


def compute_p50_first_audio_ms(turns: list[TurnMetrics]) -> float:
    """Compute P50 end-to-end time-to-first-audio in milliseconds."""
    return _percentile([t.e2e_first_audio_ms for t in turns], 50.0)


def compute_cost_per_resolved_call(calls: list[CallSummary]) -> float:
    """Compute headline metric: total cost across calls divided by resolved calls."""
    resolved_count = sum(1 for c in calls if c.resolved)
    if resolved_count == 0:
        return 0.0
    total_cost = sum(c.total_cost_usd for c in calls)
    return round(total_cost / resolved_count, 6)


class MetricsStore:
    """In-memory telemetry store aggregating turns and calls for dashboard reporting."""

    def __init__(self) -> None:
        self._calls: dict[str, CallSummary] = {}

    def start_call(self, call_id: str) -> CallSummary:
        """Register or return a CallSummary for ``call_id``."""
        if call_id not in self._calls:
            self._calls[call_id] = CallSummary(call_id=call_id)
        return self._calls[call_id]

    def add_turn(self, turn: TurnMetrics, prices: PriceTable) -> CallSummary:
        """Compute cost for ``turn`` and append it to its call summary."""
        compute_turn_cost(turn, prices)
        call = self.start_call(turn.call_id)
        call.turns.append(turn)
        call.total_cost_usd = round(sum(t.cost_usd for t in call.turns), 6)
        return call

    def set_resolution(
        self, call_id: str, *, resolved: bool, escalated: bool = False
    ) -> CallSummary:
        """Update resolution/escalation status for a call."""
        call = self.start_call(call_id)
        call.resolved = resolved
        call.escalated = escalated
        return call

    def summary(self) -> dict[str, Any]:
        """Return aggregated dashboard summary metrics."""
        calls = list(self._calls.values())
        all_turns = [t for c in calls for t in c.turns]
        resolved_calls = sum(1 for c in calls if c.resolved)
        escalated_calls = sum(1 for c in calls if c.escalated)
        total_cost = round(sum(c.total_cost_usd for c in calls), 6)

        return {
            "total_calls": len(calls),
            "resolved_calls": resolved_calls,
            "escalated_calls": escalated_calls,
            "total_turns": len(all_turns),
            "p50_first_audio_ms": compute_p50_first_audio_ms(all_turns),
            "p95_turn_latency_ms": compute_p95_latency_ms(all_turns),
            "total_cost_usd": total_cost,
            "cost_per_resolved_call_usd": compute_cost_per_resolved_call(calls),
            "recent_calls": [
                {
                    "call_id": c.call_id,
                    "resolved": c.resolved,
                    "escalated": c.escalated,
                    "turns": len(c.turns),
                    "total_cost_usd": c.total_cost_usd,
                }
                for c in calls[-10:]
            ],
        }


metrics_store = MetricsStore()
