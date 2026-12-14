"""Deterministic policy enforcement plus optional Guardrails AI schema check."""
import json
from .knowledge import KnowledgeBase
from .schemas import ChatResponse


class OutputValidationError(ValueError):
    pass


class OutputGuard:
    def __init__(self, kb: KnowledgeBase, enable_guardrails_ai: bool = False):
        self.kb = kb
        self.ai_guard = None
        if enable_guardrails_ai:
            try:
                from guardrails import Guard
                self.ai_guard = Guard.from_pydantic(output_class=ChatResponse)
            except Exception as exc:
                raise RuntimeError("Install pip install -e '.[guardrails]' for Guardrails AI") from exc

    def check(self, response: ChatResponse) -> None:
        try:
            ChatResponse.model_validate(response.model_dump())
        except Exception as exc:
            raise OutputValidationError("response_schema_invalid") from exc
        if not all(self.kb.has_citation(c) for c in response.citations):
            raise OutputValidationError("unknown_citation")
        if response.route in {"refusal", "out_of_scope"}:
            if response.tool_calls or response.citations or not response.refused:
                raise OutputValidationError("unauthorized_tool_or_citation")
        elif not response.citations or not response.tool_calls:
            raise OutputValidationError("missing_grounding")
        if response.refused != (response.status in {"refused", "out_of_scope"}):
            raise OutputValidationError("refusal_state_mismatch")
        if self.ai_guard is not None:
            # Guardrails AI validates the same response schema as Pydantic.
            # Deterministic business checks above remain the authority.
            result = self.ai_guard.parse(json.dumps(response.model_dump()))
            if result.validation_passed is not True:
                raise OutputValidationError("guardrails_ai_failed")
