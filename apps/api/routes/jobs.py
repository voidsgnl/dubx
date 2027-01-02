"""Processing job lifecycle API."""
from fastapi import APIRouter, HTTPException, status

from core.audio import AudioMixRequest
from core.voice import VoiceGenerationRequest
from engines.jobs.service import (
    JobServiceError,
    cancel_job,
    get_job,
    list_jobs,
    retry_job,
    submit_audio_mix,
    submit_video_render,
    submit_voice_generation,
)
from engines.rendering.renderer import RenderRequest

router = APIRouter(prefix="/media", tags=["jobs"])


@router.post("/{media_id}/jobs/voice-generation/{translation_id}", status_code=status.HTTP_202_ACCEPTED)
async def create_voice_generation_job(media_id: str, translation_id: str, request: VoiceGenerationRequest):
    try:
        return (await submit_voice_generation(media_id, translation_id, request)).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/{media_id}/jobs/mix/{revision_id}", status_code=status.HTTP_202_ACCEPTED)
async def create_audio_mix_job(media_id: str, revision_id: str, request: AudioMixRequest):
    try:
        return (await submit_audio_mix(media_id, revision_id, request)).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/{media_id}/jobs/render/{mix_id}", status_code=status.HTTP_202_ACCEPTED)
async def create_video_render_job(media_id: str, mix_id: str, request: RenderRequest):
    if request.mix_id != mix_id:
        raise HTTPException(status_code=422, detail="Path mix_id and request mix_id must match.")
    try:
        return (await submit_video_render(media_id, mix_id, request)).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/jobs")
def list_media_jobs(media_id: str):
    try:
        return [job.model_dump(mode="json") for job in list_jobs(media_id)]
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/jobs/{job_id}")
def get_media_job(media_id: str, job_id: str):
    try:
        return get_job(job_id, media_id).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/{media_id}/jobs/{job_id}/cancel")
async def cancel_media_job(media_id: str, job_id: str):
    try:
        return (await cancel_job(job_id, media_id)).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/{media_id}/jobs/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_media_job(media_id: str, job_id: str):
    try:
        return (await retry_job(job_id, media_id)).model_dump(mode="json")
    except JobServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
