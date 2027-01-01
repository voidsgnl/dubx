from pathlib import Path
from uuid import uuid4

import pytest

from core.projects import MediaAsset, Project
from engines.projects import repository


def test_project_crud_and_pagination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    first = repository.create_project(Project(name="First"))
    second = repository.create_project(Project(name="Second"))
    assert repository.get_project(first.project_id).name == "First"
    assert [item.name for item in repository.list_projects(limit=1)] == ["Second"]

    repository.update_project(second.model_copy(update={"status": "archived"}))
    assert repository.get_project(second.project_id).status == "archived"


def test_register_media_creates_project_and_asset_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    asset = MediaAsset(
        project_id=uuid4(), filename="feature.mp4",
        relative_path="source/original.mp4", size_bytes=1200, duration_seconds=12.5,
    )
    repository.register_media(asset, new_project_name="feature")
    assert repository.get_project(asset.project_id).name == "feature"
    assert repository.get_media(asset.media_id) == asset
    assert repository.list_project_media(asset.project_id) == [asset]


def test_register_media_rejects_missing_or_archived_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DUBX_MEDIA_ROOT", str(tmp_path))
    asset = MediaAsset(
        project_id=uuid4(), filename="feature.mp4",
        relative_path="source/original.mp4", size_bytes=1200,
    )
    with pytest.raises(repository.ProjectNotFoundError):
        repository.register_media(asset)
    archived = repository.create_project(Project(name="Archived", status="archived"))
    with pytest.raises(repository.ProjectArchivedError):
        repository.register_media(asset.model_copy(update={"project_id": archived.project_id}))


def test_database_path_can_be_configured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "catalog" / "projects.sqlite3"
    monkeypatch.setenv("DUBX_DATABASE_PATH", str(path))
    repository.initialize_database()
    assert path.is_file()
