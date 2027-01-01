"""External subtitle import and immutable source/artifact storage."""
from __future__ import annotations
import json
import uuid
from pathlib import Path
from typing import Any
from fastapi import UploadFile
from engines.media.audio import AudioExtractionError, _find_source
from engines.subtitles.parser import SubtitleParseError, parse_subtitles

MAX_SUBTITLE_BYTES = 20 * 1024 * 1024
SUPPORTED_SUBTITLE_EXTENSIONS = {".srt", ".vtt", ".ass", ".ssa"}

class SubtitleImportError(Exception):
    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code

async def import_subtitle(media_id: str, upload: UploadFile, *, language: str | None = None) -> dict[str, Any]:
    filename = Path(upload.filename or "").name
    extension = Path(filename).suffix.lower()
    if not filename or extension not in SUPPORTED_SUBTITLE_EXTENSIONS:
        raise SubtitleImportError("Supported subtitle formats are SRT, VTT, ASS and SSA.", 400)
    if language is not None and (len(language) > 16 or len(language) < 2):
        raise SubtitleImportError("Language must be a 2-16 character language code.", 400)
    try:
        project_dir, _ = _find_source(media_id)
    except AudioExtractionError as exc:
        raise SubtitleImportError(str(exc), exc.status_code) from exc
    raw = await upload.read(MAX_SUBTITLE_BYTES + 1)
    if not raw:
        raise SubtitleImportError("Subtitle file is empty.", 400)
    if len(raw) > MAX_SUBTITLE_BYTES:
        raise SubtitleImportError("Subtitle file exceeds the 20 MiB limit.", 413)
    try:
        content = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SubtitleImportError("Subtitle file must use UTF-8 or UTF-16 encoding.", 422) from exc
    subtitle_format = extension[1:]
    try:
        cues = parse_subtitles(content, subtitle_format)
    except SubtitleParseError as exc:
        raise SubtitleImportError(str(exc), 422) from exc

    subtitle_id = str(uuid.uuid4())
    source_dir = project_dir / "source" / "subtitles"
    artifact_dir = project_dir / "artifacts" / "subtitles"
    source_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    source_path = source_dir / f"{subtitle_id}{extension}"
    artifact_path = artifact_dir / f"{subtitle_id}.json"
    payload = {
        "subtitle_id": subtitle_id, "media_id": media_id, "filename": filename,
        "format": subtitle_format, "language": language.lower() if language else None,
        "cue_count": len(cues), "source_relative_path": source_path.relative_to(project_dir).as_posix(),
        "cues": [cue.model_dump(mode="json") for cue in cues],
    }
    source_temp = source_dir / f".{subtitle_id}.partial"
    artifact_temp = artifact_dir / f".{subtitle_id}.partial"
    try:
        source_temp.write_bytes(raw)
        artifact_temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        source_temp.replace(source_path)
        artifact_temp.replace(artifact_path)
    except OSError as exc:
        source_path.unlink(missing_ok=True)
        artifact_path.unlink(missing_ok=True)
        raise SubtitleImportError("Could not store imported subtitle file.", 500) from exc
    finally:
        source_temp.unlink(missing_ok=True)
        artifact_temp.unlink(missing_ok=True)
    return {**payload, "path": str(artifact_path), "status": "imported"}
