"""Optional API synthesis, with bounded retries and explicit failure handling.

A model may only paraphrase a retrieved synthetic policy. Citations remain
server-owned and are never accepted from model-generated text.
"""
from dataclasses import dataclass
import time
from collections.abc import Callable
from .config import Settings


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float | None


class UpstreamFailure(RuntimeError):
    pass


class RetryPolicy:
    def __init__(self, retries: int = 2, sleep: Callable[[float], None] = time.sleep):
        self.retries = max(0, min(retries, 3))
        self.sleep = sleep

    def execute(self, work: Callable[[], Completion], transient: tuple[type[Exception], ...]) -> Completion:
        for attempt in range(self.retries + 1):
            try:
                return work()
            except transient as exc:
                if attempt == self.retries:
                    raise UpstreamFailure("upstream_exhausted") from exc
                self.sleep(0.15 * (2 ** attempt))
        raise AssertionError("unreachable")


class OpenAISynthesizer:
    def __init__(self, settings: Settings):
        if settings.agent_mode != "openai":
            raise ValueError("OpenAISynthesizer requires AGENT_MODE=openai")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install pip install -e '.[llm]' for online mode") from exc
        import os
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY required when AGENT_MODE=openai")
        self.settings = settings
        self.client = OpenAI(timeout=settings.llm_timeout_seconds, max_retries=0)

    def synthesize(self, message: str, evidence: str) -> Completion:
        from openai import APIConnectionError, APITimeoutError, RateLimitError, APIStatusError

        def call() -> Completion:
            response = self.client.responses.create(
                model=self.settings.openai_model,
                store=False,
                max_output_tokens=350,
                instructions=(
                    "You are a fintech demo support specialist. Use ONLY the cited evidence "
                    "given by the application. Never invent bank policies, financial data, "
                    "fees, deadlines or actions. Never request a PIN, OTP, CVV, password or "
                    "identification document. Reply in plain English in under 120 words. "
                    "If the evidence is insufficient, state the limitation. "
                    "Do not include new citations: the server attaches approved citations."
                ),
                input=f"Sanitized user request: {message}\nApproved evidence: {evidence}",
            )
            text = (response.output_text or "").strip()
            if not text:
                raise UpstreamFailure("empty_model_response")
            use = response.usage
            input_tokens = int(use.input_tokens or 0) if use else 0
            output_tokens = int(use.output_tokens or 0) if use else 0
            s = self.settings
            if s.input_price_per_million is not None and s.output_price_per_million is not None:
                cost = round((input_tokens * s.input_price_per_million +
                              output_tokens * s.output_price_per_million) / 1_000_000, 8)
            else:
                cost = None
            return Completion(text, s.openai_model, input_tokens, output_tokens, cost)

        # Rate limits, network failures, timeouts and server errors are retryable.
        class RetryableStatus(Exception):
            pass

        def guarded_call() -> Completion:
            try:
                return call()
            except APIStatusError as exc:
                if exc.status_code >= 500:
                    raise RetryableStatus("server_error") from exc
                raise UpstreamFailure("upstream_nonretryable") from exc

        return RetryPolicy(self.settings.llm_max_retries).execute(
            guarded_call, (APIConnectionError, APITimeoutError, RateLimitError, RetryableStatus)
        )
