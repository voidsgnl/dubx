import uuid
from pathlib import Path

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



def test_diarization_endpoint_creates_speaker_revision(
    tmp_path: Path, monkeypatch
) -> None:
    import json

    from engines.speaker import service as speaker_service
    from engines.speaker.provider import SpeakerTurn

    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    audio = project / "artifacts" / "audio"
    audio.mkdir(parents=True)
    (audio / "speech.wav").write_bytes(b"wav")
    transcripts = project / "artifacts" / "transcripts"
    transcripts.mkdir(parents=True)

    transcript_id = str(uuid.uuid4())
    (transcripts / f"{transcript_id}.json").write_text(
        json.dumps({
            "media_id": media_id,
            "language": "en",
            "language_probability": 0.99,
            "duration_seconds": 2.0,
            "model": "test",
            "segments": [{"start": 0.0, "end": 1.0, "text": "Hello."}],
            "speakers": [],
            "transcript_id": transcript_id,
            "parent_id": None,
            "created_at": "2026-01-01T00:00:00+00:00",
        }),
        encoding="utf-8",
    )

    class FakeDiarizationProvider:
        def diarize(self, audio_path):
            assert audio_path.is_file()
            return [SpeakerTurn(0.0, 1.1, "SPEAKER_A")]

    monkeypatch.setattr(speaker_service, "_get_provider", lambda: FakeDiarizationProvider())
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/transcripts/{transcript_id}/diarize"
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["parent_id"] == transcript_id
    assert payload["segments"][0]["speaker_id"] == "speaker_001"
    assert payload["speakers"] == [
        {"speaker_id": "speaker_001", "label": "Speaker 1"}
    ]
