"""Extract a speech-processing WAV from an imported source video."""

import asyncio
import shutil
import uuid
from pathlib import Path
from typing import Any

from engines.media.service import (
    ALLOWED_EXTENSIONS,
    MediaImportError,
    _media_root,
    _probe_media,
)

SAMPLE_RATE = 16000
CHANNELS = 1
CODEC = "pcm_s16le"
FFMPEG_TIMEOUT_SECONDS = 15 * 60


class AudioExtractionError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


def _find_source(media_id: str) -> tuple[Path, Path]:
    """Return (project_dir, source_path) for an imported asset."""
    try:
        canonical = str(uuid.UUID(media_id))
    except ValueError as exc:
        raise AudioExtractionError("Invalid media identifier.", 400) from exc
    if canonical != media_id:
        raise AudioExtractionError("Invalid media identifier.", 400)

    root = _media_root()
    project_dir = root / media_id
    for extension in sorted(ALLOWED_EXTENSIONS):
        source = project_dir / "source" / f"original{extension}"
        if source.is_file():
            if not source.resolve().is_relative_to(root):
                break
            return project_dir, source
    raise AudioExtractionError("Media not found.", 404)


async def _probe(path: Path) -> dict[str, Any]:
    try:
        return await _probe_media(path)
    except MediaImportError as exc:
        raise AudioExtractionError(str(exc), exc.status_code) from exc


async def _run_ffmpeg(source: Path, destination: Path) -> None:
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise AudioExtractionError(
            "FFmpeg is required. Install it and ensure ffmpeg is on PATH.", 503
        )

    try:
        process = await asyncio.create_subprocess_exec(
            executable,
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-i",
            str(source),
            "-map",
            "0:a:0",
            # Pad or trim so that WAV time zero matches the video timeline.
            "-af",
            "aresample=async=1:first_pts=0",
            "-ac",
            str(CHANNELS),
            "-ar",
            str(SAMPLE_RATE),
            "-c:a",
            CODEC,
            "-f",
            "wav",
            str(destination),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        raise AudioExtractionError(f"Could not run FFmpeg: {exc}", 503) from exc

    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=FFMPEG_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        raise AudioExtractionError("Audio extraction timed out.", 504) from exc
    finally:
        # Also covers request cancellation, so FFmpeg is never left running.
        if process.returncode is None:
            process.kill()
            await process.wait()

    if process.returncode != 0:
        reason = stderr.decode("utf-8", errors="replace").strip().splitlines()
        detail = reason[-1] if reason else "unknown error"
        # Do not leak server filesystem paths to API clients.
        detail = detail.replace(str(source), "source").replace(str(destination), "output")
        raise AudioExtractionError(f"FFmpeg could not extract audio: {detail}")


async def extract_audio(media_id: str) -> dict[str, Any]:
    project_dir, source = _find_source(media_id)

    streams = (await _probe(source)).get("streams", [])
    if not any(stream.get("codec_type") == "audio" for stream in streams):
        raise AudioExtractionError("This video has no audio stream.")

    audio_dir = project_dir / "artifacts" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    final_path = audio_dir / "speech.wav"
    temporary_path = audio_dir / f".speech-{uuid.uuid4().hex}.partial"

    try:
        await _run_ffmpeg(source, temporary_path)
        metadata = await _probe(temporary_path)
        stream = metadata["streams"][0]
        duration = float(metadata.get("format", {}).get("duration", 0) or 0)
        if duration <= 0:
            raise AudioExtractionError("The audio stream contains no samples.")
        size_bytes = temporary_path.stat().st_size
        # Atomic: a failed rerun leaves any earlier artifact intact.
        temporary_path.replace(final_path)
    finally:
        temporary_path.unlink(missing_ok=True)

    return {
        "media_id": media_id,
        "path": str(final_path),
        "duration_seconds": duration,
        "sample_rate": int(stream["sample_rate"]),
        "channels": int(stream["channels"]),
        "codec": stream["codec_name"],
        "size_bytes": size_bytes,
        "status": "audio_extracted",
    }
