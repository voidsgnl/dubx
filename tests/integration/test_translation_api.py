import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app
from engines.translation import service as translation_service


def test_translation_api_creates_aligned_revision(tmp_path: Path, monkeypatch) -> None:
    import json

    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    transcripts = project / "artifacts" / "transcripts"
    transcripts.mkdir(parents=True)
    (project / "source").mkdir()
    (project / "source" / "original.mp4").write_bytes(b"source")
    transcript_id = str(uuid.uuid4())
    (transcripts / f"{transcript_id}.json").write_text(
        json.dumps(
            {
                "media_id": media_id,
                "language": "en",
                "language_probability": 0.99,
                "duration_seconds": 2.0,
                "model": "test",
                "segments": [
                    {"start": 0.0, "end": 1.0, "text": "Hello.", "speaker_id": "speaker_001"}
                ],
                "speakers": [{"speaker_id": "speaker_001", "label": "Speaker 1"}],
                "transcript_id": transcript_id,
                "parent_id": None,
                "created_at": "now",
            }
        ),
        encoding="utf-8",
    )

    class FakeProvider:
        name = "test-provider"

        def translate(self, text, *, source_language, target_language):
            assert source_language == "en"
            assert target_language == "fr"
            return "Bonjour."

    monkeypatch.setattr(translation_service, "_get_provider", lambda: FakeProvider())
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/transcripts/{transcript_id}/translations",
        json={"target_language": "fr"},
    )

    assert response.status_code == 201
    assert response.json()["segments"][0]["translated_text"] == "Bonjour."
    assert response.json()["segments"][0]["speaker_id"] == "speaker_001"

    fit = TestClient(app).get(
        f"/api/v1/media/{media_id}/translations/{response.json()['translation_id']}/fit",
        params={"max_characters_per_second": 5},
    )
    assert fit.status_code == 200
    assert fit.json()["segments"][0]["character_budget"] == 5
    assert fit.json()["segments"][0]["over_budget"] is True

    not_tight = TestClient(app).get(
        f"/api/v1/media/{media_id}/translations/{response.json()['translation_id']}/fit",
        params={"max_characters_per_second": 100},
    )
    assert not_tight.json()["segments"][0]["over_budget"] is False

    invalid = TestClient(app).get(
        f"/api/v1/media/{media_id}/translations/{response.json()['translation_id']}/fit",
        params={"max_characters_per_second": 0},
    )
    assert invalid.status_code == 422
