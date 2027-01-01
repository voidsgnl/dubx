from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app


def test_project_lifecycle_and_media_catalogue(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    client = TestClient(app)
    created = client.post("/api/v1/projects", json={"name": "  Film Project  "})
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Film Project"

    listed = client.get("/api/v1/projects")
    assert listed.status_code == 200
    assert [item["project_id"] for item in listed.json()] == [project["project_id"]]
    assert client.get(f"/api/v1/projects/{project['project_id']}").status_code == 200
    assert client.get(f"/api/v1/projects/{project['project_id']}/media").json() == []

    archived = client.patch(
        f"/api/v1/projects/{project['project_id']}", json={"status": "archived"}
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"


def test_project_endpoints_return_404_for_unknown_project(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    response = TestClient(app).get(
        "/api/v1/projects/00000000-0000-0000-0000-000000000000"
    )
    assert response.status_code == 404



def test_upload_registers_media_and_supports_project_assignment(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))

    async def fake_probe(path: Path) -> dict[str, object]:
        assert path.is_file()
        return {
            "format": {"duration": "8.0", "format_name": "mov,mp4"},
            "streams": [{"codec_type": "video", "codec_name": "h264"}],
        }

    from engines.media import service as media_service

    monkeypatch.setattr(media_service, "_probe_media", fake_probe)
    client = TestClient(app)

    first = client.post(
        "/api/v1/media/import",
        files={"file": ("first.mp4", b"video-data", "video/mp4")},
    )
    assert first.status_code == 201
    first_asset = first.json()
    assert first_asset["project_id"]
    project_id = first_asset["project_id"]

    second = client.post(
        f"/api/v1/media/import?project_id={project_id}",
        files={"file": ("second.mp4", b"more-video-data", "video/mp4")},
    )
    assert second.status_code == 201
    assert second.json()["project_id"] == project_id

    assets = client.get(f"/api/v1/projects/{project_id}/media")
    assert assets.status_code == 200
    assert {asset["filename"] for asset in assets.json()} == {"first.mp4", "second.mp4"}

    detail = client.get(f"/api/v1/media/{second.json()['media_id']}")
    assert detail.status_code == 200
    assert detail.json()["filename"] == "second.mp4"

    archived = client.post(
        "/api/v1/projects",
        json={"name": "Archived project"},
    ).json()
    client.patch(
        f"/api/v1/projects/{archived['project_id']}",
        json={"status": "archived"},
    )
    rejected = client.post(
        f"/api/v1/media/import?project_id={archived['project_id']}",
        files={"file": ("blocked.mp4", b"video-data", "video/mp4")},
    )
    assert rejected.status_code == 409
