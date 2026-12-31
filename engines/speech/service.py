"""Speech transcription service for prepared project audio."""

import asyncio
import json
import os
import uuid
from functools import lru_cache
from pathlib import Path

from core.speech import TranscriptResult
from engines.media.audio import AudioExtractionError, _find_source
from engines.speech.provider import FasterWhisperProvider, SpeechRecognitionProvider


class TranscriptionError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@lru_cache(maxsize=1)
def _get_provider() -> SpeechRecognitionProvider:
    return FasterWhisperProvider(
        model_name=os.environ.get("DUBX_WHISPER_MODEL", "small"),
        device=os.environ.get("DUBX_WHISPER_DEVICE", "cpu"),
        compute_type=os.environ.get("DUBX_WHISPER_COMPUTE_TYPE", "int8"),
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
        status = 503 if "not installed" in message else 422
        raise TranscriptionError(message, status) from exc
    except Exception as exc:
        raise TranscriptionError(f"Speech transcription failed: {exc}") from exc

    transcript_dir = project_dir / "artifacts" / "transcripts"
    transcript_dir.mkdir(parents=True, exist_ok=True)
    transcript_id = str(uuid.uuid4())
    destination = transcript_dir / f"{transcript_id}.json"
    temporary = transcript_dir / f".{transcript_id}.partial"
    payload = result.model_dump(mode="json")
    payload["transcript_id"] = transcript_id
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)

    return {**payload, "path": str(destination), "status": "transcribed"}
