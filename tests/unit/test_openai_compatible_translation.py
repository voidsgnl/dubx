import io
import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from engines.translation import openai_compatible


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


def test_openai_compatible_provider_sends_dialogue_and_normalizes_result(monkeypatch):
    captured = {}

    def fake_urlopen(request: Request, timeout: float):
        captured["url"] = request.full_url
        captured["headers"] = request.headers
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        return FakeResponse({
            "choices": [{"message": {"content": json.dumps({"translated_text": "Bonjour."})}}]
        })

    monkeypatch.setattr(openai_compatible, "urlopen", fake_urlopen)
    provider = openai_compatible.OpenAICompatibleTranslationProvider(
        api_key="test-secret", base_url="https://example.test/v1", model="test-model"
    )

    result = provider.translate("Hello.", source_language="en", target_language="fr")

    assert result == "Bonjour."
    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert captured["body"]["model"] == "test-model"
    assert "Hello." in captured["body"]["messages"][1]["content"]


def test_openai_compatible_provider_requires_credentials():
    provider = openai_compatible.OpenAICompatibleTranslationProvider(api_key="")

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        provider.translate("Hello.", source_language="en", target_language="fr")


def test_openai_compatible_provider_handles_authentication_failure(monkeypatch):
    def fail(*_args, **_kwargs):
        raise HTTPError("https://example.test", 401, "Unauthorized", {}, io.BytesIO(b"secret"))

    monkeypatch.setattr(openai_compatible, "urlopen", fail)
    provider = openai_compatible.OpenAICompatibleTranslationProvider(api_key="test-secret")

    with pytest.raises(RuntimeError, match="rejected"):
        provider.translate("Hello.", source_language="en", target_language="fr")


def test_openai_compatible_provider_rejects_invalid_response(monkeypatch):
    monkeypatch.setattr(
        openai_compatible,
        "urlopen",
        lambda *_args, **_kwargs: FakeResponse({"choices": []}),
    )
    provider = openai_compatible.OpenAICompatibleTranslationProvider(api_key="test-secret")

    with pytest.raises(RuntimeError, match="invalid translation payload"):
        provider.translate("Hello.", source_language="en", target_language="fr")
