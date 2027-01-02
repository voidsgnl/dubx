"""Language catalog API."""

from fastapi import APIRouter, HTTPException

from core.languages import get_language, list_languages, normalize_language_code

router = APIRouter(prefix="/languages", tags=["languages"])


@router.get("", summary="List DUBX language choices")
def get_languages() -> dict[str, object]:
    return {"languages": list_languages()}


@router.get("/{language_code}", summary="Retrieve a language by ISO code or common name")
def get_language_detail(language_code: str) -> dict[str, str]:
    try:
        normalized = normalize_language_code(language_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    language = get_language(normalized)
    if language is None:
        raise HTTPException(status_code=404, detail="Language is not in the DUBX starter catalog.")
    return language
