"""DeepEval's deterministic JSON schema metric; runs without a judge model.

Install optional dependency: pip install -e '.[eval]'
Requires no API key or LLM-as-judge calls; deliberately separate from the
41-case task-specific harness (which scores routing, tools, citations, etc.).
"""
import json
from .config import ROOT, Settings
from .evaluation import load_cases
from .schemas import ChatRequest, ChatResponse
from .service import SupportService


def main():
    try:
        from deepeval.metrics import JsonCorrectnessMetric
        from deepeval.test_case import LLMTestCase
    except ImportError as exc:
        raise SystemExit("Install DeepEval first: pip install -e '.[eval]'") from exc
    agent = SupportService(Settings(agent_mode="offline", log_path=ROOT / "logs" / "deepeval.jsonl"))
    failures = []
    cases = load_cases()
    for case in cases:
        result = agent.chat(ChatRequest(message=case["message"], customer_id=case["customer_id"]))
        metric = JsonCorrectnessMetric(expected_schema=ChatResponse, include_reason=False)
        test_case = LLMTestCase(input=case["message"], actual_output=json.dumps(result.model_dump()))
        metric.measure(test_case)
        if metric.score != 1.0:
            failures.append(case["id"])
    print(f"DeepEval JsonCorrectnessMetric: {len(cases)-len(failures)}/{len(cases)} schema-valid")
    if failures:
        print("Failed cases:", failures)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
