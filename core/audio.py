"""Shared audio-mix controls."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AudioMixRequest(BaseModel):
    """Controls for combining generated dialogue with a project's soundtrack."""

    model_config = ConfigDict(extra="forbid")

    background_mode: Literal["auto", "original", "background_stem"] = "auto"
    dialogue_gain_db: float = Field(default=0.0, ge=-24.0, le=12.0)
    background_gain_db: float = Field(default=-6.0, ge=-24.0, le=12.0)
    ducking_strength: Literal["off", "light", "medium", "strong"] = "medium"
    target_loudness_lufs: float = Field(default=-16.0, ge=-24.0, le=-12.0)
    true_peak_db: float = Field(default=-1.5, ge=-9.0, le=-1.0)
