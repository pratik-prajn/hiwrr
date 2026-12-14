"""Privacy-aware JSONL logs, aggregate metrics and optional LangSmith tracing."""
from __future__ import annotations
import functools
import json
import os
from pathlib import Path
import statistics
import threading
from typing import Any, Callable
from datetime import datetime, timezone

_WRITE_LOCK = threading.Lock()


def traced(name: str, run_type: str = "chain") -> Callable:
    """Only sanitized inputs may ever be passed into decorated functions."""
    try:
        from langsmith import traceable
        return traceable(name=name, run_type=run_type)
    except ImportError:
        def identity(fn):
            @functools.wraps(fn)
            def inner(*args, **kwargs):
                return fn(*args, **kwargs)
            return inner
        return identity


@traced("supervisor_route", "chain")
def trace_route(redacted_message: str) -> str:
    from .supervisor import Supervisor
    return Supervisor().route(redacted_message)


@traced("specialist_answer", "chain")
def trace_specialist(route: str, redacted_message: str, synthetic_demo_id: str | None) -> dict:
    from .knowledge import KnowledgeBase
    from .tools import DemoTools
    from .specialists import Specialist
    result = Specialist(route, DemoTools(KnowledgeBase())).handle(redacted_message, synthetic_demo_id)
    return {"answer": result.answer, "citations": result.citations,
            "tools": [t.model_dump() for t in result.tools]}


@traced("support_pipeline", "chain")
def trace_pipeline(redacted_message: str, synthetic_demo_id: str | None) -> dict:
    route = trace_route(redacted_message)
    if route in ("refusal", "out_of_scope"):
        return {"route": route, "answer": "", "citations": [], "tools": []}
    result = trace_specialist(route, redacted_message, synthetic_demo_id)
    return {"route": route, **result}


@traced("model_synthesis", "llm")
def trace_synthesis(synthesizer, redacted_message: str, approved_evidence: str) -> dict:
    completion = synthesizer.synthesize(redacted_message, approved_evidence)
    return {"text": completion.text, "model": completion.model,
            "input_tokens": completion.input_tokens, "output_tokens": completion.output_tokens,
            "cost_usd": completion.cost_usd,
            "usage_metadata": {"input_tokens": completion.input_tokens,
                               "output_tokens": completion.output_tokens,
                               "total_tokens": completion.input_tokens + completion.output_tokens}}


class JsonlStore:
    def __init__(self, path: Path):
        self.path = Path(path)

    def append(self, entry: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _WRITE_LOCK:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=True, separators=(",", ":")) + "\n")

    def tail(self, limit: int = 1000) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8") as file:
            lines = file.readlines()[-min(limit, 5000):]
        result = []
        for line in lines:
            try:
                result.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # A torn record is excluded; it is never treated as successful.
        return result


def _pct(xs: list[float], fraction: float) -> float:
    if not xs:
        return 0.0
    sorted_xs = sorted(xs)
    index = max(0, min(len(sorted_xs) - 1, int((len(sorted_xs) - 1) * fraction + 0.9999)))
    return round(sorted_xs[index], 2)


def summarize(rows: list[dict], source: str = "local") -> dict:
    times = [float(x.get("latency_ms") or 0) for x in rows]
    known_costs = [float(x["cost_usd"]) for x in rows if x.get("cost_usd") is not None]
    route_counts: dict[str, int] = {}
    for x in rows:
        label = x.get("route") or "unspecified"
        route_counts[label] = route_counts.get(label, 0) + 1
    return {
        "source": source, "requests": len(rows),
        "success_rate_pct": round(100 * sum(x.get("status") == "ok" for x in rows) / len(rows), 1) if rows else 0,
        "p50_latency_ms": _pct(times, .50),
        "p95_latency_ms": _pct(times, .95),
        "mean_latency_ms": round(statistics.mean(times), 2) if times else 0,
        "input_tokens": sum(int(x.get("input_tokens") or 0) for x in rows),
        "output_tokens": sum(int(x.get("output_tokens") or 0) for x in rows),
        "known_cost_usd": round(sum(known_costs), 8),
        "unknown_cost_runs": len(rows) - len(known_costs),
        "routes": route_counts,
        "recent": list(reversed(rows[-25:])),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def get_langsmith_rows(project: str, limit: int = 150) -> list[dict]:
    if not os.getenv("LANGSMITH_API_KEY"):
        raise RuntimeError("LANGSMITH_API_KEY not configured")
    try:
        from langsmith import Client
    except ImportError as exc:
        raise RuntimeError("Install pip install -e '.[llm]' first") from exc
    client = Client()
    result = []
    # list_runs is a supported SDK method in 2026 (deprecated, planned migration).
    for run in client.list_runs(project_name=project, is_root=True, limit=limit):
        latency = 0.0
        if run.end_time and run.start_time:
            latency = max(0, (run.end_time - run.start_time).total_seconds() * 1000)
        extras = getattr(run, "extra", None) or {}
        metadata = extras.get("metadata", {}) if isinstance(extras, dict) else {}
        result.append({
            "created_at": run.start_time.isoformat() if run.start_time else "",
            "request_id": str(run.id), "route": metadata.get("route", "unspecified"),
            "status": "degraded" if getattr(run, "error", None) else "ok",
            "model": metadata.get("model", "langsmith-trace"),
            "latency_ms": round(latency, 2),
            "input_tokens": int(getattr(run, "prompt_tokens", 0) or 0),
            "output_tokens": int(getattr(run, "completion_tokens", 0) or 0),
            "cost_usd": getattr(run, "total_cost", None),
            "tool_calls": [], "pii_redacted": None,
        })
    return result
