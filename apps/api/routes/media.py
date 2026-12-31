from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status

from engines.media.audio import AudioExtractionError, extract_audio
from engines.media.service import MediaImportError, import_media
from engines.speech.service import TranscriptionError, transcribe_media

router = APIRouter(prefix="/media", tags=["media"])


@router.post("/import", status_code=status.HTTP_201_CREATED, summary="Import a source video")
async def import_source(file: Annotated[UploadFile, File()]) -> dict[str, object]:
    try:
        return await import_media(file)
    except MediaImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    finally:
        await file.close()


@router.post(
    "/{media_id}/audio",
    status_code=status.HTTP_201_CREATED,
    summary="Extract speech-processing audio",
)
async def extract_source_audio(media_id: str) -> dict[str, object]:
    try:
        return await extract_audio(media_id)
    except AudioExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcript",
    status_code=status.HTTP_201_CREATED,
    summary="Transcribe prepared speech audio",
)
async def transcribe_source_audio(
    media_id: str,
    language: Annotated[str | None, Query(min_length=2, max_length=16)] = None,
) -> dict[str, object]:
    try:
        return await transcribe_media(media_id, language=language)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
