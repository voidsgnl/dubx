"""Speech transcription service for prepared project audio."""

import asyncio
import json
import os
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from core.speech import TranscriptResult, TranscriptSegment, TranscriptSpeaker
from engines.media.audio import AudioExtractionError, _find_source
from engines.projects.repository import ProjectNotFoundError, get_media
from engines.speech.openai_compatible import OpenAICompatibleSpeechProvider
from engines.speech.provider import FasterWhisperProvider, SpeechRecognitionProvider
from engines.subtitles.alignment import SubtitleAlignmentError, analyze_subtitle_alignment


class TranscriptionError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@lru_cache(maxsize=1)
def _get_provider() -> SpeechRecognitionProvider:
    selected = os.getenv("DUBX_SPEECH_PROVIDER", "faster-whisper").strip().casefold()
    if selected == "faster-whisper":
        return FasterWhisperProvider(
            model_name=os.environ.get("DUBX_WHISPER_MODEL", "small"),
            device=os.environ.get("DUBX_WHISPER_DEVICE", "cpu"),
            compute_type=os.environ.get("DUBX_WHISPER_COMPUTE_TYPE", "int8"),
        )
    if selected in {"openai", "openai-compatible"}:
        return OpenAICompatibleSpeechProvider()
    raise TranscriptionError(
        f"Unknown speech provider {selected!r}. Choose 'faster-whisper' or 'openai-compatible'.",
        503,
    )


async def transcribe_media(
    media_id: str, language: str | None = None
) -> dict[str, object]:
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise TranscriptionError(str(exc), exc.status_code) from exc

    audio_path = project_dir / "artifacts" / "audio" / "speech.wav"
    if not audio_path.is_file():
        raise TranscriptionError(
            "Prepared speech audio was not found. Extract audio before transcription.", 409
        )
    if not audio_path.resolve().is_relative_to(project_dir.resolve()):
        raise TranscriptionError("Invalid speech audio path.", 400)

    provider = _get_provider()
    try:
        result: TranscriptResult = await asyncio.to_thread(
            provider.transcribe, audio_path, media_id=media_id, language=language
        )
    except RuntimeError as exc:
        message = str(exc)
        status = 503 if any(
            marker in message.casefold()
            for marker in ("not installed", "not configured", "could not reach", "http 429", "http 5")
        ) else 422
        raise TranscriptionError(message, status) from exc
    except Exception as exc:
        raise TranscriptionError(f"Speech transcription failed: {exc}") from exc

    payload, destination = _save_revision(project_dir, result, parent_id=None)
    return {**payload, "path": str(destination), "status": "transcribed"}


def _project_dir(media_id: str) -> Path:
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise TranscriptionError(str(exc), exc.status_code) from exc
    return project_dir


def _transcript_dir(project_dir: Path) -> Path:
    directory = project_dir / "artifacts" / "transcripts"
    if not directory.resolve().is_relative_to(project_dir.resolve()):
        raise TranscriptionError("Invalid transcript path.", 400)
    return directory


def _save_revision(
    project_dir: Path, result: TranscriptResult, *, parent_id: str | None
) -> tuple[dict[str, object], Path]:
    """Write a new revision file. Existing revisions are never modified."""
    directory = _transcript_dir(project_dir)
    directory.mkdir(parents=True, exist_ok=True)
    transcript_id = str(uuid.uuid4())
    destination = directory / f"{transcript_id}.json"
    temporary = directory / f".{transcript_id}.partial"
    payload = result.model_dump(mode="json")
    payload["transcript_id"] = transcript_id
    payload["parent_id"] = parent_id
    payload["created_at"] = datetime.now(UTC).isoformat()
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return payload, destination


