from datetime import datetime, timezone
from pathlib import Path
from evaluation.models import EvaluationSummary


def save_reports(summary: EvaluationSummary, output_dir: Path | None = None) -> tuple[Path, Path]:
    if output_dir is None:
        output_dir = Path(__file__).resolve().parent / "results"
    output_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    json_path = output_dir / f"eval_{ts}.json"
    md_path = output_dir / f"eval_{ts}.md"

    json_path.write_text(summary.model_dump_json(indent=2), encoding="utf-8")

    lines = [
        "# Twiggy Genie Evaluation Report",
        "",
        f"- **Timestamp (UTC)**: {ts}",
        f"- **Total Intents Executed**: {summary.total_intents}",
        f"- **Passed**: {summary.passed_intents}",
        f"- **Failed**: {summary.failed_intents}",
        f"- **Errors**: {summary.error_count}",
        f"- **Success Rate**: {summary.success_rate}%",
        f"- **Average MCP Tool Calls**: {summary.avg_tool_calls}",
        f"- **Average Latency**: {summary.avg_latency_ms} ms",
        f"- **Total Latency**: {summary.total_latency_ms} ms",
        f"- **Estimated Tokens**: {summary.total_estimated_tokens if summary.total_estimated_tokens is not None else 'Not measured'}",
        f"- **Estimated Cost (USD)**: {summary.total_estimated_cost_usd if summary.total_estimated_cost_usd is not None else 'Not measured'}",
        "",
        "## Per-Intent Outcomes",
        "",
        "| ID | Status | Tool Calls | Latency (ms) | Failure Reason |",
        "| :---: | :--- | :---: | :---: | :--- |",
    ]
    for r in summary.results:
        reason = (r.failure_reason or "").replace("|", "\\|")
        lines.append(f"| {r.intent_id} | {r.status} | {r.mcp_tool_calls} | {r.latency_ms} | {reason} |")

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, md_path
