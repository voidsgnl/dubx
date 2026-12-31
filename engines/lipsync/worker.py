"""Subprocess adapter for an isolated, GPU-capable lip-sync worker.

The worker is configured by the DUBX host and receives one JSON request on
stdin. It must write exactly one JSON response to stdout; diagnostics belong
on stderr. See docs/lipsync-worker-protocol.md.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Literal, Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.lipsync import LipSyncSegmentInput, LipSyncSegmentResult


class LipSyncProviderError(RuntimeError):
    """Base error raised when a lip-sync worker cannot produce a valid result."""


class LipSyncWorkerUnavailable(LipSyncProviderError):
    """The configured worker or FFprobe executable is unavailable."""


class LipSyncWorkerTimeout(LipSyncProviderError):
    """The worker exceeded its configured execution timeout."""


class LipSyncWorkerFailed(LipSyncProviderError):
    """The worker failed or returned an invalid result."""


class _WorkerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["synchronized", "skipped"]
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    face_track_id: str | None = Field(default=None, min_length=1, max_length=120)
    warnings: list[str] = Field(default_factory=list, max_length=50)


class MuseTalkWorkerProvider:
    """Run MuseTalk through a separately provisioned worker executable.

    The host process does not import PyTorch or MuseTalk. The worker command is
    trusted server-side configuration, never request input. The worker receives
    immutable input paths and a fresh output path through a versioned JSON
    protocol. Output is accepted only after FFprobe validates video and audio.
    """

    name = "musetalk-1.5-worker"
    model_version = "1.5"

    def __init__(
        self,
        command: Sequence[str],
        *,
        timeout_seconds: float = 1800,
        ffprobe_executable: str = "ffprobe",
    ) -> None:
        if not command or any(not part for part in command):
            raise ValueError("Worker command must be a non-empty argument list.")
        if timeout_seconds <= 0:
            raise ValueError("Worker timeout must be greater than zero.")
        self.command = tuple(command)
        self.timeout_seconds = timeout_seconds
        self.ffprobe_executable = ffprobe_executable

    @classmethod
    def from_environment(cls) -> "MuseTalkWorkerProvider":
        raw_command = os.environ.get("DUBX_LIPSYNC_WORKER_COMMAND", "").strip()
        if not raw_command:
            raise LipSyncWorkerUnavailable(
                "Lip-sync is not configured. Set DUBX_LIPSYNC_WORKER_COMMAND "
                "to a JSON array containing the trusted worker executable and arguments."
            )
        try:
            command = json.loads(raw_command)
        except json.JSONDecodeError as exc:
            raise LipSyncWorkerUnavailable(
                "DUBX_LIPSYNC_WORKER_COMMAND must be a JSON array."
            ) from exc
        if not isinstance(command, list) or not all(
            isinstance(part, str) and part for part in command
        ):
            raise LipSyncWorkerUnavailable(
                "DUBX_LIPSYNC_WORKER_COMMAND must be a non-empty JSON string array."
            )
        try:
            timeout = float(os.environ.get("DUBX_LIPSYNC_TIMEOUT_SECONDS", "1800"))
        except ValueError as exc:
            raise LipSyncWorkerUnavailable(
                "DUBX_LIPSYNC_TIMEOUT_SECONDS must be a number."
            ) from exc
        return cls(
            command,
            timeout_seconds=timeout,
            ffprobe_executable=os.environ.get("DUBX_FFPROBE_EXECUTABLE", "ffprobe"),
        )

    def _require_executable(self, executable: str) -> str:
        resolved = shutil.which(executable)
        if resolved is None and Path(executable).is_file():
            resolved = str(Path(executable).resolve())
        if resolved is None:
            raise LipSyncWorkerUnavailable(f"Required executable was not found: {executable}")
        return resolved

    def _probe(self, path: Path) -> dict:
        executable = self._require_executable(self.ffprobe_executable)
        try:
            completed = subprocess.run(
                [
                    executable,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration:stream=codec_type",
                    "-of",
                    "json",
                    str(path),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=min(self.timeout_seconds, 60),
            )
        except subprocess.TimeoutExpired as exc:
            raise LipSyncWorkerTimeout(f"FFprobe timed out while inspecting {path.name}.") from exc
        except OSError as exc:
            raise LipSyncWorkerUnavailable(f"Could not start FFprobe: {exc}") from exc
        if completed.returncode != 0:
            detail = completed.stderr.strip()[-1000:]
            raise LipSyncWorkerFailed(f"FFprobe rejected {path.name}: {detail}")
        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise LipSyncWorkerFailed(f"FFprobe returned invalid JSON for {path.name}.") from exc

    def _validate_input(self, path: Path, stream_type: str) -> float | None:
        if not path.is_file():
            raise LipSyncProviderError(f"Input media does not exist: {path}")
        metadata = self._probe(path)
        streams = metadata.get("streams", [])
        if not any(stream.get("codec_type") == stream_type for stream in streams):
            raise LipSyncProviderError(
                f"Input {path.name} does not contain a {stream_type} stream."
            )
        raw_duration = metadata.get("format", {}).get("duration")
        try:
            return float(raw_duration) if raw_duration is not None else None
        except (TypeError, ValueError):
            return None

    def synchronize_segment(
        self,
        video_path: Path,
        audio_path: Path,
        output_path: Path,
        segment: LipSyncSegmentInput,
    ) -> LipSyncSegmentResult:
        video_path = Path(video_path).resolve()
        audio_path = Path(audio_path).resolve()
        output_path = Path(output_path).resolve()

        if output_path in (video_path, audio_path):
            raise LipSyncProviderError("Lip-sync output must not overwrite an input artifact.")
        if output_path.exists():
            raise LipSyncProviderError("Lip-sync output path already exists; use a fresh artifact path.")
        if not output_path.parent.is_dir():
            raise LipSyncProviderError("Lip-sync output directory must already exist.")

        video_duration = self._validate_input(video_path, "video")
        self._validate_input(audio_path, "audio")
        if video_duration is not None and segment.end > video_duration + 0.05:
            raise LipSyncProviderError("Lip-sync segment extends beyond the source video duration.")

        command = list(self.command)
        command[0] = self._require_executable(command[0])
        request = {
            "protocol_version": 1,
            "provider": self.name,
            "model_version": self.model_version,
            "source_video": str(video_path),
            "dialogue_audio": str(audio_path),
            "output_video": str(output_path),
            "segment": segment.model_dump(mode="json"),
        }

        try:
            completed = subprocess.run(
                command,
                input=json.dumps(request),
                check=False,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            output_path.unlink(missing_ok=True)
            raise LipSyncWorkerTimeout(
                f"Lip-sync worker exceeded {self.timeout_seconds:g} seconds."
            ) from exc
        except OSError as exc:
            raise LipSyncWorkerUnavailable(f"Could not start lip-sync worker: {exc}") from exc

        if completed.returncode != 0:
            output_path.unlink(missing_ok=True)
            detail = completed.stderr.strip()[-2000:]
            raise LipSyncWorkerFailed(
                f"Lip-sync worker exited with code {completed.returncode}: {detail}"
            )

        try:
            response_data = json.loads(completed.stdout)
            response = _WorkerResponse.model_validate(response_data)
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            output_path.unlink(missing_ok=True)
            raise LipSyncWorkerFailed("Lip-sync worker returned an invalid protocol response.") from exc

        if response.status == "skipped":
            output_path.unlink(missing_ok=True)
            if not response.warnings:
                raise LipSyncWorkerFailed("A skipped worker response must include a warning.")
            return LipSyncSegmentResult(
                source_segment_index=segment.source_segment_index,
                start=segment.start,
                end=segment.end,
                provider=self.name,
                status="skipped",
                face_track_id=response.face_track_id or segment.face_track_id,
                confidence=response.confidence,
                warnings=response.warnings,
            )

        if response.face_track_id and segment.face_track_id and (
            response.face_track_id != segment.face_track_id
        ):
            output_path.unlink(missing_ok=True)
            raise LipSyncWorkerFailed("Worker output refers to a different reviewed face track.")
        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise LipSyncWorkerFailed("Worker reported success but produced no output video.")

        try:
            output_metadata = self._probe(output_path)
            streams = output_metadata.get("streams", [])
            video_streams = [s for s in streams if s.get("codec_type") == "video"]
            audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
            if len(video_streams) != 1 or len(audio_streams) != 1:
                raise LipSyncWorkerFailed(
                    "Synchronized output must contain exactly one video stream and one dubbed audio stream."
                )
            try:
                duration = float(output_metadata.get("format", {}).get("duration"))
            except (TypeError, ValueError) as exc:
                raise LipSyncWorkerFailed(
                    "FFprobe could not read the synchronized output duration."
                ) from exc
            expected_duration = segment.end - segment.start
            tolerance = max(1.0, expected_duration * 0.15)
            if abs(duration - expected_duration) > tolerance:
                raise LipSyncWorkerFailed(
                    "Synchronized output duration is outside the accepted segment tolerance."
                )
        except LipSyncProviderError:
            output_path.unlink(missing_ok=True)
            raise

        return LipSyncSegmentResult(
            source_segment_index=segment.source_segment_index,
            start=segment.start,
            end=segment.end,
            provider=self.name,
            status="synchronized",
            output_path=output_path,
            face_track_id=response.face_track_id or segment.face_track_id,
            confidence=response.confidence,
            warnings=response.warnings,
        )
