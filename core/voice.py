"""Shared voice-generation and delivery domain contracts."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeliveryInstruction(BaseModel):
    """Provider-independent creative direction for one dialogue segment."""

    model_config = ConfigDict(extra="forbid")

    emotion: Literal[
        "neutral", "happy", "sad", "angry", "fearful", "surprised", "disgusted"
    ] = "neutral"
    delivery: Literal[
        "neutral", "soft", "firm", "whisper", "shout", "urgent", "calm"
    ] = "neutral"
    speaking_rate: float = Field(default=1.0, ge=0.75, le=1.25)
    intensity: float = Field(default=0.5, ge=0.0, le=1.0)
    notes: str | None = Field(default=None, max_length=240)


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
    default_delivery: DeliveryInstruction = Field(default_factory=DeliveryInstruction)
    speaker_delivery_overrides: dict[str, DeliveryInstruction] = Field(
        default_factory=dict, max_length=100
    )
    segment_delivery_overrides: dict[int, DeliveryInstruction] = Field(
        default_factory=dict, max_length=500
    )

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

    @field_validator("speaker_delivery_overrides")
    @classmethod
    def validate_speaker_delivery_keys(
        cls, value: dict[str, DeliveryInstruction]
    ) -> dict[str, DeliveryInstruction]:
        if any(not speaker_id or len(speaker_id) > 80 for speaker_id in value):
            raise ValueError("Speaker delivery keys must be non-empty IDs up to 80 characters.")
        return value

    @field_validator("segment_delivery_overrides")
    @classmethod
    def validate_segment_delivery_keys(
        cls, value: dict[int, DeliveryInstruction]
    ) -> dict[int, DeliveryInstruction]:
        if any(index < 0 for index in value):
            raise ValueError("Segment delivery indexes must be zero or greater.")
        return value


class VoiceSegmentRegenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    voice_id: str | None = Field(
        default=None, min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$"
    )
    pronunciation_overrides: dict[str, str] | None = Field(default=None, max_length=100)
    delivery: DeliveryInstruction | None = None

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
            raise ValueError(
                "Pronunciation entries must contain non-empty text up to 200 characters."
            )
        return value


class VoiceSegmentTimingFitRequest(BaseModel):
    """Conservative limits for fitting one generated segment to its source window."""

    model_config = ConfigDict(extra="forbid")

    tolerance_ratio: float = Field(default=0.10, ge=0.0, le=0.5)
    max_tempo_factor: float = Field(default=1.25, ge=1.0, le=1.5)
