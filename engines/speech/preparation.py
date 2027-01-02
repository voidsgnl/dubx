"""Subtitle-first transcript preparation orchestration."""

from typing import Any

from engines.speech.service import (
    TranscriptionError,
    create_transcript_from_subtitle,
    list_subtitle_imports,
    transcribe_media,
)


class TranscriptPreparationError(Exception):
    def __init__(self, message: str, status_code: int = 422, *, available_subtitles: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.available_subtitles = available_subtitles or []


async def prepare_transcript(
    media_id: str,
    *,
    subtitle_id: str | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Prefer a selected or unambiguous imported subtitle track; otherwise transcribe."""
    try:
        tracks = list_subtitle_imports(media_id)
    except TranscriptionError as exc:
        raise TranscriptPreparationError(str(exc), exc.status_code) from exc

    usable = [track for track in tracks if int(track.get("cue_count") or 0) > 0]
    selected: dict[str, Any] | None = None

    if subtitle_id is not None:
        selected = next((track for track in usable if track.get("subtitle_id") == subtitle_id), None)
        if selected is None:
            raise TranscriptPreparationError(
                "The selected subtitle track is unavailable or contains no dialogue cues.", 404,
                available_subtitles=usable,
            )
    elif len(usable) == 1:
        selected = usable[0]
    elif len(usable) > 1:
        raise TranscriptPreparationError(
            "Choose a subtitle track before preparing the transcript.", 409,
            available_subtitles=usable,
        )

    if selected is not None:
        try:
            result = create_transcript_from_subtitle(media_id, str(selected["subtitle_id"]))
        except TranscriptionError as exc:
            raise TranscriptPreparationError(str(exc), exc.status_code) from exc
        return {
            **result,
            "preparation_source": "subtitle",
            "selected_subtitle": selected,
            "transcription_requested": False,
        }

    try:
        result = await transcribe_media(media_id, language=language)
    except TranscriptionError as exc:
        raise TranscriptPreparationError(str(exc), exc.status_code) from exc
    return {
        **result,
        "preparation_source": "speech_recognition",
        "selected_subtitle": None,
        "transcription_requested": True,
    }
