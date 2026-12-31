"""Shared voice-generation domain contracts."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    pronunciation_overrides: dict[str, str] = Field(default_factory=dict, max_length=100)

    @field_validator("pronunciation_overrides")
    @classmethod
    def validate_pronunciation_overrides(cls, value: dict[str, str]) -> dict[str, str]:
        if any(
            not source.strip()
            or not pronunciation.strip()
            or len(source) > 200
            or len(pronunciation) > 200
            for source, pronunciation in value.items()
        ):
            raise ValueError(
                "Pronunciation entries must contain non-empty text up to 200 characters."
            )
        return value


class VoiceSegmentRegenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$"
    )
    pronunciation_overrides: dict[str, str] | None = Field(default=None, max_length=100)

    @field_validator("pronunciation_overrides")
    @classmethod
    def validate_pronunciation_overrides(
        cls, value: dict[str, str] | None
    ) -> dict[str, str] | None:
        if value is not None and any(
            not source.strip()
            or not pronunciation.strip()
            or len(source) > 200
            or len(pronunciation) > 200
            for source, pronunciation in value.items()
        ):
            raise ValueError("Pronunciation entries must contain non-empty text up to 200 characters.")
        return value
