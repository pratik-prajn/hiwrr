import pytest
from fintech_agent.config import Settings
from fintech_agent.llm import Completion, RetryPolicy, UpstreamFailure
from fintech_agent.observability import summarize, JsonlStore
from fintech_agent.schemas import ChatRequest
from fintech_agent.service import SupportService


class Transient(Exception):
    pass


def test_retry_bounded_and_backoff():
    attempted = []
    slept = []
    def fail():
        attempted.append(1)
        raise Transient("timeout")
    with pytest.raises(UpstreamFailure):
        RetryPolicy(2, sleep=slept.append).execute(fail, (Transient,))
    assert len(attempted) == 3
    assert slept == [0.15, 0.3]


def test_retry_recovers():
    attempted = []
    def flaky():
        attempted.append(1)
        if len(attempted) < 3:
            raise Transient("temporary")
        return Completion("done", "mock-model", 2, 1, None)
    response = RetryPolicy(2, sleep=lambda _: None).execute(flaky, (Transient,))
    assert response.text == "done"
    assert len(attempted) == 3


def test_unexpected_errors_are_not_silenced(agent, monkeypatch):
    def broken(*args, **kwargs):
        raise KeyError("developer bug")
    monkeypatch.setattr("fintech_agent.service.trace_pipeline", broken)
    with pytest.raises(KeyError):
        agent.chat(ChatRequest(message="My card was lost"))


def test_recovery_when_model_fails(tmp_path):
    class BrokenModel:
        def synthesize(self, message, evidence):
            raise UpstreamFailure("upstream_exhausted")
    service = SupportService(Settings(agent_mode="offline", log_path=tmp_path / "log.jsonl"), synthesizer=BrokenModel())
    response = service.chat(ChatRequest(message="How to check a refund?"))
    assert response.status == "degraded"
    assert response.error_code == "upstream_unavailable"
    assert response.guardrail_status == "fallback"
    assert "No action" in response.answer
    assert service.store.tail()[-1]["status"] == "degraded"


def test_fault_injection_requires_flag(agent):
    result = agent.chat(ChatRequest(message="My payment failed", simulate_timeout=True))
    assert result.status == "ok"


def test_fault_injection_demo_fallback(tmp_path):
    service = SupportService(Settings(log_path=tmp_path / "log.jsonl", enable_fault_demo=True))
    result = service.chat(ChatRequest(message="My payment failed", simulate_timeout=True))
    assert result.status == "degraded"
    assert result.error_code == "upstream_unavailable"


def test_metrics_percentiles_and_unknown_cost():
    rows = [
        {"latency_ms": 100, "status": "ok", "route": "cards", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0},
        {"latency_ms": 200, "status": "degraded", "route": "payments", "input_tokens": 10, "output_tokens": 5, "cost_usd": None},
        {"latency_ms": 400, "status": "ok", "route": "cards", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0},
    ]
    metrics = summarize(rows)
    assert metrics["p95_latency_ms"] == 400
    assert metrics["p50_latency_ms"] == 200
    assert metrics["success_rate_pct"] == 66.7
    assert metrics["unknown_cost_runs"] == 1
    assert metrics["routes"] == {"cards": 2, "payments": 1}


def test_jsonl_tolerates_corrupt_last_row(tmp_path):
    store = JsonlStore(tmp_path / "lines.jsonl")
    store.append({"request_id": "okay"})
    with store.path.open("a") as f:
        f.write('{"broken":')
    assert store.tail() == [{"request_id": "okay"}]
