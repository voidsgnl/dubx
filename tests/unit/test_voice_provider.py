def test_openai_compatible_voice_provider_posts_and_validates_wav(tmp_path, monkeypatch):
    import json
    from urllib.request import Request

    captured = {}

    def fake_urlopen(request, timeout):
        assert isinstance(request, Request)
        captured["url"] = request.full_url
        captured["headers"] = request.headers
        captured["body"] = json.loads(request.data)
        captured["timeout"] = timeout
        return FakeResponse(make_wav_bytes())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    output = tmp_path / "hosted.wav"
    provider = OpenAICompatibleVoiceProvider(
        api_key="test-secret", base_url="https://example.test/v1", model="tts-test"
    )
    metadata = provider.synthesize(
        "Bonjour.", voice_id="coral", output_path=output, speaking_rate=1.1
    )

    assert captured["url"] == "https://example.test/v1/audio/speech"
    assert captured["body"] == {
        "model": "tts-test", "voice": "coral", "input": "Bonjour.",
        "response_format": "wav", "speed": 1.1,
    }
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert metadata["duration_seconds"] == 0.1
    assert metadata["model"] == "tts-test"
    assert output.is_file()


def test_openai_compatible_voice_provider_requires_api_key(tmp_path):
    provider = OpenAICompatibleVoiceProvider(api_key="")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        provider.synthesize("Hello.", voice_id="alloy", output_path=tmp_path / "x.wav")


def test_openai_compatible_voice_provider_rejects_invalid_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "urllib.request.urlopen", lambda *args, **kwargs: FakeResponse(b"not-wav")
    )
    provider = OpenAICompatibleVoiceProvider(api_key="test")
    with pytest.raises(RuntimeError, match="valid WAV"):
        provider.synthesize("Hello.", voice_id="alloy", output_path=tmp_path / "bad.wav")
    assert not (tmp_path / "bad.wav").exists()
