import json
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import app


def _make_project(root: Path) -> str:
    media_id = str(uuid.uuid4())
    source = root / media_id / "source"
    source.mkdir(parents=True)
    (source / "original.mp4").write_bytes(b"source")
    return media_id


def test_dubbing_settings_default_to_standard_mode(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = _make_project(tmp_path)

    response = TestClient(app).get(f"/api/v1/media/{media_id}/settings/dubbing")

    assert response.status_code == 200
    assert response.json() == {"lip_sync_enabled": False}
    assert not (tmp_path / media_id / "settings" / "dubbing.json").exists()


def test_dubbing_settings_can_be_enabled_and_persisted(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = _make_project(tmp_path)
    client = TestClient(app)

    update = client.put(
        f"/api/v1/media/{media_id}/settings/dubbing",
        json={"lip_sync_enabled": True},
    )

    assert update.status_code == 200
    assert update.json() == {"lip_sync_enabled": True}
    stored = json.loads(
        (tmp_path / media_id / "settings" / "dubbing.json").read_text(encoding="utf-8")
    )
    assert stored == {"lip_sync_enabled": True}
    assert client.get(f"/api/v1/media/{media_id}/settings/dubbing").json() == stored


def test_dubbing_settings_can_be_disabled_again(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = _make_project(tmp_path)
    client = TestClient(app)
    endpoint = f"/api/v1/media/{media_id}/settings/dubbing"

    assert client.put(endpoint, json={"lip_sync_enabled": True}).status_code == 200
    response = client.put(endpoint, json={"lip_sync_enabled": False})

    assert response.status_code == 200
    assert response.json() == {"lip_sync_enabled": False}
    assert client.get(endpoint).json() == {"lip_sync_enabled": False}


def test_dubbing_settings_reject_unknown_fields_and_unknown_projects(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    media_id = _make_project(tmp_path)
    client = TestClient(app)

    invalid = client.put(
        f"/api/v1/media/{media_id}/settings/dubbing",
        json={"lip_sync_enabled": True, "worker_command": "untrusted"},
    )
    missing = client.get(f"/api/v1/media/{uuid.uuid4()}/settings/dubbing")

    assert invalid.status_code == 422
    assert missing.status_code == 404
