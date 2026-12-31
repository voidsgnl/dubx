"""Shared domain contracts for segment-level lip synchronization."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class LipSyncSegmentInput(BaseModel):
    """A dialogue segment and optional reviewed face-track selection."""

    model_config = ConfigDict(extra="forbid")

    source_segment_index: int = Field(ge=0)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    speaker_id: str | None = Field(default=None, min_length=1, max_length=80)
    face_track_id: str | None = Field(default=None, min_length=1, max_length=120)

    @model_validator(mode="after")
    def validate_time_window(self) -> "LipSyncSegmentInput":
        if self.end <= self.start:
            raise ValueError("Lip-sync segment end must be after its start.")
        return self


class LipSyncSegmentResult(BaseModel):
    """Outcome for one attempted segment; skipped scenes remain explicit."""

    model_config = ConfigDict(extra="forbid")

    source_segment_index: int = Field(ge=0)
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    provider: str = Field(min_length=1, max_length=80)
    status: Literal["synchronized", "skipped"]
    output_path: Path | None = None
    face_track_id: str | None = Field(default=None, min_length=1, max_length=120)
    confidence: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    warnings: list[str] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_result(self) -> "LipSyncSegmentResult":
        if self.end <= self.start:
            raise ValueError("Lip-sync result end must be after its start.")
        if self.status == "synchronized" and self.output_path is None:
            raise ValueError("A synchronized segment must include an output path.")
        if self.status == "skipped":
            if self.output_path is not None:
                raise ValueError("A skipped segment cannot claim an output path.")
            if not self.warnings:
                raise ValueError("A skipped segment must include at least one warning.")
        return self
