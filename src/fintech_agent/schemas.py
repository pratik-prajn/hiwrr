"""Strict Pydantic contracts: the response schema is part of the evaluation."""
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

Route = Literal["payments", "cards", "identity", "account", "faq", "out_of_scope", "refusal"]
Status = Literal["ok", "refused", "out_of_scope", "degraded"]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=2000)
    customer_id: str | None = Field(default=None, pattern=r"^demo-\d{4}$")
    simulate_timeout: bool = False


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Literal["search_policy", "lookup_demo_transaction", "lookup_demo_card"]
    success: bool
    detail: str = Field(max_length=180)


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    route: Route
    specialist: str
    answer: str = Field(min_length=10, max_length=4000)
    citations: list[str]
    refused: bool
    status: Status
    tool_calls: list[ToolCall]
    pii_redacted: bool
    guardrail_status: Literal["passed", "blocked", "fallback"]
    model: str
    latency_ms: float = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    error_code: str | None = None
