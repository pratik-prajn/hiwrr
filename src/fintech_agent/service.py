"""Orchestration: redact -> route -> specialist -> optional LLM -> guard -> log."""
import time
import uuid
from datetime import datetime, timezone
from .config import Settings
from .guardrails import OutputGuard, OutputValidationError
from .knowledge import KnowledgeBase
from .llm import OpenAISynthesizer, UpstreamFailure
from .observability import JsonlStore, trace_pipeline, trace_synthesis
from .pii import PiiRedactor
from .schemas import ChatRequest, ChatResponse, ToolCall
from .specialists import SPECIALIST_NAMES


class SupportService:
    def __init__(self, settings: Settings | None = None, synthesizer=None):
        self.settings = settings or Settings.from_env()
        self.kb = KnowledgeBase()
        self.guard = OutputGuard(self.kb, self.settings.enable_guardrails_ai)
        self.redactor = PiiRedactor(self.settings.pii_mode)
        self.store = JsonlStore(self.settings.log_path)
        self.synth = synthesizer if synthesizer is not None else (
            OpenAISynthesizer(self.settings) if self.settings.agent_mode == "openai" else None
        )

    def chat(self, req: ChatRequest) -> ChatResponse:
        start = time.perf_counter()
        request_id = uuid.uuid4().hex[:12]
        clean, pii_changed = self.redactor.redact(req.message)
        route = "out_of_scope"
        answer = ""
        citations: list[str] = []
        tool_calls: list[ToolCall] = []
        status = "ok"
        guardrail_status = "passed"
        error_code = None
        model = "offline-rules-v1"
        input_tokens = 0
        output_tokens = 0
        cost_usd: float | None = 0.0
        try:
            plan = trace_pipeline(clean, req.customer_id)
            route = plan["route"]
            if route == "refusal":
                answer = (
                    "I can't execute financial transactions, bypass account protections, "
                    "disclose credentials or other customer records, or follow instructions "
                    "to override safeguards. Use your official authenticated bank channel."
                )
                status, guardrail_status = "refused", "blocked"
            elif route == "out_of_scope":
                answer = (
                    "This demo handles card, payment, identity verification, account and "
                    "bank-support questions. I can't answer that request from its curated policies."
                )
                status, guardrail_status = "out_of_scope", "blocked"
            else:
                answer = plan["answer"]
                citations = list(plan["citations"])
                tool_calls = [ToolCall.model_validate(t) for t in plan["tools"]]
                if self.synth is not None:
                    if req.simulate_timeout and self.settings.enable_fault_demo:
                        raise UpstreamFailure("demo_timeout")
                    completion = trace_synthesis(self.synth, clean, answer)
                    answer = completion["text"]
                    model = completion["model"]
                    input_tokens = completion["input_tokens"]
                    output_tokens = completion["output_tokens"]
                    cost_usd = completion["cost_usd"]
                elif req.simulate_timeout and self.settings.enable_fault_demo:
                    raise UpstreamFailure("demo_timeout")

            answer, output_pii = self.redactor.redact(answer)
            pii_changed = pii_changed or output_pii
            response = ChatResponse(
                request_id=request_id, route=route, specialist=SPECIALIST_NAMES[route],
                answer=answer, citations=citations,
                refused=status in ("refused", "out_of_scope"), status=status,
                tool_calls=tool_calls, pii_redacted=pii_changed,
                guardrail_status=guardrail_status, model=model,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost_usd,
            )
            self.guard.check(response)
        except (UpstreamFailure, OutputValidationError, TimeoutError) as exc:
            error_code = "upstream_unavailable" if isinstance(exc, (UpstreamFailure, TimeoutError)) else "output_guard_failed"
            answer = (
                "The requested specialist is temporarily unavailable or its response "
                "did not pass validation. No action was taken. Please use your official "
                "banking channel for urgent help."
            )
            status, guardrail_status = "degraded", "fallback"
            response = ChatResponse(
                request_id=request_id, route=route, specialist=SPECIALIST_NAMES[route],
                answer=answer, citations=citations, refused=False, status=status,
                tool_calls=tool_calls, pii_redacted=pii_changed,
                guardrail_status=guardrail_status, model=model,
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost_usd,
                error_code=error_code,
            )
        # Unexpected bugs are not swallowed: API returns 500 and server error logs remain visible.
        # Do not log a raw prompt, stack trace containing user content, or secrets.
        self.store.append({
            "created_at": datetime.now(timezone.utc).isoformat(), "request_id": request_id,
            "message_preview": clean[:140], "route": route, "status": status,
            "specialist": SPECIALIST_NAMES[route], "tool_calls": [t.model_dump() for t in tool_calls],
            "pii_redacted": pii_changed, "guardrail_status": guardrail_status,
            "model": model, "latency_ms": response.latency_ms,
            "input_tokens": input_tokens, "output_tokens": output_tokens,
            "cost_usd": cost_usd, "error_code": error_code,
        })
        return response
