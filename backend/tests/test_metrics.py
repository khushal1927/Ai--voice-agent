from app.core.metrics import (
    CallSummary,
    MetricsStore,
    PriceTable,
    TurnMetrics,
    compute_cost_per_resolved_call,
    compute_p95_latency_ms,
    compute_turn_cost,
    mark_call_resolution,
    record_turn_latency,
)


def test_turn_latency_and_cost_calculation() -> None:
    turn = record_turn_latency(
        "call-1",
        "turn-1",
        stt_ms=180.0,
        llm_ttft_ms=240.0,
        tts_ttfb_ms=210.0,
        e2e_first_audio_ms=390.0,
        turn_total_ms=710.0,
    )
    turn.stt_seconds = 5.0
    turn.llm_input_tokens = 1000
    turn.llm_output_tokens = 500
    turn.tts_chars = 1000

    prices = PriceTable(
        stt_per_second_usd=0.0001,
        llm_input_per_1k_tokens_usd=0.0002,
        llm_output_per_1k_tokens_usd=0.0006,
        tts_per_1k_chars_usd=0.015,
    )
    cost = compute_turn_cost(turn, prices)
    assert cost == 0.016
    assert turn.cost_usd == 0.016


def test_p95_latency_and_cost_per_resolved_call() -> None:
    turns = [
        TurnMetrics(call_id="c1", turn_id=f"t{i}", turn_total_ms=float(i * 100))
        for i in range(1, 21)
    ]
    assert compute_p95_latency_ms(turns) == 1900.0

    c1 = mark_call_resolution("c1", resolved=True)
    c1.total_cost_usd = 0.02
    c2 = mark_call_resolution("c2", resolved=False, escalated=True)
    c2.total_cost_usd = 0.01
    c3: CallSummary = mark_call_resolution("c3", resolved=True)
    c3.total_cost_usd = 0.03

    # Total cost = 0.06 across 2 resolved calls -> 0.03 per resolved call
    assert compute_cost_per_resolved_call([c1, c2, c3]) == 0.03


def test_metrics_store_aggregates_summary() -> None:
    store = MetricsStore()
    prices = PriceTable()
    turn = record_turn_latency(
        "call-a",
        "turn-1",
        stt_ms=150.0,
        llm_ttft_ms=220.0,
        tts_ttfb_ms=190.0,
        e2e_first_audio_ms=340.0,
        turn_total_ms=650.0,
    )
    turn.tts_chars = 100
    store.add_turn(turn, prices)
    store.set_resolution("call-a", resolved=True)

    summary = store.summary()
    assert summary["total_calls"] == 1
    assert summary["resolved_calls"] == 1
    assert summary["p50_first_audio_ms"] == 340.0
    assert summary["p95_turn_latency_ms"] == 650.0
    assert summary["cost_per_resolved_call_usd"] > 0.0
