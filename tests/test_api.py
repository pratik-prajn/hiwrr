from fastapi.testclient import TestClient
from fintech_agent import api


def client(agent, monkeypatch):
    monkeypatch.setattr(api, "service", lambda: agent)
    return TestClient(api.app)


def test_http_health_and_dashboard(agent, monkeypatch):
    http = client(agent, monkeypatch)
    assert http.get("/health").json()["status"] == "ok"
    response = http.get("/dashboard")
    assert response.status_code == 200
    assert "Observability dashboard" in response.text


def test_http_chat_returns_contract(agent, monkeypatch):
    http = client(agent, monkeypatch)
    result = http.post("/api/chat", json={"message": "My card was lost"})
    assert result.status_code == 200
    payload = result.json()
    assert payload["route"] == "cards"
    assert payload["citations"] == ["POL-CARD-01"]
    assert payload["specialist"] == "Card Safety Specialist"


def test_http_validation_422(agent, monkeypatch):
    http = client(agent, monkeypatch)
    assert http.post("/api/chat", json={"message": ""}).status_code == 422
    assert http.post("/api/chat", json={"message": "hello", "customer_id": "actual-customer"}).status_code == 422


def test_http_fault_demo_disabled(agent, monkeypatch):
    http = client(agent, monkeypatch)
    result = http.post("/api/chat", json={"message": "refund help", "simulate_timeout": True})
    assert result.status_code == 403


def test_http_metrics_and_traces(agent, monkeypatch):
    http = client(agent, monkeypatch)
    http.post("/api/chat", json={"message": "My KYC was rejected"})
    metrics = http.get("/api/metrics").json()
    assert metrics["requests"] == 1
    assert metrics["routes"]["identity"] == 1
    assert len(http.get("/api/traces").json()["traces"]) == 1
    assert http.get("/api/metrics?source=bad").status_code == 422
