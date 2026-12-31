"""Voice generation API routes."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from core.voice import (
    VoiceGenerationRequest,
    VoiceSegmentRegenerationRequest,
    VoiceSegmentTimingFitRequest,
)
from engines.voice.service import (
    VoiceGenerationError,
    generate_translation_voices,
    get_voice_revision,
    analyze_voice_timing,
    get_voice_segment_audio,
    fit_voice_segment_timing,
    list_available_voices,
    list_voice_revisions,
    regenerate_voice_segment,
)

router = APIRouter(prefix="/media", tags=["voice"])


@router.get("/voice-models", summary="List locally installed Piper voice models")
def list_local_voice_models() -> list[dict[str, str]]:
    return list_available_voices()


@router.post(
    "/{media_id}/translations/{translation_id}/voices",
    status_code=status.HTTP_201_CREATED,
    summary="Generate per-segment dubbed audio for a translation",
)
async def generate_media_voices(
    media_id: str, translation_id: str, request: VoiceGenerationRequest
) -> dict[str, object]:
    try:
        return await generate_translation_voices(media_id, translation_id, request)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/voices/{revision_id}/segments/{segment_index}/regenerate",
    status_code=status.HTTP_201_CREATED,
    summary="Regenerate one voice segment as a new immutable revision",
)
async def regenerate_media_voice_segment(
    media_id: str,
    revision_id: str,
    segment_index: int,
    request: VoiceSegmentRegenerationRequest,
) -> dict[str, object]:
    try:
        return await regenerate_voice_segment(media_id, revision_id, segment_index, request)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/voices", summary="List generated voice revisions")
def list_media_voices(media_id: str) -> list[dict[str, object]]:
    try:
        return list_voice_revisions(media_id)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get(
    "/{media_id}/voices/{revision_id}/timing",
    summary="Compare generated dialogue duration with source timing",
)
def get_media_voice_timing(
    media_id: str, revision_id: str, tolerance_ratio: float = 0.10
) -> dict[str, object]:
    try:
        return analyze_voice_timing(media_id, revision_id, tolerance_ratio)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get(
    "/{media_id}/voices/{revision_id}/segments/{segment_index}/audio",
    summary="Preview a generated dialogue segment",
)
def get_media_voice_segment_audio(
    media_id: str, revision_id: str, segment_index: int
) -> FileResponse:
    try:
        path = get_voice_segment_audio(media_id, revision_id, segment_index)
        return FileResponse(path, media_type="audio/wav", filename=path.name)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/voices/{revision_id}", summary="Retrieve a generated voice revision")
def get_media_voice_revision(media_id: str, revision_id: str) -> dict[str, object]:
    try:
        return get_voice_revision(media_id, revision_id)
    except VoiceGenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
