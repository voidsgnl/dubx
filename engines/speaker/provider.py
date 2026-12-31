"""Provider contract and local pyannote.audio diarization adapter."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class SpeakerTurn:
    start: float
    end: float
    label: str


class SpeakerDiarizationProvider(Protocol):
    def diarize(self, audio_path: Path) -> list[SpeakerTurn]: ...


class PyannoteDiarizationProvider:
    """Local diarization using pyannote's pretrained speaker pipeline."""

    def __init__(
        self,
        model_name: str = "pyannote/speaker-diarization-community-1",
        token: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.token = token or os.environ.get("HF_TOKEN")
        self._pipeline = None

    def _load_pipeline(self):
        if self._pipeline is None:
            try:
                from pyannote.audio import Pipeline
            except ImportError as exc:
                raise RuntimeError(
                    "Speaker diarization is not installed. Install DUBX with "
                    "the 'diarization' extra: uv sync --extra diarization."
                ) from exc
            if not self.token:
                raise RuntimeError(
                    "HF_TOKEN is required. Accept the model conditions on Hugging Face "
                    "and configure HF_TOKEN before using speaker diarization."
                )
            self._pipeline = Pipeline.from_pretrained(self.model_name, token=self.token)
        return self._pipeline

    def diarize(self, audio_path: Path) -> list[SpeakerTurn]:
        output = self._load_pipeline()(str(audio_path))
        annotation = getattr(output, "speaker_diarization", output)
        turns = []
        for turn, _, label in annotation.itertracks(yield_label=True):
            start, end = float(turn.start), float(turn.end)
            if end > start:
                turns.append(SpeakerTurn(start=start, end=end, label=str(label)))
        return sorted(turns, key=lambda item: (item.start, item.end))
