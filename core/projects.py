"""Shared project, media-asset, and processing-job domain contracts.

These models intentionally describe metadata only. Media bytes and generated
artifacts remain in the project's local filesystem; AI providers are optional.
"""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ProjectStatus = Literal["active", "archived"]
MediaStatus = Literal["importing", "imported", "processing", "ready", "failed"]
JobStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
PipelineStage = Literal[
    "inspect_media",
    "extract_audio",
    "import_subtitles",
    "align_subtitles",
    "transcribe",
    "diarize",
    "translate",
    "adapt_dialogue",
    "generate_voice",
    "fit_timing",
    "lip_sync",
    "mix_audio",
    "render_video",
    "export",
]


def utc_now() -> datetime:
    return datetime.now(UTC)


class Project(BaseModel):
    """A user's local dubbing workspace."""

    model_config = ConfigDict(extra="forbid")

    project_id: UUID = Field(default_factory=uuid4)
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    status: ProjectStatus = "active"
    source_language: str | None = Field(default=None, min_length=2, max_length=16)
    target_languages: list[str] = Field(default_factory=list, max_length=32)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Project name cannot be empty.")
        return normalized

    @field_validator("target_languages")
    @classmethod
    def validate_target_languages(cls, value: list[str]) -> list[str]:
        normalized = [language.strip().lower() for language in value]
        if any(not language for language in normalized):
            raise ValueError("Target language codes cannot be empty.")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Target language codes must be unique.")
        return normalized

    @model_validator(mode="after")
    def validate_timestamps(self) -> "Project":
        if self.updated_at < self.created_at:
            raise ValueError("Project updated_at cannot be earlier than created_at.")
        return self


class MediaAsset(BaseModel):
    """Metadata for an imported source asset; source files stay immutable."""

    model_config = ConfigDict(extra="forbid")

    media_id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    filename: str = Field(min_length=1, max_length=255)
    relative_path: str = Field(min_length=1, max_length=1024)
    size_bytes: int = Field(gt=0)
    duration_seconds: float = Field(default=0, ge=0, allow_inf_nan=False)
    format: str | None = Field(default=None, max_length=120)
    streams: list[dict[str, Any]] = Field(default_factory=list)
    status: MediaStatus = "imported"
    imported_at: datetime = Field(default_factory=utc_now)

    @field_validator("filename", "relative_path")
    @classmethod
    def reject_blank_paths(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Filename and relative path cannot be empty.")
        return normalized


class ProcessingJob(BaseModel):
    """Provider-neutral lifecycle contract for background pipeline work."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    media_id: UUID | None = None
    stage: PipelineStage
    status: JobStatus = "queued"
    progress: int = Field(default=0, ge=0, le=100)
    message: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=120)
    retry_count: int = Field(default=0, ge=0, le=20)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_code: str | None = Field(default=None, max_length=120)
    error_message: str | None = Field(default=None, max_length=2000)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_lifecycle(self) -> "ProcessingJob":
        if self.updated_at < self.created_at:
            raise ValueError("Job updated_at cannot be earlier than created_at.")
        if self.status == "queued" and (self.started_at or self.finished_at):
            raise ValueError("Queued jobs cannot have start or finish timestamps.")
        if self.status == "running" and self.started_at is None:
            raise ValueError("Running jobs must have started_at.")
        if self.status in {"succeeded", "failed", "cancelled"}:
            if self.finished_at is None:
                raise ValueError("Finished jobs must have finished_at.")
        if self.status == "succeeded" and self.progress != 100:
            raise ValueError("Successful jobs must have 100 percent progress.")
        if self.status == "failed" and not (self.error_code or self.error_message):
            raise ValueError("Failed jobs must include an error code or message.")
        return self
