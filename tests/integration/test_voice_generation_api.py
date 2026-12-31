import json
import uuid
import wave
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app
from engines.voice import service


def test_voice_generation_api_creates_per_segment_artifacts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    voice_root = tmp_path / "voices"
    voice_root.mkdir()
    (voice_root / "voice-a.onnx").write_bytes(b"model")
    (voice_root / "voice-a.onnx.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("DUBX_PIPER_VOICES", str(voice_root))

    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    translations = project / "artifacts" / "translations"
    translations.mkdir(parents=True)
    translation_id = str(uuid.uuid4())
    (translations / f"{translation_id}.json").write_text(
        json.dumps(
            {
                "media_id": media_id,
                "source_transcript_id": str(uuid.uuid4()),
                "source_language": "en",
                "target_language": "fr",
                "provider": "test",
                "segments": [
                    {
                        "source_segment_index": 0,
                        "start": 0.0,
                        "end": 1.0,
                        "source_text": "Hello.",
                        "translated_text": "Bonjour.",
                        "speaker_id": "speaker_001",
                    }
                ],
                "translation_id": translation_id,
                "parent_id": None,
                "created_at": "now",
            }
        ),
        encoding="utf-8",
    )

    class FakeProvider:
        name = "fake-piper"

        def synthesize(self, text, *, voice_model, output_path, speaking_rate=1.0):
            with wave.open(str(output_path), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(b"\x00\x00" * 800)
            return {
                "duration_seconds": 0.05,
                "sample_rate": 16000,
                "channels": 1,
                "sample_width_bytes": 2,
                "size_bytes": output_path.stat().st_size,
                "speaking_rate": speaking_rate,
                "length_scale": round(1.0 / speaking_rate, 4),
            }

    monkeypatch.setattr(service, "_get_provider", lambda: FakeProvider())
    catalog = TestClient(app).get("/api/v1/media/voice-models")
    assert catalog.status_code == 200
    assert catalog.json() == [{"voice_id": "voice-a"}]

    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/translations/{translation_id}/voices",
        json={
            "assignments": [{"speaker_id": "speaker_001", "voice_id": "voice-a"}],
            "pronunciation_overrides": {"Bonjour": "bon-ZHOOR"},
            "default_delivery": {"emotion": "neutral", "delivery": "calm"},
            "speaker_delivery_overrides": {
                "speaker_001": {"emotion": "happy", "delivery": "firm"}
            },
            "segment_delivery_overrides": {
                "0": {"emotion": "sad", "delivery": "soft", "speaking_rate": 0.9}
            },
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["segments"][0]["voice_id"] == "voice-a"
    assert body["segments"][0]["synthesis_text"] == "bon-ZHOOR."
    assert body["pronunciation_overrides"] == {"Bonjour": "bon-ZHOOR"}
    assert body["segments"][0]["delivery_instruction"]["emotion"] == "sad"
    assert body["segments"][0]["delivery_instruction"]["delivery"] == "soft"
    assert (
        body["segments"][0]["delivery_application"]
        == "speaking_rate_applied_emotion_delivery_metadata_only"
    )
    assert body["segments"][0]["speaking_rate"] == 0.9
    assert body["segments"][0]["length_scale"] == 1.1111
    assert Path(body["artifact_directory"], body["segments"][0]["audio_file"]).is_file()

    listing = TestClient(app).get(f"/api/v1/media/{media_id}/voices")
    assert listing.status_code == 200
    assert listing.json()[0]["voice_revision_id"] == body["voice_revision_id"]

    preview = TestClient(app).get(
        f"/api/v1/media/{media_id}/voices/{body['voice_revision_id']}/segments/0/audio"
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "audio/wav"
    assert len(preview.content) > 44

    timing = TestClient(app).get(
        f"/api/v1/media/{media_id}/voices/{body['voice_revision_id']}/timing"
    )
    assert timing.status_code == 200
    assert timing.json()["segments"][0]["fit"] == "too_short"
    assert timing.json()["within_tolerance_count"] == 0
