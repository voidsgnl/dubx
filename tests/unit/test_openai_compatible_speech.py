import json
from pathlib import Path
from urllib.request import Request

import pytest

from engines.speech import openai_compatible


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


def test_hosted_speech_provider_normalizes_timestamped_segments(tmp_path, monkeypatch):
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"audio")
    captured = {}

    def fake_urlopen(request: Request, timeout: float):
        captured["url"] = request.full_url
        captured["headers"] = request.headers
        captured["body"] = request.data
        captured["timeout"] = timeout
        return FakeResponse({
            "language": "english",
            "duration": 2.0,
            "text": "Hello there.",
            "segments": [
                {"start": 0.0, "end": 0.8, "text": " Hello "},
                {"start": 1.0, "end": 2.0, "text": " there. "},
                {"start": 1.0, "end": 1.0, "text": "invalid"},
            ],
        })

    monkeypatch.setattr(openai_compatible, "urlopen", fake_urlopen)
    provider = openai_compatible.OpenAICompatibleSpeechProvider(
        api_key="test-secret", base_url="https://example.test/v1"
    )
    result = provider.transcribe(audio, media_id="media-1")

    assert result.language == "en"
    assert result.duration_seconds == 2.0
    assert [item.text for item in result.segments] == ["Hello", "there."]
    assert captured["url"] == "https://example.test/v1/audio/transcriptions"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert b'name="timestamp_granularities[]"' in captured["body"]
    assert b"speech.wav" in captured["body"]


def test_hosted_speech_provider_requires_credentials(tmp_path):
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"audio")
    provider = openai_compatible.OpenAICompatibleSpeechProvider(api_key="")

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        provider.transcribe(audio, media_id="media-1")


def test_hosted_speech_provider_rejects_large_audio(tmp_path):
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"x" * 11)
    provider = openai_compatible.OpenAICompatibleSpeechProvider(
        api_key="test-secret", max_upload_bytes=10
    )

    with pytest.raises(RuntimeError, match="exceeds"):
        provider.transcribe(audio, media_id="media-1")


def test_hosted_speech_provider_rejects_empty_transcript(tmp_path, monkeypatch):
    audio = tmp_path / "speech.wav"
    audio.write_bytes(b"audio")
    monkeypatch.setattr(
        openai_compatible, "urlopen", lambda *_args, **_kwargs: FakeResponse({"text": ""})
    )
    provider = openai_compatible.OpenAICompatibleSpeechProvider(api_key="test-secret")

    with pytest.raises(RuntimeError, match="no usable transcript"):
        provider.transcribe(audio, media_id="media-1")
