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
