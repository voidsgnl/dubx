"""Provider contract for API-backed speaker diarization."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    label: str


class SpeakerDiarizationProvider(Protocol):
    """Contract implemented by configured remote diarization providers."""

    name: str

    def diarize(self, audio_path: Path) -> list[SpeakerTurn]: ...