def _read_revision(path: Path) -> tuple[TranscriptResult, dict[str, object]]:
    """Return the validated transcript and its revision fields."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        revision = {
            "transcript_id": data.pop("transcript_id"),
            # Revisions written before editing existed lack these two fields.
            "parent_id": data.pop("parent_id", None),
            "created_at": data.pop("created_at", None),
        }
        return TranscriptResult.model_validate(data), revision
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise TranscriptionError("A stored transcript is unreadable.", 500) from exc


def _find_revision(project_dir: Path, transcript_id: str) -> Path:
    try:
        canonical = str(uuid.UUID(transcript_id))
    except ValueError as exc:
        raise TranscriptionError("Invalid transcript identifier.", 400) from exc
    if canonical != transcript_id:
        raise TranscriptionError("Invalid transcript identifier.", 400)

    directory = _transcript_dir(project_dir)
    path = directory / f"{canonical}.json"
    if not path.is_file():
        raise TranscriptionError("Transcript not found.", 404)
    if not path.resolve().is_relative_to(directory.resolve()):
        raise TranscriptionError("Invalid transcript path.", 400)
    return path


def list_transcripts(media_id: str) -> list[dict[str, object]]:
    """Summaries of every revision, oldest first."""
    project_dir = _project_dir(media_id)
    summaries = []
    for path in _transcript_dir(project_dir).glob("*.json"):
        result, revision = _read_revision(_find_revision(project_dir, path.stem))
        summaries.append(
            {**revision, "language": result.language, "segment_count": len(result.segments),
             "source_kind": result.source_kind, "source_subtitle_id": result.source_subtitle_id}
        )
    return sorted(summaries, key=lambda item: (item["created_at"] or "", item["transcript_id"]))


def get_transcript(media_id: str, transcript_id: str) -> dict[str, object]:
    project_dir = _project_dir(media_id)
    result, revision = _read_revision(_find_revision(project_dir, transcript_id))
    return {**result.model_dump(mode="json"), **revision}


def revise_transcript(
    media_id: str,
    transcript_id: str,
    segments: list[TranscriptSegment],
    *,
    speakers: list[TranscriptSpeaker] | None = None,
) -> dict[str, object]:
    """Save edited segments as a new revision of an existing transcript."""
    project_dir = _project_dir(media_id)
    parent, _ = _read_revision(_find_revision(project_dir, transcript_id))

    starts = [segment.start for segment in segments]
    if starts != sorted(starts):
        raise TranscriptionError("Segments must be ordered by start time.")
    # Small tolerance for recognizer rounding past the end of the audio.
    limit = parent.duration_seconds + 0.5
    if parent.duration_seconds > 0 and any(segment.end > limit for segment in segments):
        raise TranscriptionError("A segment ends after the audio does.")

    # Confidence and source provenance are server-owned. Retain them only
    # for segments that still exactly match a parent segment.
    known = {
        (s.start, s.end, s.text): {
            "confidence": s.confidence,
            "source_kind": s.source_kind,
            "source_subtitle_id": s.source_subtitle_id,
            "source_cue_id": s.source_cue_id,
        }
        for s in parent.segments
    }
    edited = [
        s.model_copy(update=known.get((s.start, s.end, s.text), {
            "confidence": None,
            "source_kind": None,
            "source_subtitle_id": None,
            "source_cue_id": None,
        }))
        for s in segments
    ]
    updated = parent.model_copy(
        update={
            "segments": edited,
            "speakers": speakers if speakers is not None else parent.speakers,
        }
    )
    payload, _ = _save_revision(project_dir, updated, parent_id=transcript_id)
    return payload


def list_subtitle_imports(media_id: str) -> list[dict[str, object]]:
    """List imported subtitle sources available to seed transcript revisions."""
    project_dir = _project_dir(media_id)
    directory = project_dir / "artifacts" / "subtitles"
    if not directory.exists():
        return []
    summaries: list[dict[str, object]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("media_id") != media_id:
                continue
            summaries.append({
                "subtitle_id": data["subtitle_id"],
                "filename": data.get("filename"),
                "format": data.get("format"),
                "language": data.get("language"),
                "cue_count": data.get("cue_count", len(data.get("cues", []))),
                "source_stream_index": data.get("source_stream_index"),
                "title": data.get("title"),
            })
        except (OSError, ValueError, KeyError, TypeError):
            # A damaged artifact should not prevent other valid imports from listing.
            continue
    return summaries


def create_transcript_from_subtitle(media_id: str, subtitle_id: str) -> dict[str, object]:
    """Create a new immutable transcript revision from one imported subtitle track."""
    project_dir = _project_dir(media_id)
    try:
        canonical_id = str(uuid.UUID(subtitle_id))
    except ValueError as exc:
        raise TranscriptionError("Invalid subtitle identifier.", 400) from exc
    if canonical_id != subtitle_id:
        raise TranscriptionError("Invalid subtitle identifier.", 400)

    directory = project_dir / "artifacts" / "subtitles"
    path = directory / f"{canonical_id}.json"
    if not path.is_file() or not path.resolve().is_relative_to(directory.resolve()):
        raise TranscriptionError("Subtitle import not found.", 404)
    try:
        subtitle = json.loads(path.read_text(encoding="utf-8"))
        if subtitle.get("media_id") != media_id or subtitle.get("subtitle_id") != canonical_id:
            raise TranscriptionError("Subtitle import does not belong to this media.", 404)
        cues = subtitle.get("cues")
        if not isinstance(cues, list) or not cues:
            raise TranscriptionError("Subtitle import contains no dialogue cues.", 422)
        segments = [
            TranscriptSegment(
                start=cue["start"],
                end=cue["end"],
                text=cue["text"],
                source_kind="subtitle",
                source_subtitle_id=canonical_id,
                source_cue_id=cue["cue_id"],
            )
            for cue in cues
        ]
    except TranscriptionError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise TranscriptionError("Stored subtitle import is unreadable.", 500) from exc

    if [segment.start for segment in segments] != sorted(segment.start for segment in segments):
        raise TranscriptionError("Subtitle cues are not ordered by start time.", 422)

    try:
        asset = get_media(uuid.UUID(media_id))
    except (ValueError, ProjectNotFoundError) as exc:
        raise TranscriptionError("Could not retrieve source media metadata.", 404) from exc

    if asset.duration_seconds > 0 and any(
        segment.end > asset.duration_seconds + 0.5 for segment in segments
    ):
        raise TranscriptionError("A subtitle cue ends beyond the source media duration.", 422)

    result = TranscriptResult(
        media_id=media_id,
        language=subtitle.get("language"),
        duration_seconds=asset.duration_seconds,
        model="subtitle-import",
        segments=segments,
        source_kind="subtitle",
        source_subtitle_id=canonical_id,
    )
    payload, destination = _save_revision(project_dir, result, parent_id=None)
    return {**payload, "path": str(destination), "status": "created_from_subtitle"}



def analyze_transcript_alignment(media_id: str, transcript_id: str) -> dict[str, object]:
    """Create a non-destructive signal-level alignment report for a subtitle transcript."""
    project_dir = _project_dir(media_id)
    result, revision = _read_revision(_find_revision(project_dir, transcript_id))
    if result.media_id != media_id:
        raise TranscriptionError("Transcript does not belong to this media.", 404)
    if result.source_kind != "subtitle" or not result.source_subtitle_id:
        raise TranscriptionError(
            "Audio alignment currently requires a transcript created from an imported subtitle track.",
            422,
        )

    audio_path = project_dir / "artifacts" / "audio" / "speech.wav"
    if not audio_path.is_file() or not audio_path.resolve().is_relative_to(project_dir.resolve()):
        raise TranscriptionError(
            "Prepared speech audio was not found. Extract audio before alignment.", 409
        )

    cues = [
        {
            "source_cue_id": segment.source_cue_id,
            "start": segment.start,
            "end": segment.end,
            "text": segment.text,
        }
        for segment in result.segments
    ]
    try:
        report = analyze_subtitle_alignment(
            audio_path,
            cues,
            subtitle_id=result.source_subtitle_id,
            transcript_id=transcript_id,
        )
    except SubtitleAlignmentError as exc:
        raise TranscriptionError(str(exc), exc.status_code) from exc

    directory = project_dir / "artifacts" / "alignments"
    directory.mkdir(parents=True, exist_ok=True)
    report_id = str(uuid.uuid4())
    report.update({
        "report_id": report_id,
        "media_id": media_id,
        "transcript_revision_created_at": revision.get("created_at"),
        "created_at": datetime.now(UTC).isoformat(),
    })
    destination = directory / f"{report_id}.json"
    temporary = directory / f".{report_id}.partial"
    try:
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)
    return {**report, "path": str(destination), "status": "analyzed"}



def preview_transcript_offset(
    media_id: str, transcript_id: str, offset_seconds: float
) -> dict[str, object]:
    """Preview a user-specified global shift without changing stored revisions."""
    if not -3600 <= offset_seconds <= 3600:
        raise TranscriptionError("Offset must be between -3600 and 3600 seconds.", 422)
    project_dir = _project_dir(media_id)
    result, _ = _read_revision(_find_revision(project_dir, transcript_id))
    if result.media_id != media_id:
        raise TranscriptionError("Transcript does not belong to this media.", 404)
    if result.source_kind != "subtitle" or not result.source_subtitle_id:
        raise TranscriptionError(
            "Global subtitle offset correction requires a subtitle-derived transcript.", 422
        )
    adjusted = []
    for segment in result.segments:
        start = segment.start + offset_seconds
        end = segment.end + offset_seconds
        if start < 0 or end <= start or (
            result.duration_seconds > 0 and end > result.duration_seconds + 0.5
        ):
            raise TranscriptionError(
                "This offset would move one or more cues outside the media duration.", 422
            )
        adjusted.append({
            "source_cue_id": segment.source_cue_id,
            "text": segment.text,
            "original_start": segment.start,
            "original_end": segment.end,
            "proposed_start": round(start, 3),
            "proposed_end": round(end, 3),
        })
    return {
        "media_id": media_id,
        "transcript_id": transcript_id,
        "offset_seconds": offset_seconds,
        "segment_count": len(adjusted),
        "segments": adjusted,
        "creates_revision": True,
        "applied": False,
        "note": "The offset is user-specified; audio analysis does not estimate or verify it.",
    }


def apply_transcript_offset(
    media_id: str, transcript_id: str, offset_seconds: float
) -> dict[str, object]:
    """Apply a reviewed global shift as a new immutable transcript revision."""
    preview = preview_transcript_offset(media_id, transcript_id, offset_seconds)
    project_dir = _project_dir(media_id)
    parent, _ = _read_revision(_find_revision(project_dir, transcript_id))
    shifted = [
        segment.model_copy(update={
            "start": segment.start + offset_seconds,
            "end": segment.end + offset_seconds,
        })
        for segment in parent.segments
    ]
    updated = parent.model_copy(update={"segments": shifted})
    payload, destination = _save_revision(project_dir, updated, parent_id=transcript_id)
    return {
        **payload,
        "path": str(destination),
        "status": "offset_applied",
        "offset_seconds": offset_seconds,
        "adjusted_segment_count": preview["segment_count"],
    }
