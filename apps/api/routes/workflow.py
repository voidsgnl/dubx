"""One-call standard dubbing workflow API."""

from fastapi import APIRouter, HTTPException, status

from engines.orchestration.standard_dub import (
    StandardDubError,
    StandardDubRequest,
    create_standard_dub,
)

router = APIRouter(prefix="/media", tags=["workflow"])


@router.post(
    "/{media_id}/dub",
    status_code=status.HTTP_201_CREATED,
    summary="Mix generated dialogue and render a standard dubbed video",
)
async def create_media_standard_dub(
    media_id: str, request: StandardDubRequest
) -> dict[str, object]:
    try:
        return await create_standard_dub(media_id, request)
    except StandardDubError as exc:
        detail: dict[str, object] = {"stage": exc.stage, "message": str(exc)}
        if exc.mix_id:
            detail["mix_id"] = exc.mix_id
            detail["mix_endpoint"] = f"/api/v1/media/{media_id}/mixes/{exc.mix_id}"
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
