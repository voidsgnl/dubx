"""Translation and dialogue-localization API routes."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from core.translation import DialogueAdaptationRequest, TranslationEdit, TranslationRequest
from engines.translation.service import (
    TranslationError,
    adapt_dialogue,
    assess_dialogue_fit,
    get_translation,
    list_translations,
    revise_translation,
    translate_transcript,
)

router = APIRouter(prefix="/media", tags=["translations"])


@router.post(
    "/{media_id}/transcripts/{transcript_id}/translations",
    status_code=status.HTTP_201_CREATED,
    summary="Translate a transcript into another language",
)
async def create_translation(
    media_id: str, transcript_id: str, request: TranslationRequest
) -> dict[str, object]:
    try:
        return await translate_transcript(media_id, transcript_id, request.target_language)
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/translations", summary="List translation revisions")
def list_media_translations(media_id: str) -> list[dict[str, object]]:
    try:
        return list_translations(media_id)
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/translations/{translation_id}", summary="Retrieve a translation revision")
def get_media_translation(media_id: str, translation_id: str) -> dict[str, object]:
    try:
        return get_translation(media_id, translation_id)
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get(
    "/{media_id}/translations/{translation_id}/fit",
    summary="Assess translated dialogue against a speaking-rate budget",
)
def assess_media_translation_fit(
    media_id: str,
    translation_id: str,
    max_characters_per_second: Annotated[float, Query(gt=0, le=100)],
) -> dict[str, object]:
    try:
        return assess_dialogue_fit(media_id, translation_id, max_characters_per_second)
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc



@router.post(
    "/{media_id}/translations/{translation_id}/adapt",
    status_code=status.HTTP_201_CREATED,
    summary="Adapt over-budget dialogue with a local language model",
)
async def adapt_media_translation(
    media_id: str,
    translation_id: str,
    request: DialogueAdaptationRequest,
) -> dict[str, object]:
    try:
        return await adapt_dialogue(
            media_id,
            translation_id,
            request.max_characters_per_second,
            context=request.context,
        )
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

@router.post(
    "/{media_id}/translations/{translation_id}/revisions",
    status_code=status.HTTP_201_CREATED,
    summary="Save edited dialogue as a new translation revision",
)
def revise_media_translation(
    media_id: str, translation_id: str, edit: TranslationEdit
) -> dict[str, object]:
    try:
        return revise_translation(media_id, translation_id, edit.segments)
    except TranslationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
