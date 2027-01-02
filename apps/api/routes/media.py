import mimetypes
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from core.dubbing import DubbingSettings
from core.speech import TranscriptEdit, TranscriptOffsetCorrection
from engines.media.audio import AudioExtractionError, _find_source, extract_audio
from engines.media.service import MediaImportError, import_media
from engines.media.settings import (
    DubbingSettingsError,
    get_dubbing_settings,
    save_dubbing_settings,
)
from engines.projects.repository import ProjectNotFoundError, get_media
from engines.speaker.service import DiarizationError, diarize_transcript
from engines.subtitles.embedded import (
    EmbeddedSubtitleError, extract_embedded_subtitle, list_embedded_subtitles,
)
from engines.subtitles.service import SubtitleImportError, import_subtitle
from engines.speech.service import (
    TranscriptionError,
    get_transcript,
    list_transcripts,
    revise_transcript,
    transcribe_media,
    list_subtitle_imports,
    create_transcript_from_subtitle,
    analyze_transcript_alignment,
    preview_transcript_offset,
    apply_transcript_offset,
)

router = APIRouter(prefix="/media", tags=["media"])


@router.post("/import", status_code=status.HTTP_201_CREATED, summary="Import a source video")
async def import_source(
    file: Annotated[UploadFile, File()],
    project_id: Annotated[str | None, Query()] = None,
) -> dict[str, object]:
    try:
        return await import_media(file, project_id=project_id)
    except MediaImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    finally:
        await file.close()


@router.post(
    "/{media_id}/subtitles/import",
    status_code=status.HTTP_201_CREATED,
    summary="Import and normalize an external subtitle file",
)
async def import_media_subtitles(
    media_id: str,
    file: Annotated[UploadFile, File()],
    language: Annotated[str | None, Query(min_length=2, max_length=16)] = None,
) -> dict[str, object]:
    try:
        return await import_subtitle(media_id, file, language=language)
    except SubtitleImportError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    finally:
        await file.close()


@router.get(
    "/{media_id}/subtitles/embedded",
    summary="List embedded subtitle streams",
)
async def list_media_embedded_subtitles(media_id: str) -> dict[str, object]:
    try:
        return await list_embedded_subtitles(media_id)
    except EmbeddedSubtitleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/subtitles/embedded/{stream_index}/extract",
    status_code=status.HTTP_201_CREATED,
    summary="Extract an embedded text subtitle stream",
)
async def extract_media_embedded_subtitle(media_id: str, stream_index: int) -> dict[str, object]:
    try:
        return await extract_embedded_subtitle(media_id, stream_index)
    except EmbeddedSubtitleError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get(
    "/{media_id}/subtitles",
    summary="List imported subtitle tracks",
)
def list_media_subtitles(media_id: str) -> list[dict[str, object]]:
    try:
        return list_subtitle_imports(media_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/subtitles/{subtitle_id}/transcript",
    status_code=status.HTTP_201_CREATED,
    summary="Create a transcript revision from an imported subtitle track",
)
def create_media_transcript_from_subtitle(media_id: str, subtitle_id: str) -> dict[str, object]:
    try:
        return create_transcript_from_subtitle(media_id, subtitle_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/source", summary="Stream original source media for studio preview")
def stream_media_source(media_id: str) -> FileResponse:
    try:
        _, source_path = _find_source(media_id)
    except AudioExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    media_type = mimetypes.guess_type(source_path.name)[0] or "application/octet-stream"
    return FileResponse(source_path, media_type=media_type)


@router.get("/{media_id}", summary="Get imported media metadata")
def get_media_asset(media_id: str) -> dict[str, object]:
    try:
        return get_media(UUID(media_id)).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid media identifier.") from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get(
    "/{media_id}/settings/dubbing",
    summary="Get project dubbing settings",
)
def get_project_dubbing_settings(media_id: str) -> dict[str, object]:
    try:
        return get_dubbing_settings(media_id)
    except DubbingSettingsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.put(
    "/{media_id}/settings/dubbing",
    summary="Update project dubbing settings",
)
def update_project_dubbing_settings(
    media_id: str, settings: DubbingSettings
) -> dict[str, object]:
    try:
        return save_dubbing_settings(media_id, settings)
    except DubbingSettingsError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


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


@router.get("/{media_id}/transcripts", summary="List transcript revisions")
def list_media_transcripts(media_id: str) -> list[dict[str, object]]:
    try:
        return list_transcripts(media_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.get("/{media_id}/transcripts/{transcript_id}", summary="Get a transcript revision")
def get_media_transcript(media_id: str, transcript_id: str) -> dict[str, object]:
    try:
        return get_transcript(media_id, transcript_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcripts/{transcript_id}/revisions",
    status_code=status.HTTP_201_CREATED,
    summary="Save an edited transcript as a new revision",
)
def revise_media_transcript(
    media_id: str, transcript_id: str, edit: TranscriptEdit
) -> dict[str, object]:
    try:
        return revise_transcript(media_id, transcript_id, edit.segments)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcripts/{transcript_id}/alignment",
    status_code=status.HTTP_201_CREATED,
    summary="Analyze subtitle timing against extracted audio",
)
def analyze_media_transcript_alignment(media_id: str, transcript_id: str) -> dict[str, object]:
    try:
        return analyze_transcript_alignment(media_id, transcript_id)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcripts/{transcript_id}/alignment/offset-preview",
    summary="Preview a user-specified global subtitle timing offset",
)
def preview_media_transcript_offset(
    media_id: str, transcript_id: str, correction: TranscriptOffsetCorrection
) -> dict[str, object]:
    try:
        return preview_transcript_offset(media_id, transcript_id, correction.offset_seconds)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcripts/{transcript_id}/alignment/offset",
    status_code=status.HTTP_201_CREATED,
    summary="Apply a reviewed global subtitle timing offset as a new revision",
)
def apply_media_transcript_offset(
    media_id: str, transcript_id: str, correction: TranscriptOffsetCorrection
) -> dict[str, object]:
    try:
        return apply_transcript_offset(media_id, transcript_id, correction.offset_seconds)
    except TranscriptionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post(
    "/{media_id}/transcripts/{transcript_id}/diarize",
    status_code=status.HTTP_201_CREATED,
    summary="Assign speakers to transcript segments",
)
async def diarize_media_transcript(media_id: str, transcript_id: str) -> dict[str, object]:
    try:
        return await diarize_transcript(media_id, transcript_id)
    except DiarizationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
