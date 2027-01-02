import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app
from engines.translation import service


def test_dialogue_adaptation_endpoint_creates_revision(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    project = tmp_path / media_id
    directory = project / "artifacts" / "translations"
    directory.mkdir(parents=True)
    (project / "source").mkdir()
    (project / "source" / "original.mp4").write_bytes(b"source")
    translation_id = str(uuid.uuid4())
    (directory / f"{translation_id}.json").write_text(
        json.dumps({
            "media_id": media_id,
            "source_transcript_id": str(uuid.uuid4()),
            "source_language": "en",
            "target_language": "fr",
            "provider": "openai-compatible",
            "segments": [{
                "source_segment_index": 0,
                "start": 0.0,
                "end": 1.0,
                "source_text": "I do not know.",
                "translated_text": "Je ne sais vraiment pas.",
                "speaker_id": "speaker_001",
            }],
            "translation_id": translation_id,
            "parent_id": None,
            "created_at": "2026-12-31T00:00:00+00:00",
        }),
        encoding="utf-8",
    )

    class FakeAdapter:
        name = "test-adapter"

        def adapt(self, text, *, target_language, max_characters, context=None):
            return "Sais pas."

    monkeypatch.setattr(service, "_get_adaptation_provider", lambda: FakeAdapter())
    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/translations/{translation_id}/adapt",
        json={"max_characters_per_second": 10, "context": "Casual conversation"},
    )

    assert response.status_code == 201
    assert response.json()["parent_id"] == translation_id
    assert response.json()["segments"][0]["translated_text"] == "Sais pas."
