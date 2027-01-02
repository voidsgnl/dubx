"""Speaker diarization boundary and deterministic speaker assignment helpers."""

from core.speech import TranscriptResult, TranscriptSpeaker
from engines.speaker.provider import SpeakerTurn
from engines.speech import service as transcript_service


class DiarizationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _assign_speakers(
    transcript: TranscriptResult, turns: list[SpeakerTurn]
) -> TranscriptResult:
    """Assign speaker IDs from provider turns using temporal overlap."""
    labels_by_first_seen: dict[str, str] = {}
    for turn in sorted(turns, key=lambda item: (item.start, item.end)):
        if turn.end > turn.start:
            labels_by_first_seen.setdefault(
                turn.label, f"speaker_{len(labels_by_first_seen) + 1:03d}"
            )

    segments = []
    for segment in transcript.segments:
        duration = segment.end - segment.start
        overlaps: dict[str, float] = {}
        for turn in turns:
            overlap = max(0.0, min(segment.end, turn.end) - max(segment.start, turn.start))
            if overlap > 0:
                overlaps[turn.label] = overlaps.get(turn.label, 0.0) + overlap
        if overlaps:
            label, overlap = max(overlaps.items(), key=lambda item: item[1])
            speaker_id = labels_by_first_seen[label] if overlap / duration >= 0.2 else None
        else:
            speaker_id = None
        segments.append(segment.model_copy(update={"speaker_id": speaker_id}))

    speakers = [
        TranscriptSpeaker(speaker_id=speaker_id, label=f"Speaker {index}")
        for index, speaker_id in enumerate(labels_by_first_seen.values(), start=1)
    ]
    return transcript.model_copy(update={"segments": segments, "speakers": speakers})


async def diarize_transcript(media_id: str, transcript_id: str) -> dict[str, object]:
    """Remote diarization will be added through a configured API provider."""
    try:
        transcript_service.get_transcript(media_id, transcript_id)
    except transcript_service.TranscriptionError as exc:
        raise DiarizationError(str(exc), exc.status_code) from exc
    raise DiarizationError(
        "Remote speaker diarization is not yet available. Assign speakers manually in the transcript editor.",
        503,
    )
