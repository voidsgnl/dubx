"""Shared speech-recognition and diarization domain models."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    text: str
    speaker_id: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_kind: Literal["speech_recognition", "subtitle"] | None = None
    source_subtitle_id: str | None = None
    source_cue_id: str | None = None

    @model_validator(mode="after")
    def validate_time_range(self) -> "TranscriptSegment":
        if self.end <= self.start:
            raise ValueError("Transcript segment end must be after its start.")
        if not self.text.strip():
            raise ValueError("Transcript segment text cannot be empty.")
        return self


class TranscriptSpeaker(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speaker_id: str
    label: str


class TranscriptResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: str
    language: str | None = None
    language_probability: float | None = Field(default=None, ge=0, le=1)
    duration_seconds: float
    model: str
    segments: list[TranscriptSegment]
    speakers: list[TranscriptSpeaker] = Field(default_factory=list)
    source_kind: Literal["speech_recognition", "subtitle"] | None = None
    source_subtitle_id: str | None = None


class TranscriptEdit(BaseModel):
    """Full replacement segment list for a new transcript revision."""

    model_config = ConfigDict(extra="forbid")

    segments: list[TranscriptSegment]


class TranscriptOffsetCorrection(BaseModel):
    """User-reviewed global timestamp shift for a new transcript revision."""

    model_config = ConfigDict(extra="forbid")

    offset_seconds: float = Field(ge=-3600, le=3600, allow_inf_nan=False)
