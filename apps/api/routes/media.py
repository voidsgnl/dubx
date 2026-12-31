from fastapi import APIRouter, File, HTTPException, UploadFile, status

from engines.media.service import MediaImportError, import_media

router = APIRouter(prefix="/media", tags=["media"])


@router.post("/import", status_code=status.HTTP_201_CREATED, summary="Import a source video")
async def import_source(file: UploadFile = File(...)) -> dict[str, object]:
    try:
        return await import_media(file)
    except MediaImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    finally:
        await file.close()
