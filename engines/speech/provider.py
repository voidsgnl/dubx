"""Provider contract and local Faster-Whisper implementation."""

import math
from pathlib import Path
from typing import Protocol

from core.speech import TranscriptResult


class SpeechRecognitionProvider(Protocol):
    def transcribe(
        self, audio_path: Path, *, media_id: str, language: str | None = None
    ) -> TranscriptResult: ...


class FasterWhisperProvider:
    """Lazy-loaded local transcription provider.

    The optional faster-whisper package and model weights are loaded only when
    transcription is requested. CPU/int8 is the default for modest hardware.
    """

    def __init__(
        self,
        model_name: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise RuntimeError(
                    "Local transcription is not installed. Install DUBX with "
                    "the 'speech' extra: uv sync --extra speech."
                ) from exc
            self._model = WhisperModel(
                self.model_name, device=self.device, compute_type=self.compute_type
            )
        return self._model

    def transcribe(
        self, audio_path: Path, *, media_id: str, language: str | None = None
    ) -> TranscriptResult:
        model = self._load_model()
        segments, info = model.transcribe(
            str(audio_path),
            language=language,
            vad_filter=True,
            beam_size=5,
        )
        normalized = []
        for segment in segments:
            text = segment.text.strip()
            if not text:
                continue
            start = max(0.0, float(segment.start))
            end = max(start, float(segment.end))
            if end <= start:
                continue
            logprob = getattr(segment, "avg_logprob", None)
            confidence = None if logprob is None else math.exp(min(0.0, float(logprob)))
            normalized.append(
                {
                    "start": start,
                    "end": end,
                    "text": text,
                    "speaker_id": None,
                    "confidence": confidence,
                }
            )

        return TranscriptResult(
            media_id=media_id,
            language=getattr(info, "language", None),
            language_probability=getattr(info, "language_probability", None),
            duration_seconds=float(getattr(info, "duration", 0.0) or 0.0),
            model=self.model_name,
            segments=normalized,
        )
