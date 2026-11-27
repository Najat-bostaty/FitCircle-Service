from fastapi.testclient import TestClient
from fitcircle.main import app


def test_live_endpoint_without_key_is_clear(monkeypatch):
    # An explicit empty environment value overrides a developer's local .env.
    monkeypatch.setenv("GROQ_API_KEY", "")
    if hasattr(app.state, "service"):
        del app.state.service
    response = TestClient(app).post("/api/booking-assistant", json={"conversation_id":"x","message":"hello"})
    assert response.status_code == 503
    assert "GROQ_API_KEY" in response.json()["detail"]
