from fastapi.testclient import TestClient

from apps.api.main import app


def test_provider_readiness_reports_selected_providers_without_exposing_credentials(monkeypatch):
    monkeypatch.setenv("DUBX_SPEECH_PROVIDER", "openai-compatible")
    monkeypatch.setenv("DUBX_TRANSLATION_PROVIDER", "openai-compatible")
    monkeypatch.setenv("DUBX_TTS_PROVIDER", "openai-compatible")
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-return-this")
    monkeypatch.setenv("DUBX_TTS_VOICES", "coral,alloy")

    response = TestClient(app).get("/api/v1/providers/readiness")

    assert response.status_code == 200
    body = response.json()
    assert body["providers"]["speech"]["selected"] == "openai-compatible"
    assert body["providers"]["translation"]["selected"] == "openai-compatible"
    assert body["providers"]["text_to_speech"]["selected"] == "openai-compatible"
    assert body["providers"]["adaptation"]["selected"] == "openai-compatible"
    assert body["providers"]["speech"]["options"][0]["status"] == "configured"
    assert body["providers"]["text_to_speech"]["options"][0]["status"] == "configured"
    assert "do-not-return-this" not in response.text
    assert body["checks"] == {
        "credentials_exposed": False,
        "live_provider_requests_made": False,
    }


def test_provider_readiness_reports_missing_hosted_credentials(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("DUBX_SPEECH_PROVIDER", "openai-compatible")
    monkeypatch.setenv("DUBX_TRANSLATION_PROVIDER", "openai-compatible")
    monkeypatch.setenv("DUBX_TTS_PROVIDER", "openai-compatible")

    response = TestClient(app).get("/api/v1/providers/readiness")

    assert response.status_code == 200
    body = response.json()
    assert body["providers"]["speech"]["options"][0]["status"] == "needs_credentials"
    assert body["providers"]["translation"]["options"][0]["status"] == "needs_credentials"
    assert body["providers"]["text_to_speech"]["options"][0]["status"] == "needs_credentials"
    assert body["providers"]["adaptation"]["options"][0]["status"] == "needs_credentials"
