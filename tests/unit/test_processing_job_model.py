import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from core.projects import MediaAsset, ProcessingJob, Project
from engines.projects.repository import (
    create_processing_job,
    create_project,
    get_processing_job,
    list_processing_jobs,
    register_media,
    update_processing_job,
)


def test_processing_job_lifecycle_contract() -> None:
    now = datetime.now(UTC)
    queued = ProcessingJob(
        project_id=uuid.uuid4(),
        media_id=uuid.uuid4(),
        stage="generate_voice",
        created_at=now,
        updated_at=now,
    )
    assert queued.status == "queued"

    running = ProcessingJob.model_validate(
        {
            **queued.model_dump(),
            "status": "running",
            "started_at": now,
            "updated_at": now,
            "progress": 25,
        }
    )
    assert running.status == "running"

    completed = ProcessingJob.model_validate(
        {
            **running.model_dump(),
            "status": "succeeded",
            "progress": 100,
            "finished_at": now,
            "updated_at": now,
        }
    )
    assert completed.status == "succeeded"


def test_processing_job_success_requires_100_percent_and_finish_time() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        ProcessingJob(
            project_id=uuid.uuid4(),
            stage="render_video",
            status="succeeded",
            progress=90,
            created_at=now,
            updated_at=now,
            finished_at=now,
        )


def test_job_routes_are_registered() -> None:
    from apps.api.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/media/{media_id}/jobs" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}/cancel" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}/retry" in paths
    assert (
        "/api/v1/media/{media_id}/voices/{revision_id}/segments/{segment_index}/fit"
        in paths
    )


def test_processing_job_is_persisted_and_queryable(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("DUBX_DATABASE_PATH", str(tmp_path / "jobs.sqlite3"))
    project = create_project(Project(name="Job persistence test"))
    asset = MediaAsset(
        project_id=project.project_id,
        filename="sample.mp4",
        relative_path="source/original.mp4",
        size_bytes=100,
    )
    register_media(asset)
    job = ProcessingJob(
        project_id=project.project_id,
        media_id=asset.media_id,
        stage="mix_audio",
    )

    create_processing_job(job)
    loaded = get_processing_job(job.job_id)
    assert loaded.job_id == job.job_id
    assert list_processing_jobs(asset.media_id)[0].job_id == job.job_id

    running = ProcessingJob.model_validate(
        {
            **loaded.model_dump(),
            "status": "running",
            "started_at": datetime.now(UTC),
            "progress": 10,
            "updated_at": datetime.now(UTC),
        }
    )
    update_processing_job(running)
    assert get_processing_job(job.job_id).status == "running"
