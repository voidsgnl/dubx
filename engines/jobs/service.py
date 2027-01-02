"""Lightweight persisted background jobs for studio operations."""
from __future__ import annotations

import asyncio
from uuid import UUID

from core.audio import AudioMixRequest
from core.projects import ProcessingJob, utc_now
from core.voice import VoiceGenerationRequest
from engines.audio.mixer import AudioMixError, create_audio_mix
from engines.projects.repository import (
    ProjectNotFoundError,
    create_processing_job,
    get_media,
    get_processing_job,
    list_processing_jobs,
    list_project_media,
    list_projects,
    update_processing_job,
)
from engines.rendering.renderer import RenderError, RenderRequest, create_render
from engines.voice.service import VoiceGenerationError, generate_translation_voices

_tasks: dict[str, asyncio.Task] = {}
_locks: dict[str, asyncio.Lock] = {}
_worker_semaphore = asyncio.Semaphore(1)


class JobServiceError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _save(job: ProcessingJob, **changes) -> ProcessingJob:
    updated = job.model_copy(update={"updated_at": utc_now(), **changes})
    return update_processing_job(updated)


def _new_job(media_id: str, stage: str, kind: str, payload: dict) -> ProcessingJob:
    try:
        asset = get_media(UUID(media_id))
    except (ValueError, ProjectNotFoundError) as exc:
        raise JobServiceError("Media asset was not found.", 404) from exc
    job = ProcessingJob(project_id=asset.project_id, media_id=asset.media_id, stage=stage,
        message="Waiting to start", metadata={"kind": kind, "payload": payload})
    create_processing_job(job)
    return job


async def submit_voice_generation(media_id: str, translation_id: str,
                                  request: VoiceGenerationRequest) -> ProcessingJob:
    job = _new_job(media_id, "generate_voice", "voice",
        {"translation_id": translation_id, "request": request.model_dump(mode="json")})
    _schedule(job)
    return job


async def submit_audio_mix(media_id: str, revision_id: str,
                           request: AudioMixRequest) -> ProcessingJob:
    job = _new_job(media_id, "mix_audio", "mix",
        {"revision_id": revision_id, "request": request.model_dump(mode="json")})
    _schedule(job)
    return job


async def submit_video_render(media_id: str, mix_id: str,
                              request: RenderRequest) -> ProcessingJob:
    job = _new_job(media_id, "render_video", "render",
        {"mix_id": mix_id, "request": request.model_dump(mode="json")})
    _schedule(job)
    return job


def _schedule(job: ProcessingJob) -> None:
    key = str(job.job_id)
    if key in _tasks and not _tasks[key].done():
        raise JobServiceError("This job is already scheduled.", 409)
    _tasks[key] = asyncio.create_task(_run_job(key))


async def _run_job(job_id: str) -> None:
    # One heavyweight job at a time keeps the lightweight local app responsive.
    try:
        async with _worker_semaphore:
            await _execute_job(job_id)
    finally:
        _tasks.pop(job_id, None)


