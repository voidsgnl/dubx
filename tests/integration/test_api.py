from pathlib import Path
import uuid

from fastapi.testclient import TestClient

from apps.api.main import app
from core.speech import TranscriptResult
from engines.speech import service as speech_service


def test_health_endpoint() -> None:
    response = TestClient(app).get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "dubx-api"}


def test_transcript_endpoint(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    audio = project / "artifacts" / "audio"
    audio.mkdir(parents=True)
    (audio / "speech.wav").write_bytes(b"wav")

    class FakeProvider:
        def transcribe(self, audio_path, *, media_id, language=None):
            return TranscriptResult(
                media_id=media_id,
                language=language or "en",
                language_probability=0.99,
                duration_seconds=1.0,
                model="test",
                segments=[{"start": 0.0, "end": 0.8, "text": "Testing."}],
            )

    monkeypatch.setattr(speech_service, "_get_provider", lambda: FakeProvider())
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/transcript?language=en"
    )

    assert response.status_code == 201
    assert response.json()["segments"][0]["text"] == "Testing."
    assert Path(response.json()["path"]).is_file()
