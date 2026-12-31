"""Shared speech-recognition domain models."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str
    speaker_id: str | None = None

    @model_validator(mode="after")
    def validate_time_range(self) -> "TranscriptSegment":
        if self.end <= self.start:
            raise ValueError("Transcript segment end must be after its start.")
        if not self.text.strip():
            raise ValueError("Transcript segment text cannot be empty.")
        return self


class TranscriptResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: str
    language: str | None = None
    language_probability: float | None = Field(default=None, ge=0, le=1)
    duration_seconds: float
    model: str
    segments: list[TranscriptSegment]
