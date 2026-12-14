"""FastAPI + same-origin dashboard. Synthetic demo only, not a bank service."""
from functools import lru_cache
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from .config import Settings
from .observability import get_langsmith_rows, summarize
from .schemas import ChatRequest, ChatResponse
from .service import SupportService

app = FastAPI(
    title="Fintech Support Agent | Synthetic Demo", version="1.0.0",
    description="Read-only demonstration; never use this for real banking or personal data.",
)


@lru_cache

def service() -> SupportService:
    return SupportService(Settings.from_env())


@app.get("/health")
def health():
    return {"status": "ok", "demo_data_only": True, "agent_mode": service().settings.agent_mode}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    if request.simulate_timeout and not service().settings.enable_fault_demo:
        raise HTTPException(403, detail="Fault simulation disabled")
    return service().chat(request)


@app.get("/api/metrics")
def metrics(source: str = Query(default="local", pattern="^(local|langsmith)$")):
    agent = service()
    if source == "langsmith":
        try:
            rows = get_langsmith_rows(agent.settings.langsmith_project)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"LangSmith unavailable: {type(exc).__name__}") from exc
    else:
        rows = agent.store.tail(1000)
    return summarize(rows, source)


@app.get("/api/traces")
def traces(limit: int = Query(default=30, ge=1, le=100)):
    return {"traces": list(reversed(service().store.tail(limit)))}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard():
    return (Path(__file__).parent / "static" / "dashboard.html").read_text(encoding="utf-8")


@app.get("/", response_class=HTMLResponse)
def homepage():
    return dashboard()