async def _execute_job(job_id: str) -> None:
    lock = _locks.setdefault(job_id, asyncio.Lock())
    async with lock:
        try:
            job = get_processing_job(UUID(job_id))
            if job.status != "queued":
                return
            job = _save(job, status="running", started_at=utc_now(), progress=1, message="Starting")
            media_id = str(job.media_id)
            metadata = job.metadata
            kind, payload = metadata["kind"], metadata["payload"]

            if kind == "voice":
                request = VoiceGenerationRequest.model_validate(payload["request"])
                def progress(done: int, total: int) -> None:
                    current = get_processing_job(UUID(job_id))
                    percent = min(94, 5 + round(done / max(total, 1) * 89))
                    _save(current, progress=percent,
                          message=f"Generating dialogue segment {done} of {total}")
                result = await generate_translation_voices(
                    media_id, payload["translation_id"], request, progress_callback=progress)
                current = get_processing_job(UUID(job_id))
                _save(current, status="succeeded", progress=100, message="Voice generation completed",
                    finished_at=utc_now(), metadata={**metadata, "result": {
                        "voice_revision_id": result["voice_revision_id"],
                        "segment_count": len(result.get("segments", []))}})
                return

            if kind == "mix":
                request = AudioMixRequest.model_validate(payload["request"])
                _save(job, progress=5, message="Preparing soundtrack and dialogue")
                result = await create_audio_mix(media_id, payload["revision_id"], request)
                current = get_processing_job(UUID(job_id))
                _save(current, status="succeeded", progress=100, message="Soundtrack mix completed",
                    finished_at=utc_now(), metadata={**metadata, "result": {
                        "mix_id": result["mix_id"], "duration_seconds": result["duration_seconds"]}})
                return

            if kind == "render":
                request = RenderRequest.model_validate(payload["request"])
                _save(job, progress=5, message="Preparing video export")
                result = await create_render(media_id, request)
                current = get_processing_job(UUID(job_id))
                _save(current, status="succeeded", progress=100, message="Video export completed",
                    finished_at=utc_now(), metadata={**metadata, "result": {
                        "render_id": result["render_id"], "duration_seconds": result["duration_seconds"],
                        "width": result["width"], "height": result["height"]}})
                return
            raise JobServiceError("Unknown processing job type.", 500)
        except asyncio.CancelledError:
            try:
                current = get_processing_job(UUID(job_id))
                if current.status in {"queued", "running"}:
                    _save(current, status="cancelled", message="Job cancelled", finished_at=utc_now())
            finally:
                raise
        except (VoiceGenerationError, AudioMixError, RenderError, JobServiceError) as exc:
            current = get_processing_job(UUID(job_id))
            if current.status in {"queued", "running"}:
                _save(current, status="failed", message="Job failed", error_code=type(exc).__name__,
                    error_message=str(exc)[:2000], finished_at=utc_now())
        except Exception as exc:  # noqa: BLE001 - persist unexpected worker failures
            current = get_processing_job(UUID(job_id))
            if current.status in {"queued", "running"}:
                _save(current, status="failed", message="Job failed", error_code="unexpected_error",
                    error_message=str(exc)[:2000], finished_at=utc_now())
        finally:
            _tasks.pop(job_id, None)


def get_job(job_id: str, media_id: str) -> ProcessingJob:
    try:
        job = get_processing_job(UUID(job_id))
        if str(job.media_id) != media_id:
            raise JobServiceError("Processing job was not found for this media.", 404)
        return job
    except ValueError as exc:
        raise JobServiceError("Invalid job identifier.", 400) from exc
    except ProjectNotFoundError as exc:
        raise JobServiceError("Processing job was not found.", 404) from exc


def list_jobs(media_id: str) -> list[ProcessingJob]:
    try:
        return list_processing_jobs(UUID(media_id))
    except ValueError as exc:
        raise JobServiceError("Invalid media identifier.", 400) from exc


async def cancel_job(job_id: str, media_id: str) -> ProcessingJob:
    job = get_job(job_id, media_id)
    if job.status not in {"queued", "running"}:
        raise JobServiceError("Only queued or running jobs can be cancelled.", 409)
    # Persist cancellation first so a task cancelled before its first event-loop
    # turn cannot leave a permanently queued record behind.
    cancelled = _save(job, status="cancelled", message="Job cancelled", finished_at=utc_now())
    task = _tasks.get(job_id)
    if task is not None and not task.done():
        task.cancel()
    return cancelled


async def retry_job(job_id: str, media_id: str) -> ProcessingJob:
    job = get_job(job_id, media_id)
    if job.status not in {"failed", "cancelled"}:
        raise JobServiceError("Only failed or cancelled jobs can be retried.", 409)
    if job.retry_count >= 20:
        raise JobServiceError("Retry limit reached for this job.", 409)
    retried = _save(job, status="queued", progress=0, message="Waiting to retry",
        retry_count=job.retry_count + 1, started_at=None, finished_at=None,
        error_code=None, error_message=None)
    _schedule(retried)
    return retried


def recover_interrupted_jobs() -> None:
    """Mark jobs from a prior process as interrupted; do not resume FFmpeg implicitly."""
    for project in list_projects(limit=100):
        for asset in list_project_media(project.project_id, limit=100):
            for job in list_processing_jobs(asset.media_id):
                if job.status in {"queued", "running"}:
                    _save(job, status="failed", message="Interrupted by application restart",
                        error_code="process_interrupted",
                        error_message="The application restarted before this job completed. Retry it to continue.",
                        finished_at=utc_now())
