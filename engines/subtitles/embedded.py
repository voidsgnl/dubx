"""Embedded subtitle stream inspection and extraction."""
from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from pathlib import Path
from typing import Any

from engines.media.audio import AudioExtractionError, _find_source
from engines.subtitles.parser import SubtitleParseError, parse_subtitles

PROBE_TIMEOUT_SECONDS = 30
EXTRACT_TIMEOUT_SECONDS = 15 * 60
CODEC_FORMATS = {
    "subrip": "srt",
    "ass": "ass",
    "ssa": "ssa",
    "webvtt": "vtt",
    "mov_text": "srt",
}


class EmbeddedSubtitleError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


async def _subtitle_streams(source: Path) -> list[dict[str, Any]]:
    executable = shutil.which("ffprobe")
    if executable is None:
        raise EmbeddedSubtitleError("FFprobe is required. Install FFmpeg and ensure ffprobe is on PATH.", 503)
    try:
        process = await asyncio.create_subprocess_exec(
            executable, "-v", "error", "-select_streams", "s",
            "-show_entries", "stream=index,codec_name:stream_tags=language,title",
            "-of", "json", str(source),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=PROBE_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise EmbeddedSubtitleError("Subtitle stream inspection timed out.", 504) from exc
    except OSError as exc:
        raise EmbeddedSubtitleError("Could not start FFprobe.", 503) from exc
    if process.returncode != 0:
        raise EmbeddedSubtitleError("FFprobe could not inspect subtitle streams.")
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise EmbeddedSubtitleError("FFprobe returned invalid subtitle metadata.") from exc
    result = []
    for stream in data.get("streams", []):
        codec = str(stream.get("codec_name", "unknown"))
        tags = stream.get("tags", {})
        result.append({
            "stream_index": int(stream["index"]),
            "codec": codec,
            "language": tags.get("language"),
            "title": tags.get("title"),
            "extractable": codec in CODEC_FORMATS,
            "subtitle_format": CODEC_FORMATS.get(codec),
        })
    return result


async def list_embedded_subtitles(media_id: str) -> dict[str, Any]:
    try:
        _, source = _find_source(media_id)
    except AudioExtractionError as exc:
        raise EmbeddedSubtitleError(str(exc), exc.status_code) from exc
    streams = await _subtitle_streams(source)
    return {"media_id": media_id, "streams": streams, "count": len(streams)}


async def extract_embedded_subtitle(media_id: str, stream_index: int) -> dict[str, Any]:
    if isinstance(stream_index, bool) or stream_index < 0:
        raise EmbeddedSubtitleError("A valid non-negative stream index is required.", 400)
    try:
        project_dir, source = _find_source(media_id)
    except AudioExtractionError as exc:
        raise EmbeddedSubtitleError(str(exc), exc.status_code) from exc
    streams = await _subtitle_streams(source)
    selected = next((item for item in streams if item["stream_index"] == stream_index), None)
    if selected is None:
        raise EmbeddedSubtitleError("The selected subtitle stream does not exist.", 404)
    subtitle_format = selected["subtitle_format"]
    if not selected["extractable"] or subtitle_format is None:
        raise EmbeddedSubtitleError(
            "This subtitle stream is image-based or uses an unsupported codec; text extraction is unavailable.", 415
        )

    executable = shutil.which("ffmpeg")
    if executable is None:
        raise EmbeddedSubtitleError("FFmpeg is required. Install it and ensure ffmpeg is on PATH.", 503)
    subtitle_id = str(uuid.uuid4())
    source_dir = project_dir / "source" / "subtitles"
    artifact_dir = project_dir / "artifacts" / "subtitles"
    source_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    extension = ".srt"  # FFmpeg is explicitly asked to convert every supported text codec to SRT.
    source_path = source_dir / f"{subtitle_id}{extension}"
    artifact_path = artifact_dir / f"{subtitle_id}.json"
    temporary_path = source_dir / f".{subtitle_id}.partial"
    try:
        process = await asyncio.create_subprocess_exec(
            executable, "-nostdin", "-v", "error", "-protocol_whitelist", "file",
            "-i", str(source), "-map", f"0:{stream_index}", "-c:s", "srt",
            "-f", "srt", str(temporary_path),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=EXTRACT_TIMEOUT_SECONDS)
    except TimeoutError as exc:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise EmbeddedSubtitleError("Embedded subtitle extraction timed out.", 504) from exc
    except OSError as exc:
        raise EmbeddedSubtitleError("Could not start FFmpeg.", 503) from exc
    if process.returncode != 0:
        temporary_path.unlink(missing_ok=True)
        detail = stderr.decode("utf-8", errors="replace").strip().splitlines()
        raise EmbeddedSubtitleError(f"FFmpeg could not extract this subtitle stream: {detail[-1] if detail else 'unknown error'}")
    try:
        content = temporary_path.read_text(encoding="utf-8-sig")
        cues = parse_subtitles(content, "srt")
        temporary_path.replace(source_path)
        payload = {
            "subtitle_id": subtitle_id, "media_id": media_id,
            "filename": f"embedded-stream-{stream_index}.srt",
            "format": "srt", "source_codec": selected["codec"],
            "source_stream_index": stream_index, "language": selected["language"],
            "title": selected["title"], "cue_count": len(cues),
            "source_relative_path": source_path.relative_to(project_dir).as_posix(),
            "cues": [cue.model_dump(mode="json") for cue in cues],
        }
        temporary_artifact = artifact_dir / f".{subtitle_id}.partial"
        try:
            temporary_artifact.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary_artifact.replace(artifact_path)
        finally:
            temporary_artifact.unlink(missing_ok=True)
    except (OSError, SubtitleParseError) as exc:
        temporary_path.unlink(missing_ok=True)
        source_path.unlink(missing_ok=True)
        artifact_path.unlink(missing_ok=True)
        raise EmbeddedSubtitleError("The extracted subtitle stream could not be normalized.") from exc
    finally:
        temporary_path.unlink(missing_ok=True)
    return {**payload, "path": str(artifact_path), "status": "extracted"}
