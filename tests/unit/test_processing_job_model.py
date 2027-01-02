import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from core.projects import ProcessingJob


def test_processing_job_lifecycle_contract() -> None:
    now = datetime.now(UTC)
    queued = ProcessingJob(project_id=uuid.uuid4(), media_id=uuid.uuid4(),
                           stage="generate_voice", created_at=now, updated_at=now)
    assert queued.status == "queued"
    running = ProcessingJob.model_validate({
        **queued.model_dump(), "status": "running", "started_at": now,
        "updated_at": now, "progress": 25,
    })
    assert running.status == "running"
    completed = ProcessingJob.model_validate({
        **running.model_dump(), "status": "succeeded", "progress": 100,
        "finished_at": now, "updated_at": now,
    })
    assert completed.status == "succeeded"


def test_processing_job_success_requires_100_percent_and_finish_time() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        ProcessingJob(project_id=uuid.uuid4(), stage="render_video",
                      status="succeeded", progress=90, created_at=now,
                      updated_at=now, finished_at=now)


def test_job_routes_are_registered() -> None:
    from apps.api.main import app

    paths = app.openapi()["paths"]
    assert "/api/v1/media/{media_id}/jobs" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}/cancel" in paths
    assert "/api/v1/media/{media_id}/jobs/{job_id}/retry" in paths
