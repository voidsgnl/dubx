"""Speaker diarization service boundary for remote provider integration."""

from engines.speech import service as transcript_service


class DiarizationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


async def diarize_transcript(media_id: str, transcript_id: str) -> dict[str, object]:
    """Report that remote diarization is not yet configured.

    Manual speaker assignment remains available through transcript revision editing.
    """
    try:
        transcript_service.get_transcript(media_id, transcript_id)
    except transcript_service.TranscriptionError as exc:
        raise DiarizationError(str(exc), exc.status_code) from exc
    raise DiarizationError(
        "Remote speaker diarization is not yet available. Assign speakers manually in the transcript editor.",
        503,
    )
