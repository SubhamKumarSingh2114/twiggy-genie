from evaluation.models import EvaluationSummary, IntentResult


def compute_metrics(
    results: list[IntentResult],
    environment: dict | None = None,
) -> EvaluationSummary:
    total = len(results)
    passed = sum(1 for r in results if r.status == "passed")
    failed = sum(1 for r in results if r.status == "failed")
    errors = sum(1 for r in results if r.status == "error")

    success_rate = round((passed / total) * 100, 2) if total > 0 else 0.0
    avg_tools = round(sum(r.mcp_tool_calls for r in results) / total, 2) if total > 0 else 0.0
    total_latency = round(sum(r.latency_ms for r in results), 2)
    avg_latency = round(total_latency / total, 2) if total > 0 else 0.0

    token_vals = [r.estimated_tokens for r in results if r.estimated_tokens is not None]
    cost_vals = [r.estimated_cost_usd for r in results if r.estimated_cost_usd is not None]

    return EvaluationSummary(
        total_intents=total,
        passed_intents=passed,
        failed_intents=failed,
        error_count=errors,
        success_rate=success_rate,
        avg_tool_calls=avg_tools,
        avg_latency_ms=avg_latency,
        total_latency_ms=total_latency,
        total_estimated_tokens=sum(token_vals) if token_vals else None,
        total_estimated_cost_usd=round(sum(cost_vals), 6) if cost_vals else None,
        environment=environment or {},
        results=results,
    )
