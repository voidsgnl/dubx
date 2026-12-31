from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from engines.media.audio import AudioExtractionError, extract_audio
from engines.media.service import MediaImportError, import_media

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
