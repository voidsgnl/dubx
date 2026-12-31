import json
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app


@pytest.fixture
def stored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, str, Path]:
    """A project holding one legacy-format transcript."""
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id, transcript_id = str(uuid.uuid4()), str(uuid.uuid4())
    project = tmp_path / media_id
    (project / "source").mkdir(parents=True)
    (project / "source" / "original.mp4").write_bytes(b"source")
    transcripts = project / "artifacts" / "transcripts"
    transcripts.mkdir(parents=True)
    path = transcripts / f"{transcript_id}.json"
    path.write_text(
        json.dumps(
            {
                "media_id": media_id,
                "transcript_id": transcript_id,
                "language": "en",
                "language_probability": 0.9,
                "duration_seconds": 3.0,
                "model": "test",
                "segments": [
                    {"start": 0.0, "end": 1.0, "text": "One.", "confidence": 0.8},
                    {"start": 1.0, "end": 2.0, "text": "Two.", "confidence": 0.7},
                ],
            }
        ),
        encoding="utf-8",
    )
    return media_id, transcript_id, path


def test_edit_creates_revision_and_keeps_original(stored: tuple[str, str, Path]) -> None:
    media_id, transcript_id, path = stored
    original = path.read_bytes()
    client = TestClient(app)
    base = f"/api/v1/media/{media_id}/transcripts"
    segments = client.get(f"{base}/{transcript_id}").json()["segments"]
    segments[1].update(text="Too.", speaker_id="speaker-1")

    response = client.post(f"{base}/{transcript_id}/revisions", json={"segments": segments})

    assert response.status_code == 201
    body = response.json()
    assert body["parent_id"] == transcript_id
    assert [s["confidence"] for s in body["segments"]] == [0.8, None]
    assert path.read_bytes() == original
    assert client.get(f"{base}/{body['transcript_id']}").json()["segments"][1]["text"] == "Too."
    assert [item["transcript_id"] for item in client.get(base).json()] == [
        transcript_id,
        body["transcript_id"],
    ]


@pytest.mark.parametrize(
    "segments",
    [
        [{"start": 1.0, "end": 2.0, "text": "b"}, {"start": 0.0, "end": 1.0, "text": "a"}],
        [{"start": 0.0, "end": 9.0, "text": "too long"}],
        [{"start": 1.0, "end": 0.5, "text": "backwards"}],
        [{"start": 0.0, "end": 1.0, "text": " "}],
    ],
)
def test_rejects_invalid_edits(stored: tuple[str, str, Path], segments: list) -> None:
    media_id, transcript_id, path = stored

    response = TestClient(app).post(
        f"/api/v1/media/{media_id}/transcripts/{transcript_id}/revisions",
        json={"segments": segments},
    )

    assert response.status_code == 422
    assert len(list(path.parent.iterdir())) == 1


def test_lookup_errors(stored: tuple[str, str, Path]) -> None:
    media_id, transcript_id, path = stored
    client = TestClient(app)
    base = f"/api/v1/media/{media_id}/transcripts"

    assert client.get(f"{base}/not-a-uuid").status_code == 400
    assert client.get(f"{base}/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/api/v1/media/{uuid.uuid4()}/transcripts").status_code == 404
    path.write_text("{broken", encoding="utf-8")
    assert client.get(f"{base}/{transcript_id}").status_code == 500
