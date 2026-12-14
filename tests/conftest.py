from pathlib import Path
import pytest
from fintech_agent.config import Settings
from fintech_agent.service import SupportService


@pytest.fixture
def agent(tmp_path: Path) -> SupportService:
    return SupportService(Settings(log_path=tmp_path / "test-requests.jsonl"))
