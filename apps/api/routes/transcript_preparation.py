"""Subtitle-first transcript preparation API."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from engines.speech.preparation import TranscriptPreparationError, prepare_transcript

router = APIRouter(prefix="/media", tags=["media"])


@router.post(
    "/{media_id}/transcript/prepare",
    status_code=201,
    summary="Prepare a transcript using subtitles first, then speech recognition",
)
async def prepare_media_transcript(
    media_id: str,
    subtitle_id: Annotated[str | None, Query()] = None,
    language: Annotated[str | None, Query(min_length=2, max_length=16)] = None,
) -> dict[str, object]:
    try:
        return await prepare_transcript(media_id, subtitle_id=subtitle_id, language=language)
    except TranscriptPreparationError as exc:
        detail: dict[str, object] = {"message": str(exc)}
        if exc.available_subtitles:
            detail["available_subtitles"] = exc.available_subtitles
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
