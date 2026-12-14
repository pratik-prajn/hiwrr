"""Settings are explicit and injected: never commit, log, or print API credentials."""
from dataclasses import dataclass, field
import os
from pathlib import Path

def _project_root() -> Path:
    """Resolve data files in editable installs AND inside Docker site-packages."""
    candidates = [
        Path(os.environ["FINTECH_DATA_ROOT"]) if os.getenv("FINTECH_DATA_ROOT") else None,
        Path.cwd(),
        Path(__file__).resolve().parents[2],
    ]
    for path in candidates:
        if path is not None and (path / "kb" / "articles.json").is_file():
            return path
    raise RuntimeError("Cannot locate kb/articles.json; run inside the repo or set FINTECH_DATA_ROOT")


ROOT = _project_root()


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


def _price(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else None


@dataclass(frozen=True)
class Settings:
    agent_mode: str = "offline"
    log_path: Path = field(default_factory=lambda: ROOT / "logs" / "requests.jsonl")
    pii_mode: str = "regex"
    enable_guardrails_ai: bool = False
    enable_fault_demo: bool = False
    openai_model: str = "gpt-4.1-mini"
    llm_timeout_seconds: float = 8.0
    llm_max_retries: int = 2
    input_price_per_million: float | None = None
    output_price_per_million: float | None = None
    langsmith_project: str = "fintech-support-demo"

    @classmethod
    def from_env(cls) -> "Settings":
        path = Path(os.getenv("LOG_PATH", "logs/requests.jsonl"))
        if not path.is_absolute():
            path = ROOT / path
        mode = os.getenv("AGENT_MODE", "offline").strip().lower()
        if mode not in {"offline", "openai"}:
            raise ValueError("AGENT_MODE must be 'offline' or 'openai'")
        pii_mode = os.getenv("PII_MODE", "regex").strip().lower()
        if pii_mode not in {"regex", "presidio"}:
            raise ValueError("PII_MODE must be 'regex' or 'presidio'")
        return cls(
            agent_mode=mode,
            log_path=path,
            pii_mode=pii_mode,
            enable_guardrails_ai=_bool("ENABLE_GUARDRAILS_AI"),
            enable_fault_demo=_bool("ENABLE_FAULT_DEMO"),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
            llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "8")),
            llm_max_retries=max(0, min(3, int(os.getenv("LLM_MAX_RETRIES", "2")))),
            input_price_per_million=_price("OPENAI_INPUT_USD_PER_1M"),
            output_price_per_million=_price("OPENAI_OUTPUT_USD_PER_1M"),
            langsmith_project=os.getenv("LANGSMITH_PROJECT", "fintech-support-demo"),
        )
