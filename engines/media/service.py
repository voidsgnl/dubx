import asyncio
import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import UploadFile

from core.projects import MediaAsset
from engines.projects.repository import (
    ProjectArchivedError, ProjectNotFoundError, ProjectRepositoryError, register_media,
)

ALLOWED_EXTENSIONS = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".webm"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024
FFPROBE_TIMEOUT_SECONDS = 30


class MediaImportError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _media_root() -> Path:
    return Path(os.environ.get("DUBX_MEDIA_ROOT", "data/projects")).expanduser().resolve()


async def _probe_media(path: Path) -> dict[str, Any]:
    executable = shutil.which("ffprobe")
    if executable is None:
        raise MediaImportError(
            "FFprobe is required. Install FFmpeg and ensure ffprobe is on PATH.", 503
        )
    try:
        process = await asyncio.create_subprocess_exec(
            executable, "-v", "error",
            "-show_entries",
            "format=duration,format_name,size:stream=index,codec_type,codec_name,width,height,avg_frame_rate,sample_rate,channels",
            "-of", "json", str(path),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=FFPROBE_TIMEOUT_SECONDS
        )
    except TimeoutError as exc:
        process.kill()
        await process.communicate()
        raise MediaImportError("Media inspection timed out.", 422) from exc
    except OSError as exc:
        raise MediaImportError(f"Could not run FFprobe: {exc}", 503) from exc
    if process.returncode != 0:
        reason = stderr.decode("utf-8", errors="replace").strip()
        raise MediaImportError(
            f"FFprobe could not read this media file: {reason or 'unknown error'}", 422
        )
    try:
        metadata = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise MediaImportError("FFprobe returned invalid metadata.", 422) from exc
    if not metadata.get("streams"):
        raise MediaImportError("The file contains no readable audio or video streams.", 422)
    return metadata


async def import_media(upload: UploadFile, *, project_id: str | None = None) -> dict[str, Any]:
    filename = Path(upload.filename or "").name
    extension = Path(filename).suffix.lower()
    if not filename or len(filename) > 255:
        raise MediaImportError("Filename is missing or exceeds 255 characters.", 400)
    if extension not in ALLOWED_EXTENSIONS:
        raise MediaImportError(
            f"Unsupported file type '{extension or 'unknown'}'. Supported: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
        )
    selected_project_id: UUID | None = None
    if project_id is not None:
        try:
            selected_project_id = UUID(project_id)
        except ValueError as exc:
            raise MediaImportError("Invalid project_id.", 400) from exc

    media_id = uuid.uuid4()
    root = _media_root()
    project_dir = root / str(media_id)
    source_dir = project_dir / "source"
    source_dir.mkdir(parents=True, exist_ok=False)
    temporary_path = source_dir / f"{media_id}.upload"
    final_path = source_dir / f"original{extension}"
    total_bytes = 0
    try:
        with temporary_path.open("wb") as destination:
            while chunk := await upload.read(CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise MediaImportError("Upload exceeds the 2 GiB limit.", 413)
                destination.write(chunk)
        if total_bytes == 0:
            raise MediaImportError("The uploaded file is empty.")
        metadata = await _probe_media(temporary_path)
        temporary_path.replace(final_path)
        media_format = metadata.get("format", {})
        created_project = selected_project_id is None
        if selected_project_id is None:
            selected_project_id = uuid.uuid4()
        asset = MediaAsset(
            media_id=media_id,
            project_id=selected_project_id,
            filename=filename,
            relative_path=final_path.relative_to(root).as_posix(),
            size_bytes=total_bytes,
            duration_seconds=float(media_format.get("duration", 0) or 0),
            format=media_format.get("format_name"),
            streams=metadata.get("streams", []),
        )
        try:
            register_media(
                asset,
                new_project_name=(\n                    Path(filename).stem.strip()[:160] or "Untitled project"\n                ) if created_project else None,
            )
        except ProjectNotFoundError as exc:
            raise MediaImportError(str(exc), 404) from exc
        except ProjectArchivedError as exc:
            raise MediaImportError(str(exc), 409) from exc
        except ProjectRepositoryError as exc:
            raise MediaImportError(f"Could not save media metadata: {exc}", 500) from exc
        return {
            "media_id": str(asset.media_id),
            "project_id": str(asset.project_id),
            "filename": filename,
            "path": str(final_path),
            "relative_path": asset.relative_path,
            "size_bytes": total_bytes,
            "duration_seconds": asset.duration_seconds,
            "format": asset.format,
            "streams": asset.streams,
            "status": asset.status,
        }
    except Exception:
        shutil.rmtree(project_dir, ignore_errors=True)
        raise
    finally:
        await upload.close()
