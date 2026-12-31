"""Shared speech-recognition domain models."""

from pydantic import BaseModel, ConfigDict, Field


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str
    speaker_id: str | None = None


class TranscriptResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: str
    language: str | None = None
    language_probability: float | None = Field(default=None, ge=0, le=1)
    duration_seconds: float
    model: str
    segments: list[TranscriptSegment]
