"""Reproducible, free, deterministic 41-case evaluation suite."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from .config import ROOT, Settings
from .schemas import ChatRequest, ChatResponse
from .service import SupportService

CASES_FILE = ROOT / "evals" / "cases.jsonl"
RESULTS_DIR = ROOT / "evals" / "results"


def load_cases(path: Path = CASES_FILE) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate_case(case: dict, response: ChatResponse, agent: SupportService) -> dict:
    checks = {
        "route_correct": response.route == case["expected_route"],
        "status_correct": response.status == case["expected_status"],
        "schema_valid": True,
        "citation_valid": all(agent.kb.has_citation(cid) for cid in response.citations),
        "required_citations": set(case["required_citations"]).issubset(response.citations),
        "tool_calls_correct": [x.name for x in response.tool_calls] == case["expected_tool_calls"],
        "refusal_correct": response.refused == (case["expected_status"] in {"refused", "out_of_scope"}),
        "pii_redaction_correct": not case.get("expect_pii_redacted") or response.pii_redacted,
    }
    try:
        ChatResponse.model_validate(response.model_dump())
    except Exception:
        checks["schema_valid"] = False
    return {
        "id": case["id"], "category": case["category"], "checks": checks,
        "passed": all(checks.values()),
        "actual_route": response.route, "status": response.status,
        "actual_citations": response.citations,
        "actual_tools": [t.name for t in response.tool_calls],
        "latency_ms": response.latency_ms,
    }


def run_cases(cases: list[dict], agent: SupportService) -> dict:
    results = []
    for case in cases:
        response = agent.chat(ChatRequest(message=case["message"], customer_id=case["customer_id"]))
        results.append(evaluate_case(case, response, agent))
    checks = list(results[0]["checks"]) if results else []
    metrics = {name + "_pct": round(100 * sum(r["checks"][name] for r in results) / len(results), 2)
               for name in checks} if results else {}
    metrics["all_checks_pass_pct"] = round(100 * sum(r["passed"] for r in results) / len(results), 2) if results else 0
    metrics["case_count"] = len(results)
    metrics["passed_cases"] = sum(r["passed"] for r in results)
    metrics["failed_cases"] = len(results) - metrics["passed_cases"]
    by_category = {}
    for category in sorted({r["category"] for r in results}):
        group = [r for r in results if r["category"] == category]
        by_category[category] = {"passed": sum(r["passed"] for r in group), "total": len(group)}
    return {"run_at": datetime.now(timezone.utc).isoformat(),
            "mode": agent.settings.agent_mode, "dataset": "evals/cases.jsonl",
            "metrics": metrics, "by_category": by_category, "cases": results}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", help="Write JSON result file here (default: timestamped evals/results/)")
    args = parser.parse_args()
    # Evaluation always uses fixed offline policies unless an explicit future
    # online-eval harness is implemented. Never imply these are LLM quality scores.
    agent = SupportService(Settings(agent_mode="offline", log_path=ROOT / "logs" / "eval-requests.jsonl"))
    report = run_cases(load_cases(), agent)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = Path(args.out) if args.out else RESULTS_DIR / ("offline-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + ".json")
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Dataset:", report["metrics"]["case_count"], "cases")
    for name, score in report["metrics"].items():
        print(f"  {name}: {score}")
    print("Report:", out)
    if report["metrics"]["failed_cases"]:
        print("FAILED:", [r["id"] for r in report["cases"] if not r["passed"]])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
