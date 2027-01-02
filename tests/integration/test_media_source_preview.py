import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app


def test_source_media_can_be_streamed_for_preview(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = str(uuid.uuid4())
    source = tmp_path / media_id / "source" / "original.mp4"
    source.parent.mkdir(parents=True)
    original = b"source-video-preview-bytes"
    source.write_bytes(original)

    response = TestClient(app).get(f"/api/v1/media/{media_id}/source")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("video/")
    assert response.content == original
    assert "content-disposition" not in response.headers


def test_source_preview_rejects_invalid_and_missing_media(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    client = TestClient(app)

    invalid = client.get("/api/v1/media/not-a-uuid/source")
    missing = client.get(f"/api/v1/media/{uuid.uuid4()}/source")

    assert invalid.status_code == 400
    assert missing.status_code == 404
