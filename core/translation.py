"""Shared translation and dialogue-localization domain models."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TranslationSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_segment_index: int = Field(ge=0)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    source_text: str
    translated_text: str
    speaker_id: str | None = None

    @model_validator(mode="after")
    def validate_segment(self) -> "TranslationSegment":
        if self.end <= self.start:
            raise ValueError("Translation segment end must be after its start.")
        if not self.source_text.strip():
            raise ValueError("Source text cannot be empty.")
        if not self.translated_text.strip():
            raise ValueError("Translated text cannot be empty.")
        return self


class TranslationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    media_id: str
    source_transcript_id: str
    source_language: str
    target_language: str
    provider: str
    adaptation_provider: str | None = None
    segments: list[TranslationSegment]


class TranslationEdit(BaseModel):
    """Full replacement translated text for a new translation revision."""

    model_config = ConfigDict(extra="forbid")

    segments: list[TranslationSegment]


class TranslationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_language: str = Field(min_length=2, max_length=16)


class DialogueAdaptationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_characters_per_second: float = Field(gt=0, le=100)
    context: str | None = Field(default=None, max_length=1000)
