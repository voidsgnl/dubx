"""Shared voice-generation domain contracts."""

from pydantic import BaseModel, ConfigDict, Field


class SpeakerVoiceAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    speaker_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    voice_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")


class VoiceGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignments: list[SpeakerVoiceAssignment] = Field(default_factory=list)
    default_voice_id: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$"
    )


class VoiceSegmentRegenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$"
    )
