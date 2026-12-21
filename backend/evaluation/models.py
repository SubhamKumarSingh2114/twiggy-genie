from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class IntentResult(BaseModel):
    intent_id: int
    category: str = "general"
    prompt: str
    expected_outcome: dict[str, Any]
    actual_outcome: dict[str, Any] = Field(default_factory=dict)
    status: Literal["passed", "failed", "error"]
    failure_reason: Optional[str] = None
    mcp_tool_calls: int = 0
    latency_ms: float = 0.0
    estimated_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


class EvaluationSummary(BaseModel):
    total_intents: int
    passed_intents: int
    failed_intents: int
    error_count: int
    success_rate: float
    avg_tool_calls: float
    avg_latency_ms: float
    total_latency_ms: float
    total_estimated_tokens: Optional[int] = None
    total_estimated_cost_usd: Optional[float] = None
    environment: dict[str, Any] = Field(default_factory=dict)
    results: list[IntentResult] = Field(default_factory=list)
