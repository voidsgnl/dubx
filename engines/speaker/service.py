"""Speaker diarization and transcript speaker assignment."""

import asyncio
import os
from functools import lru_cache

from core.speech import TranscriptResult, TranscriptSpeaker
from engines.media.audio import AudioExtractionError, _find_source
from engines.speaker.provider import (
    PyannoteDiarizationProvider,
    SpeakerDiarizationProvider,
    SpeakerTurn,
)
from engines.speech import service as transcript_service


class DiarizationError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@lru_cache(maxsize=1)
def _get_provider() -> SpeakerDiarizationProvider:
    return PyannoteDiarizationProvider(
        model_name=os.environ.get(
            "DUBX_DIARIZATION_MODEL", "pyannote/speaker-diarization-community-1"
        )
    )


def _assign_speakers(
    transcript: TranscriptResult, turns: list[SpeakerTurn]
) -> TranscriptResult:
    """Assign the speaker with greatest temporal overlap to each speech segment."""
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
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise DiarizationError(str(exc), exc.status_code) from exc

    audio_path = project_dir / "artifacts" / "audio" / "speech.wav"
    if not audio_path.is_file() or not audio_path.resolve().is_relative_to(project_dir.resolve()):
        raise DiarizationError(
            "Prepared speech audio was not found. Extract audio before diarization.", 409
        )

    try:
        stored = transcript_service.get_transcript(media_id, transcript_id)
        source = TranscriptResult.model_validate(
            {
                key: value
                for key, value in stored.items()
                if key not in {"transcript_id", "parent_id", "created_at"}
            }
        )
    except transcript_service.TranscriptionError as exc:
        raise DiarizationError(str(exc), exc.status_code) from exc

    try:
        turns = await asyncio.to_thread(_get_provider().diarize, audio_path)
    except RuntimeError as exc:
        message = str(exc)
        status = 503 if "not installed" in message or "HF_TOKEN" in message else 422
        raise DiarizationError(message, status) from exc
    except Exception as exc:
        raise DiarizationError(f"Speaker diarization failed: {exc}") from exc

    assigned = _assign_speakers(source, turns)
    return transcript_service.revise_transcript(
        media_id,
        transcript_id,
        assigned.segments,
        speakers=assigned.speakers,
    )
