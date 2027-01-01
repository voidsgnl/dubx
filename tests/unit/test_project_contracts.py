from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.projects import MediaAsset, ProcessingJob, Project


def test_project_normalizes_name_and_languages() -> None:
    project = Project(name="  Feature Film  ", target_languages=["FR", "es"])

    assert project.name == "Feature Film"
    assert project.target_languages == ["fr", "es"]


def test_project_rejects_duplicate_target_languages() -> None:
    with pytest.raises(ValidationError, match="must be unique"):
        Project(name="Film", target_languages=["fr", "FR"])


def test_media_asset_requires_positive_size_and_project() -> None:
    asset = MediaAsset(
        project_id=uuid4(),
        filename="movie.mp4",
        relative_path="source/original.mp4",
        size_bytes=1024,
    )

    assert asset.status == "imported"
    assert asset.duration_seconds == 0

    with pytest.raises(ValidationError):
        MediaAsset(
            project_id=uuid4(),
            filename="movie.mp4",
            relative_path="source/original.mp4",
            size_bytes=0,
        )


def test_processing_job_lifecycle_validation() -> None:
    project_id = uuid4()
    now = datetime.now(UTC)
    running = ProcessingJob(
        project_id=project_id,
        stage="extract_audio",
        status="running",
        created_at=now,
        started_at=now,
        updated_at=now,
        progress=35,
    )
    assert running.progress == 35

    with pytest.raises(ValidationError, match="started_at"):
        ProcessingJob(project_id=project_id, stage="translate", status="running")

    with pytest.raises(ValidationError, match="100 percent"):
        ProcessingJob(
            project_id=project_id,
            stage="export",
            status="succeeded",
            created_at=now,
            updated_at=now,
            progress=99,
            started_at=now,
            finished_at=now + timedelta(seconds=1),
        )


def test_failed_job_requires_error_details() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError, match="error code or message"):
        ProcessingJob(
            project_id=uuid4(),
            stage="render_video",
            status="failed",
            created_at=now,
            updated_at=now,
            started_at=now,
            finished_at=now,
        )
